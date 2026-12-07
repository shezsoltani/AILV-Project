// src/pages/evaluation/EvaluationPage.tsx
// Evaluierung (SCRUM-20): Übersicht der eigenen Test-Sets. Anlegen, aus JSON-Datei importieren,
// umbenennen und löschen. Fragen und Testläufe liegen auf der Detailseite eines Test-Sets.

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { FileJson, ClipboardList } from 'lucide-react';
import { ConfirmDialog, ErrorBanner } from '../../components/shared';
import { TestSetFormModal } from '../../components/evaluation';
import {
  createTestSet,
  deleteTestSet,
  importTestSet,
  listTestSets,
  updateTestSet,
} from '../../services/evaluationApi';
import { getEvaluationErrorMessage } from '../../error-handling/errorMappers';
import type {
  EvaluationTestSet,
  EvaluationTestSetInput,
  TestSetLanguage,
} from '../../types/evaluation';
import { formatDateToGerman } from '../../utils/dateUtils';
import { formatCount } from '../../utils/evaluationFormat';
import {
  IMPORT_FILE_MAX_BYTES,
  ImportFileError,
  LANGUAGE_LABELS,
  TEST_SET_NAME_MAX_LENGTH,
  isTestSetLanguage,
  parseImportFile,
  validateTestSetName,
} from '../../validators/evaluationValidator';

const SUCCESS_MESSAGE_TIME_MS = 5000;

const IMPORT_EXAMPLE = `{
  "name": "Grundlagen Datenbanken",
  "language": "de",
  "description": "optional",
  "items": [
    {
      "question": "Was ist ein Primärschlüssel?",
      "expected_answer": "Ein Attribut, das jede Zeile eindeutig identifiziert.",
      "context": "optional"
    }
  ]
}`;

// Text für die Weiterleitung nach Anlegen oder Import (wird auf der Detailseite angezeigt).
export interface EvaluationLocationState {
  successMessage?: string;
}

function buildDeleteDescription(testSet: EvaluationTestSet): string {
  const items =
    testSet.item_count === 0
      ? 'Es enthält keine Fragen.'
      : `Seine ${formatCount(testSet.item_count, 'Frage', 'Fragen')} werden ebenfalls gelöscht.`;
  return (
    `Möchten Sie das Test-Set „${testSet.name}“ wirklich löschen? ${items} ` +
    'Auch alle Testläufe dieses Test-Sets und ihre Ergebnisse werden gelöscht. ' +
    'Das kann nicht rückgängig gemacht werden.'
  );
}

async function readFileText(file: File): Promise<string> {
  if (typeof file.text === 'function') return await file.text();
  return await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ''));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(file);
  });
}

