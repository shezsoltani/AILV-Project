// src/hooks/questions/useGenerateForm.ts
// Verwaltet Formularzustand, Validierung und KI-Modellauswahl.

import { useEffect, useState } from 'react';
import type {
  ChangeEvent,
  FocusEvent,
  FormEvent,
  KeyboardEvent,
} from 'react';

import type {
  GenerateRequestFormValues,
  Language,
  QuestionType,
} from '../../types/generate';

import { DEFAULT_FORM_VALUES } from '../../constants/formConstants';
import {
  validate,
  type ValidationErrors,
} from '../../validators/generateValidator';
import { sanitizeToDigitsOnly } from '../../utils/inputSanitizer';
import { listCourses } from '../../services/coursesApi';
import type { Course } from '../../types/courses';

import type {
  GenerationModel,
  GenerationProvider,
} from '../../services/generationModelsApi';
import {
  useGenerationModels,
  type GenerationSelection,
  type SelectionChangeSource,
} from '../shared/useGenerationModels';

interface UseGenerateFormProps {
  onSubmit?: (values: GenerateRequestFormValues) => void;
  isLoading?: boolean;
}

interface DisplayValues {
  count: string;
  difficultyEasy: string;
  difficultyMedium: string;
  difficultyHard: string;
}

type DifficultyKey = 'easy' | 'medium' | 'hard';

const DIFFICULTY_DISPLAY_KEYS = {
  easy: 'difficultyEasy',
  medium: 'difficultyMedium',
  hard: 'difficultyHard',
} as const;

function getDifficultyKey(name: string): DifficultyKey | null {
  switch (name) {
    case 'difficultyDistribution.easy':
      return 'easy';
    case 'difficultyDistribution.medium':
      return 'medium';
    case 'difficultyDistribution.hard':
      return 'hard';
    default:
      return null;
  }
}

export interface UseGenerateFormReturn {
  courses: Course[];
  coursesLoading: boolean;
  coursesError: string | null;
  reloadCourses: () => void;
  toggleCourse: (courseId: string) => void;
  clearCourseSelection: () => void;

  models: GenerationModel[];
  modelsLoading: boolean;
  modelsError: string | null;
  selectionError: string | null;
  selectionValid: boolean;

  reloadModels: () => void;
  setProvider: (provider: GenerationProvider) => void;
  setModel: (model: string) => void;

  formValues: GenerateRequestFormValues;
  displayValues: DisplayValues;
  errors: ValidationErrors;
  showSuccessMessage: boolean;
  isLoading: boolean;

  handleInputChange: (
    event: ChangeEvent<
      HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
    >,
  ) => void;

  handleBlur: (event: FocusEvent<HTMLInputElement>) => void;
  handleKeyDown: (event: KeyboardEvent<HTMLInputElement>) => void;
  handleLanguageChange: (event: ChangeEvent<HTMLSelectElement>) => void;
  handleTypeToggle: (type: QuestionType) => void;
  handleSubmit: (event: FormEvent<HTMLFormElement>) => void;
  setUploadContext: (value: string | undefined) => void;
}

