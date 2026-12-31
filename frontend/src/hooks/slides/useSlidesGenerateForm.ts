// src/hooks/slides/useSlidesGenerateForm.ts
// Verwaltet State, Validierung und Submit für das Folien-Generierungsformular.

import { useEffect, useState, type ChangeEvent } from 'react';
import type { Language } from '../../types/generate';
import type {
  ContentMode,
  SlidesGenerateRequest,
  SlidesGenerateResponse,
} from '../../types/slides';
import {
  validate,
  type SlidesValidationErrors,
} from '../../validators/slidesGenerateValidator';
import { useFormWithTouchedValidation } from '../shared/useFormWithTouchedValidation';
import { generateSlides, finalizeSlides } from '../../services/slidesApi';
import { cancelJob } from '../../services/jobsApi';
import { getGenerationErrorMessage } from '../../error-handling/errorMappers';
import type { GenerationProvider } from '../../services/generationModelsApi';
import {
  useGenerationModels,
  type GenerationSelection,
  type UseGenerationModelsReturn,
} from '../shared/useGenerationModels';
import { sanitizeToDigitsOnly } from '../../utils/inputSanitizer';
import { useJobContext } from '../../context/JobContext';
import { getJobProgress } from '../../utils/jobProgress';

export interface SlidesFormValues {
  topic: string;
  slideCount: string;
  language: Language;
  contentMode: ContentMode;
  contextText: string;
  uploadContext: string;
  uploadDocumentId?: string;
  courseIds: string[];
  // KI-Auswahl (SCRUM-71), gleiche Regeln wie im Fragenformular.
  provider: GenerationProvider;
  model: string;
}

const INITIAL_VALUES: SlidesFormValues = {
  topic: '',
  slideCount: '',
  language: 'de',
  contentMode: 'bullets',
  contextText: '',
  uploadContext: '',
  courseIds: [],
  provider: 'openai',
  model: '',
};

// Wandelt den internen Formular-State in das vom Validator/API erwartete Format.
const toApiRequest = (
  values: SlidesFormValues,
  customPrompts?: Record<string, string>
): SlidesGenerateRequest => {
  const trimmedContext = values.contextText.trim();
  return {
    topic: values.topic,
    slideCount: values.slideCount === '' ? '' : Number(values.slideCount),
    language: values.language,
    contentMode: values.contentMode,
    ...(trimmedContext ? { contextText: trimmedContext } : {}),
    ...(values.uploadContext ? { uploadContext: values.uploadContext } : {}),
    ...(values.uploadDocumentId ? { uploadDocumentId: values.uploadDocumentId } : {}),
    ...(customPrompts ? { customPrompts } : {}),
    provider: values.provider,
    ...(values.model ? { model: values.model } : {}),
  };
};

const validateFormValues = (
  values: SlidesFormValues,
): SlidesValidationErrors => validate(toApiRequest(values));

interface UseSlidesGenerateFormProps {
  onSuccess?: (response: SlidesGenerateResponse) => void;
  onGenerateStart?: () => void;
  customPrompts?: Record<string, string>;
}

export interface UseSlidesGenerateFormReturn {
  formValues: SlidesFormValues;
  // KI-Auswahl: Modelle, Ladezustand, Fehler und Setter (gemeinsamer Hook).
  generationModels: UseGenerationModelsReturn;
  errors: SlidesValidationErrors;
  submitError: string | null;
  isSubmitting: boolean;
  jobId: string | null; // ID des laufenden asynchronen Generierungs-Jobs
  jobStatus: 'pending' | 'running' | 'completed' | 'failed' | null;
  jobProgress: number | null;
  jobStageLabel: string | null;
  clearJobId: () => void;
  hasValidationErrors: boolean;
  handleInputChange: (
    event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>,
  ) => void;
  handleBlur: (
    event: React.FocusEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>,
  ) => void;
  handleSubmit: (event: React.FormEvent<HTMLFormElement>) => Promise<void>;
  setUploadContext: (value: string | undefined, documentId?: string) => void;
  courseIds: string[]; // Auswahl für das Speichern; kommt aus dem Job und übersteht damit das Neuladen
  setCourseIds: (courseIds: string[]) => void;
  regenerate: () => Promise<void>;
  saveSlides: (draft: SlidesGenerateResponse, name: string, courseIds: string[]) => Promise<void>;
  cancelGeneration: () => Promise<void>;
  isSaving: boolean;
  savedDeckId: string | null;
}