export const EvaluationPage: React.FC = () => {
  const navigate = useNavigate();

  const [testSets, setTestSets] = useState<EvaluationTestSet[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [newName, setNewName] = useState('');
  const [newLanguage, setNewLanguage] = useState<TestSetLanguage>('de');
  const [createError, setCreateError] = useState<string | null>(null);
  const [isCreating, setIsCreating] = useState(false);

  const [importError, setImportError] = useState<string | null>(null);
  const [isImporting, setIsImporting] = useState(false);

  const [editTarget, setEditTarget] = useState<EvaluationTestSet | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<EvaluationTestSet | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const [actionError, setActionError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const nameInputRef = useRef<HTMLInputElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const isMounted = useRef(true);

  useEffect(() => {
    isMounted.current = true;
    return () => {
      isMounted.current = false;
    };
  }, []);

  const reload = useCallback(async () => {
    setIsLoading(true);
    setLoadError(null);
    try {
      const loaded = await listTestSets();
      if (isMounted.current) setTestSets(loaded);
    } catch (error) {
      if (isMounted.current) setLoadError(getEvaluationErrorMessage(error));
    } finally {
      if (isMounted.current) setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  useEffect(() => {
    if (!successMessage) return;
    const timer = window.setTimeout(() => setSuccessMessage(null), SUCCESS_MESSAGE_TIME_MS);
    return () => window.clearTimeout(timer);
  }, [successMessage]);

  const isBusy = isCreating || isImporting || isDeleting;

  function clearMessages() {
    setActionError(null);
    setSuccessMessage(null);
  }

  async function handleCreate(event: React.FormEvent) {
    event.preventDefault();
    if (isBusy) return;

    const validationError = validateTestSetName(newName);
    if (validationError) {
      setCreateError(validationError);
      nameInputRef.current?.focus();
      return;
    }

    setIsCreating(true);
    setCreateError(null);
    clearMessages();
    try {
      const created = await createTestSet({ name: newName.trim(), language: newLanguage });
      const state: EvaluationLocationState = {
        successMessage: `„${created.name}“ wurde angelegt. Fügen Sie jetzt Testfragen hinzu.`,
      };
      navigate(`/evaluation/test-sets/${created.id}`, { state });
    } catch (error) {
      if (isMounted.current) {
        setCreateError(getEvaluationErrorMessage(error));
        setIsCreating(false);
      }
    }
  }

  async function handleImportFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    // Gleiche Datei soll erneut gewählt werden können (z. B. nach dem Korrigieren).
    event.target.value = '';
    if (!file || isBusy) return;

    setImportError(null);
    clearMessages();

    if (file.size > IMPORT_FILE_MAX_BYTES) {
      setImportError('Die Datei ist zu groß (höchstens 2 MB).');
      return;
    }

    setIsImporting(true);
    try {
      const data = parseImportFile(await readFileText(file));
      const created = await importTestSet(data);
      const state: EvaluationLocationState = {
        successMessage:
          `„${created.name}“ wurde mit ` +
          `${formatCount(created.items.length, 'Frage', 'Fragen')} importiert.`,
      };
      navigate(`/evaluation/test-sets/${created.id}`, { state });
    } catch (error) {
      if (!isMounted.current) return;
      setImportError(
        error instanceof ImportFileError
          ? `„${file.name}“: ${error.message}`
          : `„${file.name}“ konnte nicht importiert werden. ${getEvaluationErrorMessage(error)}`
      );
      setIsImporting(false);
    }
  }

  async function handleEditSubmit(input: EvaluationTestSetInput): Promise<string | null> {
    if (!editTarget) return null;
    const target = editTarget;
    try {
      const updated = await updateTestSet(target.id, input);
      setTestSets((previous) =>
        previous.map((entry) =>
          entry.id === target.id ? { ...entry, ...updated, item_count: updated.items.length } : entry
        )
      );
      setEditTarget(null);
      setSuccessMessage(`Änderungen an „${updated.name}“ wurden gespeichert.`);
      return null;
    } catch (error) {
      return getEvaluationErrorMessage(error);
    }
  }

  async function handleDeleteConfirm() {
    if (!deleteTarget || isDeleting) return;
    const target = deleteTarget;
    setIsDeleting(true);
    try {
      const response = await deleteTestSet(target.id);
      setTestSets((previous) => previous.filter((entry) => entry.id !== target.id));
      const runs =
        response.removed_runs > 0
          ? ` und ${formatCount(response.removed_runs, 'Testlauf', 'Testläufen')}`
          : '';
      setSuccessMessage(
        `„${target.name}“ wurde mit ${formatCount(response.removed_items, 'Frage', 'Fragen')}` +
          `${runs} gelöscht.`
      );
    } catch (error) {
      setActionError(`„${target.name}“ konnte nicht gelöscht werden. ${getEvaluationErrorMessage(error)}`);
      void reload();
    } finally {
      setIsDeleting(false);
      setDeleteTarget(null);
    }
  }

  const showContent = !isLoading && !loadError;

  return (
    <div className="page evaluation-page">
      <h1 className="page-title">Evaluierung</h1>
      <p className="page-description">
        Prüfen Sie, wie gut ein KI-Modell Fragen beantwortet. Ein Test-Set enthält Fragen mit der
        erwarteten Antwort. Bei einem Testlauf beantwortet das Modell alle Fragen und jede Antwort
        bekommt einen Übereinstimmungs-Score.
      </p>

      {isLoading && (
        <div className="archive-loading-state" role="status">
          <div className="archive-loading-spinner" aria-hidden="true"></div>
          <p>Test-Sets werden geladen...</p>
        </div>
      )}

      {!isLoading && loadError && (
        <div className="evaluation-load-error">
          <ErrorBanner message={loadError} className="evaluation-banner" />
          <button type="button" className="secondary-button" onClick={() => void reload()}>
            Erneut laden
          </button>
        </div>
      )}

      {showContent && (
        <>
          <div className="evaluation-create-grid">
            <section className="evaluation-card" aria-labelledby="evaluation-create-title">
              <h2 id="evaluation-create-title" className="form-section-title">
                Neues Test-Set anlegen
              </h2>
              <form className="evaluation-create-form" onSubmit={handleCreate} noValidate>
                <div className="evaluation-create-name">
                  <label className="form-label" htmlFor="evaluation-new-name">
                    Name
                  </label>
                  <input
                    id="evaluation-new-name"
                    ref={nameInputRef}
                    type="text"
                    className={'form-input' + (createError ? ' form-input--error' : '')}
                    placeholder="z. B. Grundlagen Datenbanken"
                    value={newName}
                    maxLength={TEST_SET_NAME_MAX_LENGTH}
                    autoComplete="off"
                    readOnly={isCreating}
                    aria-invalid={createError ? true : undefined}
                    aria-describedby={createError ? 'evaluation-new-name-error' : undefined}
                    onChange={(event) => {
                      setNewName(event.target.value);
                      if (createError) setCreateError(null);
                    }}
                  />
                </div>
                <div className="evaluation-create-language">
                  <label className="form-label" htmlFor="evaluation-new-language">
                    Sprache
                  </label>
                  <select
                    id="evaluation-new-language"
                    className="form-input"
                    value={newLanguage}
                    disabled={isCreating}
                    onChange={(event) => {
                      if (isTestSetLanguage(event.target.value)) setNewLanguage(event.target.value);
                    }}
                  >
                    <option value="de">{LANGUAGE_LABELS.de}</option>
                    <option value="en">{LANGUAGE_LABELS.en}</option>
                  </select>
                </div>
                <button
                  type="submit"
                  className="primary-button evaluation-create-button"
                  disabled={isBusy}
                >
                  {isCreating ? 'Wird angelegt…' : 'Anlegen'}
                </button>
              </form>
              {createError && (
                <p id="evaluation-new-name-error" className="form-error-message" role="alert">
                  {createError}
                </p>
              )}
            </section>

            <section className="evaluation-card" aria-labelledby="evaluation-import-title">
              <h2 id="evaluation-import-title" className="form-section-title">
                Aus Datei importieren
              </h2>
              <p className="form-helper evaluation-import-help">
                JSON-Datei mit Name, Sprache und bis zu 100 Fragen.
              </p>
              <input
                ref={fileInputRef}
                id="evaluation-import-file"
                type="file"
                accept=".json,application/json"
                className="sr-only"
                aria-label="JSON-Datei für den Import auswählen"
                disabled={isBusy}
                onChange={(event) => void handleImportFile(event)}
              />
              <button
                type="button"
                className="secondary-button evaluation-import-button"
                disabled={isBusy}
                onClick={() => fileInputRef.current?.click()}
              >
                <FileJson size={18} aria-hidden="true" />
                {isImporting ? 'Wird importiert…' : 'JSON-Datei auswählen'}
              </button>
              {importError && (
                <p className="form-error-message evaluation-import-error" role="alert">
                  {importError}
                </p>
              )}
              <details className="evaluation-format-help">
                <summary>Welches Format braucht die Datei?</summary>
                <pre className="evaluation-code">{IMPORT_EXAMPLE}</pre>
                <p className="form-helper">
                  „language“ ist „de“ oder „en“. „description“ und „context“ sind optional, der
                  Kontext darf höchstens 5.000 Zeichen lang sein.
                </p>
              </details>
            </section>
          </div>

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

          {testSets.length === 0 ? (
            <div className="archive-empty-state">
              <div className="archive-empty-state-icon" aria-hidden="true">
                <ClipboardList />
              </div>
              <p className="archive-empty-state-title">Noch keine Test-Sets</p>
              <p className="archive-empty-state-description">
                Legen Sie oben ein Test-Set an oder importieren Sie eine JSON-Datei. Danach können
                Sie Fragen hinzufügen und einen Testlauf starten.
              </p>
            </div>
          ) : (
            <section className="courses-list-section" aria-labelledby="evaluation-list-title">
              <h2 id="evaluation-list-title" className="courses-list-title">
                Ihre Test-Sets
                <span className="courses-list-count">{testSets.length}</span>
              </h2>
              <ul className="courses-list">
                {testSets.map((testSet) => (
                  <li key={testSet.id} className="course-item">
                    <div className="course-item-main">
                      <h3 className="course-item-name">
                        <Link
                          to={`/evaluation/test-sets/${testSet.id}`}
                          className="course-item-link"
                        >
                          {testSet.name}
                        </Link>
                      </h3>
                      {testSet.description && (
                        <p className="evaluation-description">{testSet.description}</p>
                      )}
                      <div className="course-item-meta">
                        <span className="archive-topic-meta-badge archive-topic-meta-badge--language">
                          {LANGUAGE_LABELS[testSet.language] ?? testSet.language}
                        </span>
                        <span className="archive-topic-meta-badge archive-topic-meta-badge--count">
                          {formatCount(testSet.item_count, 'Frage', 'Fragen')}
                        </span>
                        <span className="course-item-date">
                          Angelegt: {formatDateToGerman(testSet.created_at)}
                        </span>
                      </div>
                    </div>
                    <div className="course-item-actions">
                      <button
                        type="button"
                        className="course-button"
                        aria-label={`Test-Set ${testSet.name} bearbeiten`}
                        disabled={isBusy}
                        onClick={() => {
                          clearMessages();
                          setEditTarget(testSet);
                        }}
                      >
                        Bearbeiten
                      </button>
                      <button
                        type="button"
                        className="course-button course-button--danger"
                        aria-label={`Test-Set ${testSet.name} löschen`}
                        disabled={isBusy}
                        onClick={() => {
                          clearMessages();
                          setDeleteTarget(testSet);
                        }}
                      >
                        Löschen
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}

      <TestSetFormModal
        isOpen={editTarget !== null}
        initial={{
          name: editTarget?.name ?? '',
          language: editTarget?.language ?? 'de',
          description: editTarget?.description ?? null,
        }}
        onSubmit={handleEditSubmit}
        onClose={() => setEditTarget(null)}
      />

      <ConfirmDialog
        isOpen={deleteTarget !== null}
        title="Test-Set löschen"
        description={deleteTarget ? buildDeleteDescription(deleteTarget) : ''}
        confirmLabel="Löschen"
        isLoading={isDeleting}
        onConfirm={() => void handleDeleteConfirm()}
        onCancel={() => {
          if (!isDeleting) setDeleteTarget(null);
        }}
      />
    </div>
  );
};
