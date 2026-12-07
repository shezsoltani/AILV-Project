// src/pages/evaluation/EvaluationRunPage.tsx
// Evaluierung (SCRUM-20): Ergebnisse eines Testlaufs pro Frage mit kurzer Zusammenfassung.
// Solange der Lauf noch läuft, wird die Seite regelmäßig aktualisiert.

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Info } from 'lucide-react';
import { ErrorBanner } from '../../components/shared';
import { ResultTable, RunStatusBadge } from '../../components/evaluation';
import { getRun } from '../../services/evaluationApi';
import { getJobStatus } from '../../services/jobsApi';
import { getEvaluationErrorMessage } from '../../error-handling/errorMappers';
import { ApiError } from '../../error-handling/AppErrors';
import type { EvaluationRunDetail } from '../../types/evaluation';
import { formatDateToGerman } from '../../utils/dateUtils';
import {
  formatDuration,
  formatModel,
  formatPercent,
  formatScore,
  isRunActive,
} from '../../utils/evaluationFormat';

export const RUN_REFRESH_INTERVAL_MS = 3000;
const JOB_CANCELLED_MESSAGE = 'Generierung wurde vom Nutzer abgebrochen.';

type ResultFilter = 'all' | 'mismatch';

export const EvaluationRunPage: React.FC = () => {
  const { runId = '' } = useParams<{ runId: string }>();

  const [run, setRun] = useState<EvaluationRunDetail | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [refreshError, setRefreshError] = useState<string | null>(null);
  const [notFound, setNotFound] = useState(false);
  // undefined = Grund noch nicht geladen, null = kein Grund bekannt
  const [jobMessage, setJobMessage] = useState<string | null | undefined>(undefined);
  const [filter, setFilter] = useState<ResultFilter>('all');

  const isMounted = useRef(true);
  useEffect(() => {
    isMounted.current = true;
    return () => {
      isMounted.current = false;
    };
  }, []);

  const load = useCallback(
    async (options?: { silent?: boolean }) => {
      const silent = options?.silent ?? false;
      if (!silent) {
        setIsLoading(true);
        setLoadError(null);
        setNotFound(false);
      }
      try {
        const loaded = await getRun(runId);
        if (!isMounted.current) return;
        setRun(loaded);
        setRefreshError(null);
      } catch (error) {
        if (!isMounted.current) return;
        if (error instanceof ApiError && error.statusCode === 404) {
          setNotFound(true);
          setRun(null);
        } else if (silent) {
          setRefreshError(`Aktualisieren fehlgeschlagen. ${getEvaluationErrorMessage(error)}`);
        } else {
          setLoadError(getEvaluationErrorMessage(error));
        }
      } finally {
        if (isMounted.current && !silent) setIsLoading(false);
      }
    },
    [runId]
  );

  useEffect(() => {
    void load();
  }, [load]);

  const active = run !== null && isRunActive(run.status);

  // Während der Lauf noch läuft: regelmäßig neu laden.
  useEffect(() => {
    if (!active) return;
    const timer = window.setTimeout(() => void load({ silent: true }), RUN_REFRESH_INTERVAL_MS);
    return () => window.clearTimeout(timer);
  }, [active, run, load]);

  // Bei abgebrochenen oder fehlgeschlagenen Läufen den Grund aus dem Job holen.
  const failedJobId = run?.status === 'failed' ? run.job_id : null;
  useEffect(() => {
    setJobMessage(undefined);
    if (!failedJobId) return;
    let cancelled = false;
    getJobStatus(failedJobId)
      .then((job) => {
        if (!cancelled) setJobMessage(job.error_message);
      })
      .catch(() => {
        // Ohne Grund wird nur der allgemeine Hinweis angezeigt.
        if (!cancelled) setJobMessage(null);
      });
    return () => {
      cancelled = true;
    };
  }, [failedJobId]);

  const visibleResults = useMemo(() => {
    if (!run) return [];
    if (filter === 'mismatch') {
      return run.results.filter((result) => result.score === null || !result.matched);
    }
    return run.results;
  }, [run, filter]);

  const backTarget = run ? `/evaluation/test-sets/${run.test_set_id}` : '/evaluation';
  const backLink = (
    <Link to={backTarget} className="evaluation-back-link">
      <ArrowLeft size={16} aria-hidden="true" />
      {run ? `Zurück zu „${run.test_set_name}“` : 'Alle Test-Sets'}
    </Link>
  );

  if (isLoading) {
    return (
      <div className="page evaluation-page">
        {backLink}
        <div className="archive-loading-state" role="status">
          <div className="archive-loading-spinner" aria-hidden="true"></div>
          <p>Ergebnisse werden geladen...</p>
        </div>
      </div>
    );
  }

  if (notFound) {
    return (
      <div className="page evaluation-page">
        {backLink}
        <div className="archive-empty-state">
          <p className="archive-empty-state-title">Testlauf nicht gefunden</p>
          <p className="archive-empty-state-description">
            Diesen Testlauf gibt es nicht (mehr). Vielleicht wurde das Test-Set gelöscht.
          </p>
        </div>
      </div>
    );
  }

  if (loadError || !run) {
    return (
      <div className="page evaluation-page">
        {backLink}
        <div className="evaluation-load-error">
          <ErrorBanner message={loadError} className="evaluation-banner" />
          <button type="button" className="secondary-button" onClick={() => void load()}>
            Erneut laden
          </button>
        </div>
      </div>
    );
  }

  const total = run.item_count;
  const resultCount = run.results.length;
  const missing = Math.max(0, total - resultCount);
  const unscored = run.results.filter((result) => result.answer !== null && result.score === null)
    .length;
  const mismatchCount = run.results.filter((result) => result.score === null || !result.matched)
    .length;

  return (
    <div className="page evaluation-page">
      {backLink}

      <header className="evaluation-header">
        <div className="evaluation-header-main">
          <p className="evaluation-eyebrow">Testlauf</p>
          <h1 className="page-title evaluation-title">{run.test_set_name}</h1>
          <div className="course-item-meta">
            <RunStatusBadge status={run.status} />
            <span className="evaluation-meta-text">{formatModel(run.provider, run.model)}</span>
            <span className="course-item-date">
              Gestartet: {formatDateToGerman(run.created_at)}
              {run.finished_at && ` · Beendet: ${formatDateToGerman(run.finished_at)}`}
            </span>
          </div>
        </div>
      </header>

      {active && (
        <div className="info-banner evaluation-banner" role="status">
          <div className="info-banner-content">
            <span className="evaluation-spinner evaluation-spinner--small" aria-hidden="true" />
            <span>
              Der Testlauf läuft noch: {resultCount} von {total} Fragen beantwortet. Die Seite
              aktualisiert sich automatisch.
            </span>
          </div>
        </div>
      )}

      {run.status === 'failed' && (
        <div className="error-banner evaluation-banner" role="alert">
          <div className="error-banner-content">
            <span>
              {jobMessage === JOB_CANCELLED_MESSAGE
                ? 'Der Testlauf wurde abgebrochen.'
                : jobMessage
                  ? `Der Testlauf ist fehlgeschlagen. ${jobMessage}`
                  : 'Der Testlauf wurde abgebrochen oder ist fehlgeschlagen.'}{' '}
              {resultCount > 0
                ? 'Die bis dahin beantworteten Fragen sind unten aufgeführt.'
                : 'Es wurde keine Frage beantwortet.'}
            </span>
          </div>
        </div>
      )}

      <ErrorBanner message={refreshError} className="evaluation-banner" />

      <section className="evaluation-summary" aria-label="Zusammenfassung">
        <div className="evaluation-stat evaluation-stat--primary">
          <span className="evaluation-stat-label">Übereinstimmend</span>
          <span className="evaluation-stat-value">
            {run.matched_count} von {total}
          </span>
          <span className="evaluation-stat-hint">{formatPercent(run.matched_count, total)}</span>
        </div>
        <div className="evaluation-stat">
          <span className="evaluation-stat-label">Ø Score</span>
          <span className="evaluation-stat-value">{formatScore(run.average_score)}</span>
          <span className="evaluation-stat-hint">
            Schwellwert {formatScore(run.match_threshold)}
          </span>
        </div>
        <div className="evaluation-stat">
          <span className="evaluation-stat-label">Ø Antwortzeit</span>
          <span className="evaluation-stat-value">{formatDuration(run.average_duration_ms)}</span>
          <span className="evaluation-stat-hint">pro Frage</span>
        </div>
        <div className="evaluation-stat">
          <span className="evaluation-stat-label">Beantwortet</span>
          <span className="evaluation-stat-value">
            {run.answered_count} von {total}
          </span>
          <span className="evaluation-stat-hint">
            {run.error_count > 0
              ? `${run.error_count} ohne Antwort`
              : unscored > 0
                ? `${unscored} ohne Score`
                : 'alle mit Score'}
          </span>
        </div>
      </section>

      <details className="evaluation-note">
        <summary>
          <Info size={16} aria-hidden="true" />
          Wie wird bewertet?
        </summary>
        <p>
          Die Antwort des Modells und die erwartete Antwort werden mit dem Embedding-Modell{' '}
          <code>{run.embedding_model}</code> verglichen. Der Score reicht von 0 (nichts gemeinsam)
          bis 1 (inhaltlich gleich). Ab {formatScore(run.match_threshold)} gilt die Antwort als
          übereinstimmend.
        </p>
        <p>
          Der Score misst Ähnlichkeit, nicht Richtigkeit: Eine Antwort zum richtigen Thema mit
          falschen Zahlen kann trotzdem einen hohen Score bekommen. Auffällige Antworten bitte
          selbst prüfen.
        </p>
      </details>

      <section className="evaluation-section" aria-labelledby="evaluation-results-title">
        <div className="evaluation-section-header">
          <h2 id="evaluation-results-title" className="courses-list-title">
            Ergebnisse pro Frage
            <span className="courses-list-count">{resultCount}</span>
          </h2>
          {resultCount > 0 && (
            <div className="evaluation-filter" role="group" aria-label="Ergebnisse filtern">
              <button
                type="button"
                className={'evaluation-filter-button' + (filter === 'all' ? ' is-active' : '')}
                aria-pressed={filter === 'all'}
                onClick={() => setFilter('all')}
              >
                Alle ({resultCount})
              </button>
              <button
                type="button"
                className={'evaluation-filter-button' + (filter === 'mismatch' ? ' is-active' : '')}
                aria-pressed={filter === 'mismatch'}
                onClick={() => setFilter('mismatch')}
              >
                Nicht übereinstimmend ({mismatchCount})
              </button>
            </div>
          )}
        </div>

        {!active && missing > 0 && resultCount > 0 && (
          <p className="form-helper">
            {missing === 1
              ? 'Eine Frage wurde in diesem Lauf nicht beantwortet.'
              : `${missing} Fragen wurden in diesem Lauf nicht beantwortet.`}
          </p>
        )}

        {resultCount === 0 ? (
          <div className="archive-empty-state evaluation-empty">
            <p className="archive-empty-state-title">Noch keine Ergebnisse</p>
            <p className="archive-empty-state-description">
              {active
                ? 'Die ersten Antworten erscheinen hier, sobald das Modell sie geliefert hat.'
                : 'In diesem Testlauf wurde keine Frage beantwortet.'}
            </p>
          </div>
        ) : visibleResults.length === 0 ? (
          <div className="archive-empty-state evaluation-empty">
            <p className="archive-empty-state-title">Alle Antworten stimmen überein</p>
            <p className="archive-empty-state-description">
              Es gibt keine Antwort unter dem Schwellwert und keine ohne Score.
            </p>
          </div>
        ) : (
          <ResultTable results={visibleResults} />
        )}
      </section>
    </div>
  );
};
