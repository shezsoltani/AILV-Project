// src/hooks/questions/useCollectionExtension.ts
// Startet die Erweiterung einer Sammlung: Parameter laden, Anzahl validieren,
// Job starten (mit Sperre gegen Doppelklick) und Fehler verständlich aufbereiten.

import { useCallback, useRef, useState } from 'react';
import { useJobContext } from '../../context/JobContext';
import { ApiError, NetworkError } from '../../error-handling/AppErrors';
import {
  getCollectionExtensionParameters,
  startCollectionExtension,
} from '../../services/questionsApi';
import {
  EXTENSION_COUNT_MAX,
  EXTENSION_COUNT_MIN,
  type CollectionExtensionParameters,
} from '../../types/collectionExtension';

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

export function useCollectionExtension(requestId: string) {
  const { activeJob, addJob } = useJobContext();
  const [parameters, setParameters] = useState<CollectionExtensionParameters | null>(null);
  const [isLoadingParameters, setIsLoadingParameters] = useState(false);
  const [isStarting, setIsStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const startLock = useRef(false); // synchron, da setState bei Doppelklick zu spät greift

  const hasActiveJob = activeJob?.status === 'pending' || activeJob?.status === 'running';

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

  const resetError = useCallback(() => setError(null), []);

  return {
    parameters,
    isLoadingParameters,
    isStarting,
    hasActiveJob,
    error,
    loadParameters,
    start,
    resetError,
  };
}