export const useGenerateForm = ({
  onSubmit,
  isLoading = false,
}: UseGenerateFormProps): UseGenerateFormReturn => {
  const [formValues, setFormValues] =
    useState<GenerateRequestFormValues>(() => ({
      ...DEFAULT_FORM_VALUES,
      types: [...DEFAULT_FORM_VALUES.types],
      difficultyDistribution: {
        ...DEFAULT_FORM_VALUES.difficultyDistribution,
      },
      provider: DEFAULT_FORM_VALUES.provider ?? 'openai',
      model: DEFAULT_FORM_VALUES.model ?? '',
      course_ids: [...(DEFAULT_FORM_VALUES.course_ids ?? [])],
    }));

  const [displayValues, setDisplayValues] = useState<DisplayValues>({
    count: String(DEFAULT_FORM_VALUES.count),
    difficultyEasy: String(DEFAULT_FORM_VALUES.difficultyDistribution.easy),
    difficultyMedium: String(DEFAULT_FORM_VALUES.difficultyDistribution.medium),
    difficultyHard: String(DEFAULT_FORM_VALUES.difficultyDistribution.hard),
  });

  const [errors, setErrors] = useState<ValidationErrors>({});
  const [validationStarted, setValidationStarted] = useState(false);
  const [showSuccessMessage, setShowSuccessMessage] = useState(false);

  const [courses, setCourses] = useState<Course[]>([]);
  const [coursesLoading, setCoursesLoading] = useState(true);
  const [coursesError, setCoursesError] = useState<string | null>(null);
  const [coursesReload, setCoursesReload] = useState(0);

  // Nach der ersten Eingabe werden Änderungen laufend validiert.
  // Der State-Updater selbst bleibt frei von weiteren State-Änderungen.
  useEffect(() => {
    if (validationStarted) {
      setErrors(validate(formValues));
    }
  }, [formValues, validationStarted]);

  // Eigene Lehrveranstaltungen laden. Ein Fehler blockiert die Generierung nicht;
  // bestehende Auswahl bleibt erhalten, bis der Benutzer sie selbst ändert.
  useEffect(() => {
    let cancelled = false;
    const loadCourses = async (): Promise<void> => {
      setCoursesLoading(true);
      setCoursesError(null);
      try {
        const response = await listCourses();
        if (!cancelled) setCourses(response);
      } catch {
        if (!cancelled) {
          setCoursesError('Lehrveranstaltungen konnten nicht geladen werden. Sie können erneut laden oder bewusst ohne LV-Zuordnung fortfahren.');
        }
      } finally {
        if (!cancelled) setCoursesLoading(false);
      }
    };
    void loadCourses();
    return () => { cancelled = true; };
  }, [coursesReload]);

  const updateFormValues = (
    updater: (
      previous: GenerateRequestFormValues,
    ) => GenerateRequestFormValues,
  ): void => {
    setValidationStarted(true);
    setShowSuccessMessage(false);
    setFormValues(updater);
  };

  // KI-Auswahl (gemeinsam mit dem Folienformular, SCRUM-71).
  const handleSelectionChange = (
    next: GenerationSelection,
    source: SelectionChangeSource,
  ): void => {
    const apply = (previous: GenerateRequestFormValues): GenerateRequestFormValues =>
      previous.provider === next.provider && previous.model === next.model
        ? previous
        : { ...previous, provider: next.provider, model: next.model };

    if (source === 'user') {
      updateFormValues(apply);
    } else {
      setFormValues(apply);
    }
  };

  const generationModels = useGenerationModels({
    selection: {
      provider: formValues.provider ?? 'openai',
      model: formValues.model ?? '',
    },
    onSelectionChange: handleSelectionChange,
    isLocked: isLoading,
  });

  const {
    models,
    modelsLoading,
    modelsError,
    selectionError,
    selectionValid,
    setProvider,
    setModel,
  } = generationModels;

  const reloadCourses = (): void => {
    if (isLoading || coursesLoading) return;
    setCoursesLoading(true);
    setCoursesError(null);
    setCoursesReload((previous) => previous + 1);
  };

  const toggleCourse = (courseId: string): void => {
    if (isLoading) return;
    updateFormValues((previous) => ({
      ...previous,
      course_ids: (previous.course_ids ?? []).includes(courseId)
        ? (previous.course_ids ?? []).filter((id) => id !== courseId)
        : [...(previous.course_ids ?? []), courseId],
    }));
  };

  const clearCourseSelection = (): void => {
    if (isLoading) return;
    updateFormValues((previous) => ({ ...previous, course_ids: [] }));
  };

  const reloadModels = (): void => {
    if (isLoading || modelsLoading) return;
    setShowSuccessMessage(false);
    generationModels.reloadModels();
  };

  const handleNumericField = (
    name: string,
    value: string,
  ): boolean => {
    const difficultyKey = getDifficultyKey(name);

    if (name !== 'count' && difficultyKey === null) {
      return false;
    }

    const cleanedValue = sanitizeToDigitsOnly(value);

    const numericValue: number | '' =
      cleanedValue === '' ? '' : Number(cleanedValue);

    if (numericValue !== '' && !Number.isFinite(numericValue)) {
      return true;
    }

    if (name === 'count') {
      setDisplayValues((previous) => ({
        ...previous,
        count: cleanedValue,
      }));

      updateFormValues((previous) => ({
        ...previous,
        count: numericValue,
      }));

      return true;
    }

    if (difficultyKey !== null) {
      const displayKey = DIFFICULTY_DISPLAY_KEYS[difficultyKey];

      setDisplayValues((previous) => ({
        ...previous,
        [displayKey]: cleanedValue,
      }));

      updateFormValues((previous) => ({
        ...previous,
        difficultyDistribution: {
          ...previous.difficultyDistribution,
          [difficultyKey]: numericValue,
        },
      }));
    }

    return true;
  };

  const handleInputChange = (
    event: ChangeEvent<
      HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
    >,
  ): void => {
    const { name, value } = event.target;

    if (name === 'provider') {
      if (value === 'openai' || value === 'ollama') {
        setProvider(value);
      }
      return;
    }

    if (name === 'model') {
      setModel(value);
      return;
    }

    if (handleNumericField(name, value)) {
      return;
    }

    if (name === 'topic') {
      updateFormValues((previous) => ({
        ...previous,
        topic: value,
      }));
      return;
    }

    if (name === 'contextText') {
      updateFormValues((previous) => ({
        ...previous,
        contextText: value || undefined,
      }));
    }
  };

  const handleBlur = (
    event: FocusEvent<HTMLInputElement>,
  ): void => {
    const { name, value } = event.target;

    if (
      value === '' &&
      (name === 'count' || getDifficultyKey(name) !== null)
    ) {
      handleNumericField(name, value);
    }
  };

  const handleKeyDown = (
    event: KeyboardEvent<HTMLInputElement>,
  ): void => {
    const { name, value } = event.currentTarget;

    if (name !== 'count' && getDifficultyKey(name) === null) {
      return;
    }

    if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') {
      return;
    }

    event.preventDefault();

    const currentValue = value === '' ? 0 : Number(value);

    if (!Number.isFinite(currentValue)) return;

    const nextValue =
      currentValue + (event.key === 'ArrowUp' ? 1 : -1);

    const minimum = name === 'count' ? 1 : 0;
    const maximum = name === 'count' ? 50 : 100;

    const boundedValue = Math.max(
      minimum,
      Math.min(maximum, nextValue),
    );

    handleNumericField(name, String(boundedValue));
  };

  const handleLanguageChange = (
    event: ChangeEvent<HTMLSelectElement>,
  ): void => {
    const value = event.target.value;

    if (value !== 'de' && value !== 'en') return;

    const language: Language = value;

    updateFormValues((previous) => ({
      ...previous,
      language,
    }));
  };

  const handleTypeToggle = (type: QuestionType): void => {
    updateFormValues((previous) => ({
      ...previous,
      types: previous.types.includes(type)
        ? previous.types.filter((entry) => entry !== type)
        : [...previous.types, type],
    }));
  };

  const handleSubmit = (
    event: FormEvent<HTMLFormElement>,
  ): void => {
    event.preventDefault();

    if (isLoading) return;

    setValidationStarted(true);
    setShowSuccessMessage(false);

    const validationErrors = validate(formValues);
    setErrors(validationErrors);

    if (!generationModels.checkSelectionBeforeSubmit()) {
      return;
    }

    if (Object.keys(validationErrors).length > 0) {
      return;
    }

    // Unabhängiger Snapshot für den gestarteten Auftrag.
    const submittedValues = structuredClone(formValues);

    onSubmit?.(submittedValues);
    setShowSuccessMessage(true);
  };

  const setUploadContext = (
    value: string | undefined,
  ): void => {
    updateFormValues((previous) => ({
      ...previous,
      uploadContext: value,
    }));
  };

  return {
    courses,
    coursesLoading,
    coursesError,
    reloadCourses,
    toggleCourse,
    clearCourseSelection,
    models,
    modelsLoading,
    modelsError,
    selectionError,
    selectionValid,
    reloadModels,
    setProvider,
    setModel,
    formValues,
    displayValues,
    errors,
    showSuccessMessage,
    isLoading,
    handleInputChange,
    handleBlur,
    handleKeyDown,
    handleLanguageChange,
    handleTypeToggle,
    handleSubmit,
    setUploadContext,
  };
};