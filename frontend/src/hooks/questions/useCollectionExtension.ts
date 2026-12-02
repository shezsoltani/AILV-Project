// src/hooks/questions/useCollectionExtension.ts
// Startet die Erweiterung einer Sammlung: Parameter laden, Anzahl validieren,
// Job starten (mit Sperre gegen Doppelklick) und Fehler verständlich aufbereiten.

import { useCallback, useRef, useState } from 'react';
import { useJobContext } from '../../context/JobContext';
import { ApiError, NetworkError } from '../../error-handling/AppErrors';
import {
  acceptArchiveDrafts,
  discardArchiveDrafts,
  getArchiveDrafts,
  getCollectionExtensionParameters,
  regenerateArchiveQuestion,
  replaceArchiveQuestion,
  startCollectionExtension,
} from '../../services/questionsApi';
import {
  EXTENSION_COUNT_MAX,
  EXTENSION_COUNT_MIN,
  type ArchiveDraft,
  type CollectionExtensionParameters,
} from '../../types/collectionExtension';
import type { GeneratedQuestion } from '../../types/generatedQuestion';
import { calculateQuestionDiff } from '../../utils/questionUtils';

export const DEFAULT_EXTENSION_COUNT = 10;

export function validateExtensionCount(value: unknown): string | null {
  const count = typeof value === 'string' ? Number(value.trim() === '' ? NaN : value) : value;
  if (typeof count !== 'number' || !Number.isInteger(count)) {
    return 'Bitte eine ganze Zahl eingeben.';
  }
  if (count < EXTENSION_COUNT_MIN || count > EXTENSION_COUNT_MAX) {
    return `Die Anzahl muss zwischen ${EXTENSION_COUNT_MIN} und ${EXTENSION_COUNT_MAX} liegen.`;
  }
  return null;
}

export function toExtensionErrorMessage(error: unknown): string {
  if (error instanceof NetworkError) {
    return 'Backend nicht erreichbar. Bitte Verbindung prüfen und erneut versuchen.';
  }
  if (error instanceof ApiError) {
    if (error.statusCode === 409) {
      return 'Für diese Sammlung läuft bereits eine Erweiterung. Bitte warten, bis sie abgeschlossen ist.';
    }
    if (error.statusCode === 422) {
      return 'Die gespeicherten Parameter dieser Sammlung sind ungültig. Eine Erweiterung ist nicht möglich.';
    }
    return error.message;
  }
  return error instanceof Error ? error.message : 'Unbekannter Fehler.';
}

export function getSharedCourseIds(questions: GeneratedQuestion[]): string[] {
  if (questions.length === 0) return [];
  const [first, ...rest] = questions;
  const firstIds = Array.from(new Set(first.course_ids ?? []));
  return firstIds.filter((courseId) =>
    rest.every((question) => (question.course_ids ?? []).includes(courseId)),
  );
}

