// src/pages/evaluation/EvaluationTestSetPage.tsx
// Evaluierung (SCRUM-20): ein Test-Set mit seinen Testfragen, dem Start eines Testlaufs
// (KI-Auswahl aus SCRUM-71), dem Fortschritt mit Abbrechen und der Liste der bisherigen Läufe.

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, ListChecks, Play, Plus } from 'lucide-react';
import { AiModelSelect, ConfirmDialog, ErrorBanner } from '../../components/shared';
import {
  ItemFormModal,
  ItemTable,
  RunList,
  RunProgress,
  TestSetFormModal,
} from '../../components/evaluation';
import {
  addItem,
  deleteItem,
  deleteTestSet,
  getTestSet,
  listRuns,
  startRun,
  updateItem,
  updateTestSet,
} from '../../services/evaluationApi';
import {
  useGenerationModels,
  type GenerationSelection,
} from '../../hooks/shared/useGenerationModels';
import {
  useEvaluationJob,
  type EvaluationJobState,
} from '../../hooks/evaluation/useEvaluationJob';
import { getEvaluationErrorMessage } from '../../error-handling/errorMappers';
import { ApiError } from '../../error-handling/AppErrors';
import type {
  EvaluationItem,
  EvaluationItemInput,
  EvaluationRun,
  EvaluationTestSetDetail,
  EvaluationTestSetInput,
} from '../../types/evaluation';
import { formatCount, formatModel, isRunActive } from '../../utils/evaluationFormat';
import {
  LANGUAGE_LABELS,
  MAX_ITEMS_PER_TEST_SET,
} from '../../validators/evaluationValidator';
import type { EvaluationLocationState } from './EvaluationPage';

const SUCCESS_MESSAGE_TIME_MS = 6000;
// Text, den DELETE /api/jobs/{job_id} beim Abbrechen setzt (routes_jobs.py).
const JOB_CANCELLED_MESSAGE = 'Generierung wurde vom Nutzer abgebrochen.';

interface ActiveRun {
  runId: string;
  jobId: string;
  modelLabel: string;
}

type PendingConfirm =
  | { kind: 'delete-item'; item: EvaluationItem }
  | { kind: 'delete-set' }
  | { kind: 'cancel-run' };

type ItemDialog = { mode: 'add' } | { mode: 'edit'; item: EvaluationItem } | null;

function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.statusCode === 404;
}

