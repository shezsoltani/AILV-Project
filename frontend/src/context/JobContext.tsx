// src/context/JobContext.tsx
// Globaler Zustand für asynchrone KI-Jobs: Polling, Fortschritt und Statusanzeige.

import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { getJobStatus } from '../services/jobsApi';
import { ApiError, NetworkError } from '../error-handling/AppErrors';
import { getUserFriendlyMessage } from '../error-handling/errorMappers';
import type { JobStatusResponse } from '../types/jobs';
import { useAuth } from './AuthContext';

export type JobType = 'generate_questions' | 'generate_slides' | 'extend_questions';
type JobStatus = 'pending' | 'running' | 'completed' | 'failed';

// Diese Angaben kennt nur das Frontend; sie werden im localStorage gemerkt.
interface TrackedJob {
  jobId: string;
  jobType: JobType;
  courseIds: string[];
}

export interface ActiveJob extends TrackedJob {
  status: JobStatus;
  progress: number;
  batchCurrent: number;
  batchTotal: number;
  batchRetrying: boolean;
  stageLabel: string | null;
  resultData: unknown | null;
  errorMessage: string | null;
  isReconnecting: boolean;
}

interface JobContextValue {
  activeJob: ActiveJob | null;
  addJob: (jobId: string, jobType: JobType, courseIds?: string[]) => void;
  dismissJob: () => void;
}

const JobContext = createContext<JobContextValue | undefined>(undefined);
const ACTIVE_JOB_STORAGE_KEY = 'activeJobId';
const POLLING_INTERVAL_MS = 2000; // Backend alle 2 Sekunden befragen
const MAX_CONSECUTIVE_FAILURES = 15; // rund 30 Sekunden, z. B. für einen Neustart des Backends

function readStoredJob(): TrackedJob | null {
  try {
    const stored = JSON.parse(localStorage.getItem(ACTIVE_JOB_STORAGE_KEY) ?? 'null');
    if (!stored?.jobId || !stored.jobType) return null;
    // Ältere Einträge enthalten noch keine courseIds.
    return { jobId: stored.jobId, jobType: stored.jobType, courseIds: stored.courseIds ?? [] };
  } catch {
    return null;
  }
}

function createPendingJob(job: TrackedJob): ActiveJob {
  return {
    ...job,
    status: 'pending',
    progress: 0,
    batchCurrent: 0,
    batchTotal: 1,
    batchRetrying: false,
    stageLabel: null,
    resultData: null,
    errorMessage: null,
    isReconnecting: false,
  };
}

function toActiveJob(job: TrackedJob, response: JobStatusResponse): ActiveJob {
  return {
    ...job,
    status: response.status as JobStatus,
    progress: response.progress,
    batchCurrent: response.batch_current,
    batchTotal: response.batch_total,
    batchRetrying: response.batch_retrying ?? false,
    stageLabel: response.stage_label,
    resultData: response.result_data,
    errorMessage: response.error_message,
    isReconnecting: false,
  };
}

function isTemporaryError(error: unknown): boolean {
  return error instanceof NetworkError || (error instanceof ApiError && (error.statusCode ?? 0) >= 500);
}

interface JobContextProviderProps {
  children: React.ReactNode;
}

export function JobContextProvider({ children }: JobContextProviderProps) {
  const { isAuthenticated } = useAuth();
  const [trackedJob, setTrackedJob] = useState<TrackedJob | null>(readStoredJob);
  const [activeJob, setActiveJob] = useState<ActiveJob | null>(null);

  // Registriert einen neuen Job — ersetzt sofort einen eventuell noch laufenden.
  function addJob(jobId: string, jobType: JobType, courseIds: string[] = []): void {
    const job = { jobId, jobType, courseIds };
    setTrackedJob(job);
    setActiveJob(createPendingJob(job));
    localStorage.setItem(ACTIVE_JOB_STORAGE_KEY, JSON.stringify(job));
  }

  function dismissJob(): void {
    localStorage.removeItem(ACTIVE_JOB_STORAGE_KEY);
    setTrackedJob(null);
    setActiveJob(null);
  }

  useEffect(
    function resetJobAfterLogout() {
      if (!isAuthenticated) {
        dismissJob();
      }
    },
    [isAuthenticated]
  );

  useEffect(
    function pollTrackedJob() {
      if (!trackedJob) return;

      const job = trackedJob;
      let isStopped = false;
      let failures = 0;
      let timeoutId: number;

      async function poll(): Promise<void> {
        try {
          const response = await getJobStatus(job.jobId);
          if (isStopped) return;
          failures = 0;
          setActiveJob(toActiveJob(job, response));
          if (response.status === 'failed') {
            // Ein Fehler wird einmal gemeldet und kommt nach dem Neuladen nicht wieder.
            localStorage.removeItem(ACTIVE_JOB_STORAGE_KEY);
            return;
          }
          if (response.status === 'completed') return;
        } catch (error) {
          if (isStopped) return;
          failures += 1;
          const isTemporary = isTemporaryError(error);
          if (!isTemporary) {
            localStorage.removeItem(ACTIVE_JOB_STORAGE_KEY);
          }
          if (!isTemporary || failures >= MAX_CONSECUTIVE_FAILURES) {
            // Ein nach dem Neuladen nicht mehr abrufbarer Job wird ohne Meldung vergessen.
            setActiveJob((previous) => previous && {
              ...previous,
              status: 'failed',
              errorMessage: getUserFriendlyMessage(error),
              isReconnecting: false,
            });
            return;
          }
          setActiveJob((previous) => ({
            ...(previous ?? createPendingJob(job)),
            isReconnecting: true,
          }));
        }
        timeoutId = window.setTimeout(poll, POLLING_INTERVAL_MS);
      }

      // Ein wiederhergestellter Job wird erst nach der ersten Antwort angezeigt, daher sofort abfragen.
      timeoutId = window.setTimeout(poll, activeJob ? POLLING_INTERVAL_MS : 0);

      return function stopPolling() {
        isStopped = true;
        window.clearTimeout(timeoutId);
      };
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps -- activeJob ändert sich mit jeder Antwort und würde die Abfrage neu starten
    [trackedJob]
  );

  const value = useMemo<JobContextValue>(
    function () {
      return { activeJob, addJob, dismissJob };
    },
    [activeJob]
  );

  return <JobContext.Provider value={value}>{children}</JobContext.Provider>;
}

export function useJobContext(): JobContextValue {
  const context = useContext(JobContext);

  if (!context) {
    throw new Error('useJobContext must be used within a JobContextProvider');
  }

  return context;
}
