// src/components/evaluation/RunProgress.tsx
// Fortschritt eines laufenden Testlaufs mit Abbrechen-Button (SCRUM-20).

import React from 'react';
import { ErrorBanner } from '../shared';
import type { EvaluationJobState } from '../../hooks/evaluation/useEvaluationJob';

interface RunProgressProps {
  job: EvaluationJobState | null;
  modelLabel: string;
  itemCount: number;
  pollError: string | null;
  cancelError: string | null;
  isCancelling: boolean;
  onCancelClick: () => void;
  onRetry: () => void;
}

export const RunProgress: React.FC<RunProgressProps> = ({
  job,
  modelLabel,
  itemCount,
  pollError,
  cancelError,
  isCancelling,
  onCancelClick,
  onRetry,
}) => {
  const total = job && job.batchTotal > 0 ? job.batchTotal : itemCount;
  const answered = job ? Math.min(job.batchCurrent, total) : 0;
  const percent = job ? Math.min(100, Math.max(0, Math.floor(job.progress))) : 0;
  const text =
    job?.stageLabel ??
    (job?.status === 'running' ? 'Testlauf läuft …' : 'Testlauf wird vorbereitet …');

  return (
    <div className="evaluation-progress" role="status" aria-live="polite">
      <div className="evaluation-progress-header">
        <span className="evaluation-spinner" aria-hidden="true" />
        <div className="evaluation-progress-text">
          <p className="evaluation-progress-title">{text}</p>
          <p className="evaluation-progress-meta">
            {modelLabel} · {answered} von {total} Fragen
          </p>
        </div>
        <span className="evaluation-progress-percent">{percent} %</span>
      </div>

      <div
        className="evaluation-progress-track"
        role="progressbar"
        aria-label="Fortschritt des Testlaufs"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
      >
        <div className="evaluation-progress-fill" style={{ width: `${percent}%` }} />
      </div>

      <ErrorBanner message={pollError} className="evaluation-banner" />
      <ErrorBanner message={cancelError} className="evaluation-banner" />

      <div className="evaluation-progress-actions">
        <p className="form-helper">
          Sie können die Seite verlassen; der Testlauf läuft im Hintergrund weiter.
        </p>
        {pollError ? (
          <button type="button" className="secondary-button" onClick={onRetry}>
            Erneut abfragen
          </button>
        ) : (
          <button
            type="button"
            className="course-button course-button--danger"
            onClick={onCancelClick}
            disabled={isCancelling}
          >
            {isCancelling ? 'Wird abgebrochen…' : 'Testlauf abbrechen'}
          </button>
        )}
      </div>
    </div>
  );
};