export function useSlidesGenerateForm(
  props: UseSlidesGenerateFormProps = {}
): UseSlidesGenerateFormReturn {
  const { customPrompts } = props;
  const { activeJob, addJob, dismissJob } = useJobContext();
  const [savedDeckId, setSavedDeckId] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [persistentJobId, setPersistentJobId] = useState<string | null>(null);
  const slidesJob = activeJob?.jobType === 'generate_slides' ? activeJob : null;

  // Backend gibt sofort eine job_id zurück; das eigentliche Rendern passiert über Polling.
  const submitValues = async (
    values: SlidesFormValues,
    setSubmitError: (err: string | null) => void,
    setIsLoading: (loading: boolean) => void,
  ): Promise<void> => {
    setIsLoading(true);
    dismissJob();
    props.onGenerateStart?.();
    try {
      const result = await generateSlides(toApiRequest(values, customPrompts));
      addJob(result.job_id, 'generate_slides', values.courseIds); // Job im Context registrieren → Polling startet
      setPersistentJobId(result.job_id);
      setSavedDeckId(null);
    } catch (error) {
      // z. B. HTTP 422 „Dieses Modell ist auf diesem Server nicht freigegeben.“
      setSubmitError(getGenerationErrorMessage(error));
    } finally {
      setIsLoading(false);
    }
  };

  const base = useFormWithTouchedValidation<SlidesFormValues, SlidesValidationErrors>(
    INITIAL_VALUES,
    validateFormValues,
    submitValues,
  );

  // KI-Auswahl liegt in den Formularwerten und wird beim Generieren mitgesendet.
  const generationModels = useGenerationModels({
    selection: { provider: base.formValues.provider, model: base.formValues.model },
    onSelectionChange: (next: GenerationSelection) => {
      base.setFieldValue('provider', next.provider);
      base.setFieldValue('model', next.model);
    },
    isLocked: base.isLoading,
  });

  // Ohne gültige KI-Auswahl nicht absenden; die Meldung erscheint im KI-Menü.
  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>): Promise<void> => {
    if (!generationModels.checkSelectionBeforeSubmit()) {
      event.preventDefault();
      return;
    }
    await base.handleSubmit(event);
  };

  // slideCount: auf reine Ziffern beschränken, bevor der State aktualisiert wird.
  const handleInputChange = (
    event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>,
  ) => {
    const { name, value } = event.target;

    if (name === 'slideCount') {
      base.setFieldValue('slideCount', sanitizeToDigitsOnly(value));
      return;
    }

    base.handleInputChange(event);
  };

  // Wird von der PdfUpload-Komponente aufgerufen, sobald der Text extrahiert ist.
  const setUploadContext = (value: string | undefined, documentId?: string) => {
    base.setFieldValue('uploadContext', value ?? '');
    base.setFieldValue('uploadDocumentId', documentId);
  };

  // Nutzt dieselben Formularwerte wie der letzte Submit, ohne das Formular zu leeren.
  const regenerate = async (): Promise<void> => {
    base.setSubmitError(null);
    await submitValues(base.formValues, base.setSubmitError, base.setIsLoading);
  };

  // Fehler gehen an den Speichern-Dialog, der sie anzeigt und offen bleibt.
  const saveSlides = async (
    draft: SlidesGenerateResponse,
    name: string,
    courseIds: string[],
  ): Promise<void> => {
    setIsSaving(true);
    try {
      const result = await finalizeSlides({
        request_id: draft.request_id,
        name,
        course_ids: courseIds,
        slides: draft.slides,
      });
      setSavedDeckId(result.deck_id);
      dismissJob();
    } finally {
      setIsSaving(false);
    }
  };

  const cancelGeneration = async (): Promise<void> => {
    if (!slidesJob?.jobId || !isGeneratingJob(slidesJob.status)) {
      return;
    }

    try {
      await cancelJob(slidesJob.jobId);
    } catch (error) {
      console.error('Fehler beim Abbrechen der Folien-Generierung:', error);
    } finally {
      dismissJob();
      setPersistentJobId(null);
    }
  };

  const clearJobId = (): void => {
    dismissJob();
    setPersistentJobId(null);
    base.setSubmitError(null);
  };

  useEffect(
    function syncSlidesJobResult() {
      if (!slidesJob) {
        return;
      }

      setPersistentJobId(slidesJob.jobId);

      if (slidesJob.status === 'failed') {
        base.setSubmitError(slidesJob.errorMessage ?? 'Folien konnten nicht generiert werden.');
        return;
      }

      if (slidesJob.status !== 'completed' || !slidesJob.resultData) {
        return;
      }

      const result = slidesJob.resultData as SlidesGenerateResponse;
      if (Array.isArray(result.slides) && typeof result.request_id === 'string') {
        props.onSuccess?.(result);
      } else {
        base.setSubmitError('Ungültiges Ergebnisformat vom Job-Status.');
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps -- base ist bei jedem Rendern neu und würde das Ergebnis erneut übernehmen
    [slidesJob, props.onSuccess]
  );

  return {
    formValues: base.formValues,
    generationModels,
    errors: base.errors,
    submitError: base.submitError,
    isSubmitting: base.isLoading,
    jobId: persistentJobId ?? slidesJob?.jobId ?? null,
    jobStatus: slidesJob?.status ?? null,
    jobProgress: slidesJob ? getJobProgress(slidesJob) : null,
    jobStageLabel: slidesJob?.stageLabel ?? null,
    clearJobId,
    hasValidationErrors: Object.keys(base.errors).length > 0,
    handleInputChange,
    handleBlur: base.handleBlur,
    handleSubmit,
    setUploadContext,
    courseIds: slidesJob?.courseIds ?? base.formValues.courseIds,
    setCourseIds: (courseIds) => base.setFieldValue('courseIds', courseIds),
    regenerate,
    saveSlides,
    cancelGeneration,
    isSaving,
    savedDeckId,
  };
}

function isGeneratingJob(status: 'pending' | 'running' | 'completed' | 'failed'): boolean {
  return status === 'pending' || status === 'running';
}
