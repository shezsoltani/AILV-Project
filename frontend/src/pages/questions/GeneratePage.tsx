import React, { useCallback, useEffect, useState } from 'react';
import { GenerateForm, QuestionSelectionBar, QuestionsList, QuestionsStats } from '../../components/generate';
import { ConfirmDialog, ErrorBanner, Modal, GenerationSkeleton, PromptEditorModal, ExportDropdownButton } from '../../components/shared';
import { useQuestionWorkflow } from '../../hooks/questions/useQuestionWorkflow';
import { useGenerateForm } from '../../hooks/questions/useGenerateForm';
import { useQuestionSelection } from '../../hooks/questions/useQuestionSelection';
import { useJobContext } from '../../context/JobContext';
import { getJobPart } from '../../utils/jobProgress';
import { getPromptPreview, toQuestionsPromptPreviewRequest } from '../../services/promptsApi';
import { getUserFriendlyMessage } from '../../error-handling/errorMappers';
import type { RenderedPrompt } from '../../types/prompts';

export const GeneratePage: React.FC = () => {
  const {
    questions,
    originalQuestions,
    jobId,
    jobStatus,
    jobProgress,
    jobStageLabel,
    errorMessage,
    successMessage,
    isLoading,
    handleFormSubmit,
    dismissResults,
    handleQuestionChange,
    handleDeleteQuestions,
    handleFinalizeQuestions,
    cancelGeneration,
  } = useQuestionWorkflow();

  const [customPrompts, setCustomPrompts] = useState<Record<string, string> | undefined>(
    undefined
  );

  const generateForm = useGenerateForm({
    onSubmit: (values) => {
      handleFormSubmit({
        ...values,
        ...(customPrompts ? { customPrompts } : {}),
      });
    },
    isLoading,
  });

  const { activeJob } = useJobContext();

  // Öffnet sich erst, wenn etwas läuft oder fertig ist, nicht für einen alten Fehler.
  const [isModalHidden, setIsModalHidden] = useState(true);
  const [promptModalOpen, setPromptModalOpen] = useState(false);
  const [previewPrompts, setPreviewPrompts] = useState<RenderedPrompt[] | null>(null);
  const [promptPreviewLoading, setPromptPreviewLoading] = useState(false);
  const [promptPreviewError, setPromptPreviewError] = useState<string | null>(null);

  const { selectedIds, toggleQuestion, toggleAll } = useQuestionSelection(questions);
  const [idsToDelete, setIdsToDelete] = useState<string[]>([]);
  const deleteSingle = useCallback((questionId: string) => setIdsToDelete([questionId]), []);

  const hasQuestions = questions.length > 0;
  const hasUnsavedChanges = questions !== originalQuestions;
  const isGenerating = jobStatus === 'pending' || jobStatus === 'running';
  const isTopicEmpty = !generateForm.formValues.topic.trim();

  const typesKey = JSON.stringify(generateForm.formValues.types);
  const difficultyKey = JSON.stringify(generateForm.formValues.difficultyDistribution);

  // Custom Prompts verwerfen wenn sich Formularwerte ändern (sonst fest eingebackene count/topic).
  useEffect(
    function clearCustomPromptsOnFormChange() {
      setCustomPrompts(undefined);
      setPreviewPrompts(null);
    },
    [
      generateForm.formValues.count,
      generateForm.formValues.topic,
      generateForm.formValues.language,
      typesKey,
      difficultyKey,
    ]
  );

  useEffect(
    function reopenModalWhenQuestionsArrive() {
      if (hasQuestions || isGenerating) {
        setIsModalHidden(false);
      }
    },
    [hasQuestions, isGenerating]
  );

  useEffect(function listenForOpenModalEvent() {
    function handleOpenModal(): void {
      setIsModalHidden(false);
    }

    window.addEventListener('open-active-job-modal', handleOpenModal);
    return function cleanupOpenModalEvent() {
      window.removeEventListener('open-active-job-modal', handleOpenModal);
    };
  }, []);

  // Modal kann geschlossen werden, während der Job im Hintergrund weiterläuft.
  const isModalOpen =
    (jobId !== null || hasQuestions) &&
    !isModalHidden;

  // Zeigt Skeleton nur, solange der Job wirklich laeuft und noch keine Fragen da sind.
  const showSkeleton = Boolean(jobId) && isGenerating && !hasQuestions;

  function handleModalClose(): void {
    setIsModalHidden(true);
    if (jobStatus === 'failed') {
      dismissResults();
    }
  }

  function confirmDeleteQuestions(): void {
    handleDeleteQuestions(idsToDelete);
    setIdsToDelete([]);
  }

  function handlePromptModalClose(): void {
    setPromptModalOpen(false);
  }

  function handlePromptSave(editedPrompts: Record<string, string>): void {
    setCustomPrompts(editedPrompts);
  }

  async function handleViewPrompts(): Promise<void> {
    setPromptPreviewLoading(true);
    setPromptPreviewError(null);

    try {
      const response = await getPromptPreview(
        toQuestionsPromptPreviewRequest(generateForm.formValues)
      );
      setPreviewPrompts(response.prompts);
      setPromptModalOpen(true);
    } catch (error) {
      console.error('Fehler beim Laden der Prompt-Vorschau:', error);
      setPromptPreviewError(getUserFriendlyMessage(error));
    } finally {
      setPromptPreviewLoading(false);
    }
  }

  return (
    <div className="page">
      <h1 className="page-title">Fragen generieren</h1>
      <p className="page-description">
        Die KI erstellt einen Entwurf. Sie prüfen und bearbeiten ihn, bevor Sie ihn speichern.
      </p>

      <div className="page-form">
        <GenerateForm
          form={generateForm}
          submitError={!isModalOpen ? errorMessage : null}
          secondaryAction={
            <button
              type="button"
              className="secondary-button"
              onClick={handleViewPrompts}
              disabled={isTopicEmpty || promptPreviewLoading}
              aria-busy={promptPreviewLoading}
            >
              {promptPreviewLoading ? (
                <span className="form-submit-button__loading">
                  <span className="form-button-spinner" aria-hidden="true" />
                  Prompts werden geladen …
                </span>
              ) : (
                'Prompts ansehen'
              )}
            </button>
          }
        />

        <ErrorBanner message={promptPreviewError} />
      </div>

      {previewPrompts !== null && (
        <PromptEditorModal
          prompts={previewPrompts}
          isOpen={promptModalOpen}
          onClose={handlePromptModalClose}
          onSave={handlePromptSave}
        />
      )}

      <Modal isOpen={isModalOpen} title="Generierte Fragen" onClose={handleModalClose} variant="result">
        {showSkeleton ? (
          <>
            <GenerationSkeleton
              count={3}
              message={activeJob?.stageLabel ?? 'Generierung läuft …'}
              progress={jobProgress ?? undefined}
              stageLabel={jobStageLabel}
              part={activeJob && !activeJob.batchRetrying ? getJobPart(activeJob) : null}
            />
            <div className="questions-modal-actions">
              <button
                type="button"
                className="secondary-button"
                onClick={cancelGeneration}
              >
                Generierung abbrechen
              </button>
            </div>
          </>
        ) : (
          <>
            <ErrorBanner message={errorMessage} />

            <QuestionsStats questions={questions} />

            {hasQuestions && (
              <QuestionSelectionBar
                selectedCount={selectedIds.length}
                totalCount={questions.length}
                onToggleAll={toggleAll}
                onDelete={() => setIdsToDelete(selectedIds)}
                isDisabled={isLoading || Boolean(successMessage)}
              />
            )}

            <QuestionsList
              questions={questions}
              onQuestionChange={handleQuestionChange}
              onDeleteQuestion={isLoading || successMessage ? undefined : deleteSingle}
              selectedIds={selectedIds}
              onToggleQuestion={toggleQuestion}
            />

            <div className="questions-modal-actions">
              {successMessage && (
                <div
                  className="success-banner success-banner--modal"
                  role="alert"
                >
                  <strong>Erfolg:</strong> {successMessage}
                </div>
              )}
              <button
                type="button"
                className="secondary-button questions-modal-actions-start"
                onClick={handleModalClose}
                disabled={isLoading}
              >
                Schließen
              </button>
              {hasQuestions && jobId !== null && (
                <ExportDropdownButton
                  jobId={jobId}
                  disabled={isLoading}
                  editedQuestions={hasUnsavedChanges ? questions : undefined}
                />
              )}
              {hasQuestions && (
                <button
                  type="button"
                  className="primary-button"
                  onClick={handleFinalizeQuestions}
                  disabled={isLoading || Boolean(successMessage)}
                >
                  {isLoading ? 'Wird gespeichert...' : 'Fragen speichern'}
                </button>
              )}
            </div>
          </>
        )}
      </Modal>
      <ConfirmDialog
        isOpen={idsToDelete.length > 0}
        title={idsToDelete.length === 1 ? 'Frage löschen' : 'Fragen löschen'}
        description={
          idsToDelete.length === questions.length
            ? 'Damit bleibt keine Frage übrig. Das ganze Ergebnis wird verworfen.'
            : `${idsToDelete.length === 1 ? 'Diese Frage wird' : `${idsToDelete.length} Fragen werden`} entfernt und nicht mitgespeichert.`
        }
        confirmLabel="Löschen"
        onConfirm={confirmDeleteQuestions}
        onCancel={() => setIdsToDelete([])}
      />
    </div>
  );
};