export const EvaluationTestSetPage: React.FC = () => {
  const { testSetId = '' } = useParams<{ testSetId: string }>();
  const navigate = useNavigate();
  const location = useLocation();

  const [testSet, setTestSet] = useState<EvaluationTestSetDetail | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [notFound, setNotFound] = useState(false);

  const [runs, setRuns] = useState<EvaluationRun[]>([]);
  const [runsError, setRunsError] = useState<string | null>(null);

  const [itemDialog, setItemDialog] = useState<ItemDialog>(null);
  const [isEditingSet, setIsEditingSet] = useState(false);
  const [pendingConfirm, setPendingConfirm] = useState<PendingConfirm | null>(null);
  const [isConfirming, setIsConfirming] = useState(false);

  const [selection, setSelection] = useState<GenerationSelection>({
    provider: 'openai',
    model: '',
  });
  const [isStarting, setIsStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [activeRun, setActiveRun] = useState<ActiveRun | null>(null);
  const [runResult, setRunResult] = useState<
    { kind: 'success' | 'error'; text: string; runId: string } | null
  >(null);

  const [actionError, setActionError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(
    (location.state as EvaluationLocationState | null)?.successMessage ?? null
  );

  const isMounted = useRef(true);
  // Jobs, deren Ende schon gemeldet wurde: nicht erneut als „läuft“ verfolgen,
  // falls die Liste kurz noch den alten Status zeigt.
  const finishedJobs = useRef(new Set<string>());

  useEffect(() => {
    isMounted.current = true;
    return () => {
      isMounted.current = false;
    };
  }, []);

  // Die Meldung aus der Weiterleitung nur einmal zeigen (nicht nach einem Neuladen).
  useEffect(() => {
    if ((location.state as EvaluationLocationState | null)?.successMessage) {
      navigate(location.pathname, { replace: true, state: null });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!successMessage) return;
    const timer = window.setTimeout(() => setSuccessMessage(null), SUCCESS_MESSAGE_TIME_MS);
    return () => window.clearTimeout(timer);
  }, [successMessage]);

  // Laufenden Testlauf aus der Liste übernehmen (z. B. nach Neuladen der Seite).
  const pickActiveRun = useCallback((loadedRuns: EvaluationRun[]) => {
    const running = loadedRuns.find(
      (run) => isRunActive(run.status) && run.job_id && !finishedJobs.current.has(run.job_id)
    );
    setActiveRun((current) => {
      if (current) return current;
      if (!running || !running.job_id) return null;
      return {
        runId: running.id,
        jobId: running.job_id,
        modelLabel: formatModel(running.provider, running.model),
      };
    });
  }, []);

  const loadRuns = useCallback(async () => {
    try {
      const loaded = await listRuns(testSetId);
      if (!isMounted.current) return;
      setRuns(loaded);
      setRunsError(null);
      pickActiveRun(loaded);
    } catch (error) {
      if (isMounted.current) {
        setRunsError(`Die Testläufe konnten nicht geladen werden. ${getEvaluationErrorMessage(error)}`);
      }
    }
  }, [testSetId, pickActiveRun]);

  const loadAll = useCallback(async () => {
    setIsLoading(true);
    setLoadError(null);
    setNotFound(false);
    try {
      const loaded = await getTestSet(testSetId);
      if (!isMounted.current) return;
      setTestSet(loaded);
      await loadRuns();
    } catch (error) {
      if (!isMounted.current) return;
      if (isNotFound(error)) {
        setNotFound(true);
      } else {
        setLoadError(getEvaluationErrorMessage(error));
      }
    } finally {
      if (isMounted.current) setIsLoading(false);
    }
  }, [testSetId, loadRuns]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  // --- KI-Auswahl (gemeinsame Komponente aus SCRUM-71) -----------------------
  const generationModels = useGenerationModels({
    selection,
    onSelectionChange: (next) => setSelection(next),
    isLocked: isStarting || activeRun !== null,
  });

  // --- Fortschritt des laufenden Testlaufs ----------------------------------
  const activeRunRef = useRef<ActiveRun | null>(null);
  activeRunRef.current = activeRun;

  const handleRunFinished = useCallback(
    (state: EvaluationJobState) => {
      const finished = activeRunRef.current;
      if (!finished) return;
      finishedJobs.current.add(finished.jobId);
      if (state.status === 'completed') {
        setRunResult({
          kind: 'success',
          text: 'Der Testlauf ist abgeschlossen.',
          runId: finished.runId,
        });
      } else {
        setRunResult({
          kind: 'error',
          text:
            state.errorMessage === JOB_CANCELLED_MESSAGE
              ? 'Der Testlauf wurde abgebrochen. Bereits beantwortete Fragen bleiben gespeichert.'
              : `Der Testlauf ist fehlgeschlagen. ${state.errorMessage ?? ''}`.trim(),
          runId: finished.runId,
        });
      }
      setActiveRun(null);
      void loadRuns();
    },
    [loadRuns]
  );

  const runJob = useEvaluationJob(activeRun?.jobId ?? null, handleRunFinished);

  // --- Aktionen ------------------------------------------------------------
  const itemCount = testSet?.items.length ?? 0;
  const isFull = itemCount >= MAX_ITEMS_PER_TEST_SET;
  const isBusy = isConfirming || isStarting;

  function clearMessages() {
    setActionError(null);
    setSuccessMessage(null);
  }

  function handleGone() {
    setNotFound(true);
    setTestSet(null);
  }

  async function handleItemSubmit(input: EvaluationItemInput): Promise<string | null> {
    if (!testSet || !itemDialog) return null;
    try {
      if (itemDialog.mode === 'add') {
        const created = await addItem(testSet.id, input);
        setTestSet((previous) =>
          previous
            ? { ...previous, items: [...previous.items, created], item_count: previous.items.length + 1 }
            : previous
        );
        setSuccessMessage(`Frage ${created.position} wurde hinzugefügt.`);
      } else {
        const updated = await updateItem(itemDialog.item.id, input);
        setTestSet((previous) =>
          previous
            ? {
                ...previous,
                items: previous.items.map((item) => (item.id === updated.id ? updated : item)),
              }
            : previous
        );
        setSuccessMessage(`Frage ${updated.position} wurde gespeichert.`);
      }
      setItemDialog(null);
      return null;
    } catch (error) {
      if (isNotFound(error)) {
        setItemDialog(null);
        setActionError('Diese Frage oder dieses Test-Set gibt es nicht mehr. Die Seite wurde neu geladen.');
        void loadAll();
        return null;
      }
      return getEvaluationErrorMessage(error);
    }
  }

  async function handleSetSubmit(input: EvaluationTestSetInput): Promise<string | null> {
    if (!testSet) return null;
    try {
      const updated = await updateTestSet(testSet.id, input);
      setTestSet(updated);
      setIsEditingSet(false);
      setSuccessMessage('Die Änderungen wurden gespeichert.');
      return null;
    } catch (error) {
      if (isNotFound(error)) {
        setIsEditingSet(false);
        handleGone();
        return null;
      }
      return getEvaluationErrorMessage(error);
    }
  }

  async function handleConfirm() {
    if (!pendingConfirm || !testSet || isConfirming) return;
    const action = pendingConfirm;
    setIsConfirming(true);
    try {
      if (action.kind === 'delete-item') {
        await deleteItem(action.item.id);
        // Positionen rücken im Backend nach; die Liste neu laden statt selbst zu rechnen.
        const reloaded = await getTestSet(testSet.id);
        setTestSet(reloaded);
        setSuccessMessage(`Frage ${action.item.position} wurde gelöscht.`);
      } else if (action.kind === 'delete-set') {
        await deleteTestSet(testSet.id);
        navigate('/evaluation');
        return;
      } else {
        await runJob.cancel();
      }
    } catch (error) {
      if (isNotFound(error) && action.kind === 'delete-set') {
        navigate('/evaluation');
        return;
      }
      if (isNotFound(error)) {
        setActionError('Diese Frage gibt es nicht mehr. Die Liste wurde aktualisiert.');
        void loadAll();
      } else {
        setActionError(getEvaluationErrorMessage(error));
      }
    } finally {
      if (isMounted.current) {
        setIsConfirming(false);
        setPendingConfirm(null);
      }
    }
  }

  async function handleStartRun() {
    if (!testSet || isStarting || activeRun) return;
    setStartError(null);
    setRunResult(null);
    clearMessages();

    if (itemCount === 0) {
      setStartError('Das Test-Set enthält noch keine Fragen.');
      return;
    }
    if (!generationModels.checkSelectionBeforeSubmit()) return;

    setIsStarting(true);
    try {
      const created = await startRun(testSet.id, selection);
      setActiveRun({
        runId: created.run_id,
        jobId: created.job_id,
        modelLabel: formatModel(created.provider, created.model),
      });
      void loadRuns();
    } catch (error) {
      if (isNotFound(error)) {
        handleGone();
      } else {
        setStartError(getEvaluationErrorMessage(error));
      }
    } finally {
      if (isMounted.current) setIsStarting(false);
    }
  }

  // --- Anzeige -------------------------------------------------------------
  const backLink = (
    <Link to="/evaluation" className="evaluation-back-link">
      <ArrowLeft size={16} aria-hidden="true" />
      Alle Test-Sets
    </Link>
  );

  if (isLoading) {
    return (
      <div className="page evaluation-page">
        {backLink}
        <div className="archive-loading-state" role="status">
          <div className="archive-loading-spinner" aria-hidden="true"></div>
          <p>Test-Set wird geladen...</p>
        </div>
      </div>
    );
  }

  if (notFound || (!testSet && !loadError)) {
    return (
      <div className="page evaluation-page">
        {backLink}
        <div className="archive-empty-state">
          <p className="archive-empty-state-title">Test-Set nicht gefunden</p>
          <p className="archive-empty-state-description">
            Dieses Test-Set gibt es nicht (mehr) oder es gehört einem anderen Konto.
          </p>
        </div>
      </div>
    );
  }

  if (loadError || !testSet) {
    return (
      <div className="page evaluation-page">
        {backLink}
        <div className="evaluation-load-error">
          <ErrorBanner message={loadError} className="evaluation-banner" />
          <button type="button" className="secondary-button" onClick={() => void loadAll()}>
            Erneut laden
          </button>
        </div>
      </div>
    );
  }

  const confirmProps = (() => {
    if (!pendingConfirm) return null;
    if (pendingConfirm.kind === 'delete-item') {
      return {
        title: 'Frage löschen',
        description:
          `Möchten Sie Frage ${pendingConfirm.item.position} wirklich löschen? ` +
          'Ihre Ergebnisse in früheren Testläufen werden ebenfalls gelöscht.',
        confirmLabel: 'Löschen',
      };
    }
    if (pendingConfirm.kind === 'delete-set') {
      return {
        title: 'Test-Set löschen',
        description:
          `Möchten Sie das Test-Set „${testSet.name}“ wirklich löschen? ` +
          `${formatCount(itemCount, 'Frage', 'Fragen')} und ` +
          `${formatCount(runs.length, 'Testlauf', 'Testläufe')} mit allen Ergebnissen werden ` +
          'ebenfalls gelöscht. Das kann nicht rückgängig gemacht werden.',
        confirmLabel: 'Löschen',
      };
    }
    return {
      title: 'Testlauf abbrechen',
      description:
        'Möchten Sie den Testlauf abbrechen? Bereits beantwortete Fragen bleiben gespeichert, ' +
        'die übrigen werden nicht mehr gestellt.',
      confirmLabel: 'Testlauf abbrechen',
    };
  })();

  return (
    <div className="page evaluation-page">
      {backLink}

      <header className="evaluation-header">
        <div className="evaluation-header-main">
          <h1 className="page-title evaluation-title">{testSet.name}</h1>
          <div className="course-item-meta">
            <span className="archive-topic-meta-badge archive-topic-meta-badge--language">
              {LANGUAGE_LABELS[testSet.language] ?? testSet.language}
            </span>
            <span className="archive-topic-meta-badge archive-topic-meta-badge--count">
              {formatCount(itemCount, 'Frage', 'Fragen')}
            </span>
          </div>
          {testSet.description && (
            <p className="evaluation-description evaluation-description--full">
              {testSet.description}
            </p>
          )}
        </div>
        <div className="course-item-actions evaluation-header-actions">
          <button
            type="button"
            className="course-button"
            disabled={isBusy}
            onClick={() => {
              clearMessages();
              setIsEditingSet(true);
            }}
          >
            Bearbeiten
          </button>
          <button
            type="button"
            className="course-button course-button--danger"
            disabled={isBusy || activeRun !== null}
            title={activeRun ? 'Während eines Testlaufs nicht möglich' : undefined}
            onClick={() => {
              clearMessages();
              setPendingConfirm({ kind: 'delete-set' });
            }}
          >
            Löschen
          </button>
        </div>
      </header>

      {(actionError || successMessage) && (
        <div className="evaluation-messages">
          <ErrorBanner message={actionError} className="evaluation-banner" />
          {successMessage && (
            <div className="success-banner evaluation-banner" role="status">
              <div className="success-banner-content">{successMessage}</div>
            </div>
          )}
        </div>
      )}

      {/* Testlauf starten */}
      <section
        className="evaluation-card evaluation-run-start"
        aria-labelledby="evaluation-run-title"
      >
        <h2 id="evaluation-run-title" className="form-section-title">
          Testlauf
        </h2>

        {activeRun ? (
          <RunProgress
            job={runJob.job}
            modelLabel={activeRun.modelLabel}
            itemCount={itemCount}
            pollError={runJob.pollError}
            cancelError={runJob.cancelError}
            isCancelling={runJob.isCancelling}
            onCancelClick={() => setPendingConfirm({ kind: 'cancel-run' })}
            onRetry={runJob.retry}
          />
        ) : (
          <>
            <p className="form-helper evaluation-run-help">
              Das gewählte Modell beantwortet alle {formatCount(itemCount, 'Frage', 'Fragen')} auf{' '}
              {testSet.language === 'en' ? 'Englisch' : 'Deutsch'}. Jede Antwort wird mit der
              erwarteten Antwort verglichen und bekommt einen Score von 0 bis 1.
            </p>
            <AiModelSelect
              models={generationModels.models}
              modelsLoading={generationModels.modelsLoading}
              modelsError={generationModels.modelsError}
              selectionError={generationModels.selectionError}
              provider={selection.provider}
              model={selection.model}
              disabled={isStarting}
              setProvider={generationModels.setProvider}
              setModel={generationModels.setModel}
              reloadModels={generationModels.reloadModels}
              idPrefix="evaluation-"
            />
            <ErrorBanner message={startError} className="evaluation-banner" />
            <button
              type="button"
              className="primary-button evaluation-start-button"
              disabled={isBusy || itemCount === 0 || generationModels.modelsLoading}
              onClick={() => void handleStartRun()}
            >
              {isStarting ? (
                <span className="form-submit-button__loading">
                  <span className="form-button-spinner" aria-hidden="true" />
                  Wird gestartet…
                </span>
              ) : (
                <>
                  <Play size={18} aria-hidden="true" />
                  Testlauf starten
                </>
              )}
            </button>
            {itemCount === 0 && (
              <p className="form-helper">Fügen Sie zuerst mindestens eine Frage hinzu.</p>
            )}
          </>
        )}

        {runResult && !activeRun && (
          <div
            className={
              (runResult.kind === 'success' ? 'success-banner' : 'error-banner') +
              ' evaluation-banner evaluation-run-result'
            }
            role={runResult.kind === 'success' ? 'status' : 'alert'}
          >
            <div
              className={
                runResult.kind === 'success' ? 'success-banner-content' : 'error-banner-content'
              }
            >
              <span>
                {runResult.text}{' '}
                <Link to={`/evaluation/runs/${runResult.runId}`} className="evaluation-inline-link">
                  Ergebnisse ansehen
                </Link>
              </span>
            </div>
          </div>
        )}
      </section>

      {/* Bisherige Testläufe */}
      <section className="evaluation-section" aria-labelledby="evaluation-runs-title">
        <div className="evaluation-section-header">
          <h2 id="evaluation-runs-title" className="courses-list-title">
            Bisherige Testläufe
            <span className="courses-list-count">{runs.length}</span>
          </h2>
        </div>
        <ErrorBanner message={runsError} className="evaluation-banner" />
        {runs.length === 0 && !runsError ? (
          <div className="archive-empty-state evaluation-empty">
            <div className="archive-empty-state-icon" aria-hidden="true">
              <ListChecks />
            </div>
            <p className="archive-empty-state-title">Noch keine Testläufe</p>
            <p className="archive-empty-state-description">
              Starten Sie oben einen Testlauf. Die Ergebnisse erscheinen dann hier.
            </p>
          </div>
        ) : (
          runs.length > 0 && <RunList runs={runs} />
        )}
      </section>

      {/* Testfragen */}
      <section className="evaluation-section" aria-labelledby="evaluation-items-title">
        <div className="evaluation-section-header">
          <h2 id="evaluation-items-title" className="courses-list-title">
            Testfragen
            <span className="courses-list-count">{itemCount}</span>
          </h2>
          <button
            type="button"
            className="secondary-button evaluation-add-button"
            disabled={isBusy || isFull}
            onClick={() => {
              clearMessages();
              setItemDialog({ mode: 'add' });
            }}
          >
            <Plus size={18} aria-hidden="true" />
            Frage hinzufügen
          </button>
        </div>
        {isFull && (
          <p className="form-helper">
            Ein Test-Set kann höchstens {MAX_ITEMS_PER_TEST_SET} Fragen enthalten.
          </p>
        )}

        {itemCount === 0 ? (
          <div className="archive-empty-state evaluation-empty">
            <p className="archive-empty-state-title">Noch keine Fragen</p>
            <p className="archive-empty-state-description">
              Fügen Sie Fragen mit der erwarteten Antwort hinzu. Danach können Sie einen
              Testlauf starten.
            </p>
          </div>
        ) : (
          <ItemTable
            items={testSet.items}
            actionsDisabled={isBusy}
            onEdit={(item) => {
              clearMessages();
              setItemDialog({ mode: 'edit', item });
            }}
            onDelete={(item) => {
              clearMessages();
              setPendingConfirm({ kind: 'delete-item', item });
            }}
          />
        )}
      </section>

      <ItemFormModal
        isOpen={itemDialog !== null}
        initial={itemDialog?.mode === 'edit' ? itemDialog.item : null}
        position={itemDialog?.mode === 'edit' ? itemDialog.item.position : undefined}
        onSubmit={handleItemSubmit}
        onClose={() => setItemDialog(null)}
      />

      <TestSetFormModal
        isOpen={isEditingSet}
        initial={{
          name: testSet.name,
          language: testSet.language,
          description: testSet.description,
        }}
        onSubmit={handleSetSubmit}
        onClose={() => setIsEditingSet(false)}
      />

      <ConfirmDialog
        isOpen={confirmProps !== null}
        title={confirmProps?.title ?? ''}
        description={confirmProps?.description ?? ''}
        confirmLabel={confirmProps?.confirmLabel ?? ''}
        cancelLabel={pendingConfirm?.kind === 'cancel-run' ? 'Weiterlaufen lassen' : 'Abbrechen'}
        isLoading={isConfirming}
        onConfirm={() => void handleConfirm()}
        onCancel={() => {
          if (!isConfirming) setPendingConfirm(null);
        }}
      />
    </div>
  );
};
