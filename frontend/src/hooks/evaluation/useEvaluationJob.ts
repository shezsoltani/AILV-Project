// src/hooks/evaluation/useEvaluationJob.ts
// Verfolgt den Job eines laufenden Testlaufs (SCRUM-20): fragt den Status regelmäßig ab
// und bricht ihn auf Wunsch ab. Unabhängig vom globalen JobContext, damit ein Testlauf
// eine gleichzeitig laufende Fragen- oder Foliengenerierung nicht aus der Statusleiste verdrängt.

import { useCallback, useEffect, useRef, useState } from 'react';
import { cancelJob, getJobStatus } from '../../services/jobsApi';
import { getUserFriendlyMessage } from '../../error-handling/errorMappers';
import type { JobStatusResponse } from '../../types/jobs';

export const EVALUATION_POLLING_INTERVAL_MS = 2000;
// So viele Fehlversuche hintereinander, bevor das Abfragen aufhört.
const MAX_POLL_FAILURES = 3;

export interface EvaluationJobState {
  status: string;
  progress: number;
  batchCurrent: number;
  batchTotal: number;
  stageLabel: string | null;
  errorMessage: string | null;
}

function toState(response: JobStatusResponse): EvaluationJobState {
  return {
    status: response.status,
    progress: response.progress,
    batchCurrent: response.batch_current,
    batchTotal: response.batch_total,
    stageLabel: response.stage_label,
    errorMessage: response.error_message,
  };
}

function isFinished(status: string): boolean {
  return status === 'completed' || status === 'failed';
}

export interface UseEvaluationJobResult {
  job: EvaluationJobState | null;
  pollError: string | null;
  isCancelling: boolean;
  cancelError: string | null;
  cancel: () => Promise<void>;
  retry: () => void;
}

export function useEvaluationJob(
  jobId: string | null,
  onFinished: (state: EvaluationJobState) => void
): UseEvaluationJobResult {
  const [job, setJob] = useState<EvaluationJobState | null>(null);
  const [pollError, setPollError] = useState<string | null>(null);
  const [isCancelling, setIsCancelling] = useState(false);
  const [cancelError, setCancelError] = useState<string | null>(null);
  const [restartKey, setRestartKey] = useState(0);

  const onFinishedRef = useRef(onFinished);
  onFinishedRef.current = onFinished;
  // Pro Job nur einmal "fertig" melden (Abbruch und Abfrage können sich überschneiden).
  const finishedJobRef = useRef<string | null>(null);

  const reportFinished = useCallback((id: string, state: EvaluationJobState) => {
    if (finishedJobRef.current === id) return;
    finishedJobRef.current = id;
    onFinishedRef.current(state);
  }, []);

  useEffect(() => {
    setJob(null);
    setPollError(null);
    setCancelError(null);
    setIsCancelling(false);
  }, [jobId]);

  useEffect(() => {
    if (!jobId) return;

    let stopped = false;
    let failures = 0;
    let timerId: number | undefined;

    async function poll() {
      if (stopped || !jobId) return;
      try {
        const response = await getJobStatus(jobId);
        if (stopped) return;
        failures = 0;
        const state = toState(response);
        setJob(state);
        setPollError(null);
        if (isFinished(state.status)) {
          reportFinished(jobId, state);
          return;
        }
      } catch (error) {
        if (stopped) return;
        failures += 1;
        if (failures >= MAX_POLL_FAILURES) {
          setPollError(
            `Der Fortschritt konnte nicht abgerufen werden. ${getUserFriendlyMessage(error)}`
          );
          return;
        }
      }
      timerId = window.setTimeout(poll, EVALUATION_POLLING_INTERVAL_MS);
    }

    void poll();

    return () => {
      stopped = true;
      if (timerId !== undefined) window.clearTimeout(timerId);
    };
  }, [jobId, restartKey, reportFinished]);

  const cancel = useCallback(async () => {
    if (!jobId || isCancelling) return;
    setIsCancelling(true);
    setCancelError(null);
    try {
      const response = await cancelJob(jobId);
      const state = toState(response);
      setJob(state);
      if (isFinished(state.status)) {
        reportFinished(jobId, state);
      }
    } catch (error) {
      setCancelError(`Der Testlauf konnte nicht abgebrochen werden. ${getUserFriendlyMessage(error)}`);
    } finally {
      setIsCancelling(false);
    }
  }, [jobId, isCancelling, reportFinished]);

  const retry = useCallback(() => {
    setPollError(null);
    setRestartKey((key) => key + 1);
  }, []);

  return { job, pollError, isCancelling, cancelError, cancel, retry };
}