export function useCollectionExtension(requestId: string) {
  const { activeJob, addJob, dismissJob } = useJobContext();
  const [parameters, setParameters] = useState<CollectionExtensionParameters | null>(null);
  const [isLoadingParameters, setIsLoadingParameters] = useState(false);
  const [isStarting, setIsStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<ArchiveDraft[]>([]);
  const [originalDrafts, setOriginalDrafts] = useState<ArchiveDraft[]>([]);
  const [targetQuestionId, setTargetQuestionId] = useState<string | null>(null);
  const [selectedDraftIds, setSelectedDraftIds] = useState<string[]>([]);
  const [selectedCourseIds, setSelectedCourseIds] = useState<string[]>([]);
  const [isLoadingDrafts, setIsLoadingDrafts] = useState(false);
  const [isSubmittingDrafts, setIsSubmittingDrafts] = useState(false);
  const [draftsError, setDraftsError] = useState<string | null>(null);
  const startLock = useRef(false); // synchron, da setState bei Doppelklick zu spät greift
  const parametersRef = useRef<CollectionExtensionParameters | null>(null);
  parametersRef.current = parameters;

  const hasActiveJob = activeJob?.status === 'pending' || activeJob?.status === 'running';
  const extensionJobError =
    activeJob?.jobType === 'extend_questions' && activeJob.status === 'failed'
      ? (activeJob.errorMessage ?? 'Die Erweiterung der Sammlung ist fehlgeschlagen.')
      : null;

  const loadParameters = useCallback(async () => {
    setIsLoadingParameters(true);
    setError(null);
    try {
      setParameters(await getCollectionExtensionParameters(requestId));
    } catch (caught) {
      setParameters(null);
      setError(toExtensionErrorMessage(caught));
    } finally {
      setIsLoadingParameters(false);
    }
  }, [requestId]);

  const loadDrafts = useCallback(
    async (fallbackQuestions: GeneratedQuestion[] = []) => {
      setIsLoadingDrafts(true);
      setDraftsError(null);
      try {
        const response = await getArchiveDrafts(requestId);
        const loadedDrafts = response.drafts ?? [];
        const loadedTargetId = response.target_question_id ?? null;
        setDrafts(loadedDrafts);
        setOriginalDrafts(structuredClone(loadedDrafts));
        setTargetQuestionId(loadedTargetId);
        // Als doppelt markierte Entwürfe standardmäßig abwählen.
        setSelectedDraftIds(
          loadedDrafts.filter((draft) => !draft.duplicate_of).map((draft) => draft.id),
        );

        if (loadedDrafts.length > 0) {
          const targetQuestion = loadedTargetId
            ? fallbackQuestions.find((question) => question.id === loadedTargetId)
            : undefined;
          let sharedCourses = targetQuestion?.course_ids
            ? [...targetQuestion.course_ids]
            : getSharedCourseIds(fallbackQuestions);
          if (!targetQuestion && parametersRef.current?.request_id === requestId) {
            sharedCourses = parametersRef.current.course_ids;
          } else if (!targetQuestion && typeof getCollectionExtensionParameters === 'function') {
            try {
              const loadedParams = await getCollectionExtensionParameters(requestId);
              setParameters(loadedParams);
              sharedCourses = loadedParams.course_ids;
            } catch {
              // Fallback auf lokal berechnete gemeinsame LVs beibalten.
            }
          }
          setSelectedCourseIds(sharedCourses);
        } else {
          setSelectedCourseIds([]);
        }
      } catch (caught) {
        setDrafts([]);
        setOriginalDrafts([]);
        setTargetQuestionId(null);
        setSelectedDraftIds([]);
        setDraftsError(toExtensionErrorMessage(caught));
      } finally {
        setIsLoadingDrafts(false);
      }
    },
    [requestId],
  );

  const toggleDraftSelection = useCallback((draftId: string) => {
    setSelectedDraftIds((previous) =>
      previous.includes(draftId)
        ? previous.filter((id) => id !== draftId)
        : [...previous, draftId],
    );
  }, []);

  const updateDraft = useCallback((updatedDraft: ArchiveDraft) => {
    setDrafts((previous) =>
      previous.map((draft) => (draft.id === updatedDraft.id ? updatedDraft : draft)),
    );
  }, []);

  const toggleCourseSelection = useCallback((courseId: string) => {
    setSelectedCourseIds((previous) =>
      previous.includes(courseId)
        ? previous.filter((id) => id !== courseId)
        : [...previous, courseId],
    );
  }, []);

  const acceptSelectedDrafts = useCallback(
    async (onCollectionReload?: () => Promise<void> | void): Promise<boolean> => {
      if (selectedDraftIds.length === 0 || isSubmittingDrafts) {
        return false;
      }
      setIsSubmittingDrafts(true);
      setDraftsError(null);
      try {
        const selectedDrafts = drafts.filter((draft) => selectedDraftIds.includes(draft.id));
        const changes = calculateQuestionDiff(selectedDrafts, originalDrafts);
        await acceptArchiveDrafts(requestId, {
          generated_question_ids: selectedDraftIds,
          changes,
          course_ids: selectedCourseIds,
        });
        setDrafts([]);
        setOriginalDrafts([]);
        setTargetQuestionId(null);
        setSelectedDraftIds([]);
        if (activeJob?.jobType === 'extend_questions' && activeJob.status === 'completed') {
          dismissJob();
        }
        await onCollectionReload?.();
        return true;
      } catch (caught) {
        setDraftsError(toExtensionErrorMessage(caught));
        return false;
      } finally {
        setIsSubmittingDrafts(false);
      }
    },
    [
      selectedDraftIds,
      isSubmittingDrafts,
      drafts,
      originalDrafts,
      requestId,
      selectedCourseIds,
      activeJob,
      dismissJob,
    ],
  );

  const replaceTargetQuestion = useCallback(
    async (onCollectionReload?: () => Promise<void> | void): Promise<boolean> => {
      const alternativeDraft = drafts[0];
      if (!targetQuestionId || !alternativeDraft || isSubmittingDrafts) {
        return false;
      }
      setIsSubmittingDrafts(true);
      setDraftsError(null);
      try {
        await replaceArchiveQuestion(targetQuestionId, alternativeDraft.id);
        setDrafts([]);
        setOriginalDrafts([]);
        setTargetQuestionId(null);
        setSelectedDraftIds([]);
        if (activeJob?.jobType === 'extend_questions' && activeJob.status === 'completed') {
          dismissJob();
        }
        await onCollectionReload?.();
        return true;
      } catch (caught) {
        setDraftsError(toExtensionErrorMessage(caught));
        return false;
      } finally {
        setIsSubmittingDrafts(false);
      }
    },
    [drafts, targetQuestionId, isSubmittingDrafts, activeJob, dismissJob],
  );

  const addAlternativeQuestion = useCallback(
    async (onCollectionReload?: () => Promise<void> | void): Promise<boolean> => {
      const alternativeDraft = drafts[0];
      if (!alternativeDraft || isSubmittingDrafts) {
        return false;
      }
      setIsSubmittingDrafts(true);
      setDraftsError(null);
      try {
        const changes = calculateQuestionDiff([alternativeDraft], originalDrafts);
        await acceptArchiveDrafts(requestId, {
          generated_question_ids: [alternativeDraft.id],
          changes,
          course_ids: selectedCourseIds,
        });
        setDrafts([]);
        setOriginalDrafts([]);
        setTargetQuestionId(null);
        setSelectedDraftIds([]);
        if (activeJob?.jobType === 'extend_questions' && activeJob.status === 'completed') {
          dismissJob();
        }
        await onCollectionReload?.();
        return true;
      } catch (caught) {
        setDraftsError(toExtensionErrorMessage(caught));
        return false;
      } finally {
        setIsSubmittingDrafts(false);
      }
    },
    [drafts, isSubmittingDrafts, originalDrafts, requestId, selectedCourseIds, activeJob, dismissJob],
  );

  const discardAllDrafts = useCallback(
    async (onCollectionReload?: () => Promise<void> | void): Promise<boolean> => {
      if (drafts.length === 0 || isSubmittingDrafts) {
        return false;
      }
      setIsSubmittingDrafts(true);
      setDraftsError(null);
      try {
        await discardArchiveDrafts(
          requestId,
          drafts.map((draft) => draft.id),
        );
        setDrafts([]);
        setOriginalDrafts([]);
        setTargetQuestionId(null);
        setSelectedDraftIds([]);
        if (activeJob?.jobType === 'extend_questions' && activeJob.status === 'completed') {
          dismissJob();
        }
        await onCollectionReload?.();
        return true;
      } catch (caught) {
        setDraftsError(toExtensionErrorMessage(caught));
        return false;
      } finally {
        setIsSubmittingDrafts(false);
      }
    },
    [drafts, isSubmittingDrafts, requestId, activeJob, dismissJob],
  );

  // Gibt true zurück, wenn ein Job gestartet wurde.
  const start = useCallback(
    async (count: number): Promise<boolean> => {
      if (startLock.current || hasActiveJob) return false;

      const validationError = validateExtensionCount(count);
      if (validationError) {
        setError(validationError);
        return false;
      }

      startLock.current = true;
      setIsStarting(true);
      setError(null);
      try {
        const result = await startCollectionExtension(requestId, count);
        addJob(result.job_id, 'extend_questions');
        return true;
      } catch (caught) {
        setError(toExtensionErrorMessage(caught));
        return false;
      } finally {
        startLock.current = false;
        setIsStarting(false);
      }
    },
    [requestId, hasActiveJob, addJob],
  );

  const regenerateQuestion = useCallback(
    async (questionId: string): Promise<boolean> => {
      if (startLock.current || hasActiveJob) return false;

      startLock.current = true;
      setIsStarting(true);
      setError(null);
      try {
        const result = await regenerateArchiveQuestion(questionId);
        addJob(result.job_id, 'extend_questions');
        return true;
      } catch (caught) {
        setError(toExtensionErrorMessage(caught));
        return false;
      } finally {
        startLock.current = false;
        setIsStarting(false);
      }
    },
    [hasActiveJob, addJob],
  );

  const resetError = useCallback(() => setError(null), []);

  return {
    parameters,
    isLoadingParameters,
    isStarting,
    hasActiveJob,
    error,
    extensionJobError,
    drafts,
    targetQuestionId,
    selectedDraftIds,
    selectedCourseIds,
    isLoadingDrafts,
    isSubmittingDrafts,
    draftsError,
    loadParameters,
    loadDrafts,
    toggleDraftSelection,
    updateDraft,
    toggleCourseSelection,
    acceptSelectedDrafts,
    replaceTargetQuestion,
    addAlternativeQuestion,
    discardAllDrafts,
    regenerateQuestion,
    start,
    resetError,
  };
}

