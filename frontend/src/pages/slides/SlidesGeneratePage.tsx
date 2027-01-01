// src/pages/SlidesGeneratePage.tsx
// Seite für die Folien-Generierung. Formular bleibt sichtbar, Vorschau öffnet sich im Modal.

import React, { useCallback, useEffect, useState } from 'react';
import { SlidesGenerateForm, SlidesPreview, SlidesSaveDialog } from '../../components/slides';
import { ErrorBanner, Modal, GenerationSkeleton, PromptEditorModal, SlidesExportDropdownButton } from '../../components/shared';
import { useSlidesGenerateForm } from '../../hooks/slides/useSlidesGenerateForm';
import { useJobContext } from '../../context/JobContext';
import { getJobPart } from '../../utils/jobProgress';
import { getPromptPreview, toSlidesPromptPreviewRequest } from '../../services/promptsApi';
import { getUserFriendlyMessage } from '../../error-handling/errorMappers';
import type { SlideDraft, SlidesGenerateResponse } from '../../types/slides';
import type { RenderedPrompt } from '../../types/prompts';

export const SlidesGeneratePage: React.FC = () => {
  const [generationResponse, setGenerationResponse] = useState<SlidesGenerateResponse | null>(null);
  const [isSaveDialogOpen, setIsSaveDialogOpen] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false);

  // Muss stabil bleiben: Der Formular-Hook ruft den Callback bei jeder neuen Referenz erneut auf
  // und würde damit Bearbeitungen überschreiben.
  const handleGenerationSuccess = useCallback((response: SlidesGenerateResponse): void => {
    setGenerationResponse(response);
    setIsEditing(false);
    setHasUnsavedChanges(false);
  }, []);

  const [customPrompts, setCustomPrompts] = useState<Record<string, string> | undefined>(
    undefined
  );

  const form = useSlidesGenerateForm({
    onSuccess: handleGenerationSuccess,
    onGenerateStart: () => {
      setGenerationResponse(null);
      setIsEditing(false);
    },
    customPrompts,
  });
  const { activeJob } = useJobContext();
  // Öffnet sich erst, wenn etwas läuft oder fertig ist, nicht für einen alten Fehler.
  const [isModalHidden, setIsModalHidden] = useState(true);
  const [promptModalOpen, setPromptModalOpen] = useState(false);
  const [previewPrompts, setPreviewPrompts] = useState<RenderedPrompt[] | null>(null);
  const [promptPreviewLoading, setPromptPreviewLoading] = useState(false);
  const [promptPreviewError, setPromptPreviewError] = useState<string | null>(null);

  const isGenerating = form.jobStatus === 'pending' || form.jobStatus === 'running';
  const isTopicEmpty = !form.formValues.topic.trim();

  // Custom Prompts verwerfen wenn sich Formularwerte ändern (sonst fest eingebackene slide_count/topic).
  useEffect(
    function clearCustomPromptsOnFormChange() {
      setCustomPrompts(undefined);
      setPreviewPrompts(null);
    },
    [
      form.formValues.slideCount,
      form.formValues.topic,
      form.formValues.language,
      form.formValues.contentMode,
    ]
  );

  useEffect(
    function reopenPreviewForJobOrResult() {
      if (generationResponse || isGenerating) {
        setIsModalHidden(false);
      }
    },
    [generationResponse, isGenerating]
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

  function handlePreviewClose(): void {
    setIsModalHidden(true);
    if (form.jobStatus === 'failed') {
      form.clearJobId();
    }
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
        toSlidesPromptPreviewRequest(form.formValues)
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

  const isPreviewOpen =
    (form.jobId !== null || generationResponse !== null) &&
    !isModalHidden;
  const showSkeleton =
    form.jobId !== null && !generationResponse && form.jobStatus !== 'failed';

  function handleSlideChange(index: number, updatedSlide: SlideDraft): void {
    if (!generationResponse) return;
    const newSlides = [...generationResponse.slides];
    newSlides[index] = updatedSlide;
    setGenerationResponse({ ...generationResponse, slides: newSlides });
    setHasUnsavedChanges(true);
  }

  async function handleSave(name: string, courseIds: string[]): Promise<void> {
    if (!generationResponse) return;
    await form.saveSlides(generationResponse, name, courseIds);
    setIsEditing(false);
    setHasUnsavedChanges(false);
    setIsSaveDialogOpen(false);
  }

  const exportId = form.savedDeckId ?? form.jobId;

  return (
    <div className="page">
      <h1 className="page-title">Folien generieren</h1>
      <p className="page-description">
        Die KI erstellt einen Entwurf. Sie prüfen und bearbeiten ihn, bevor Sie ihn speichern.
      </p>

      <div className="page-form">
        <SlidesGenerateForm
          form={form}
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

      {/* Vorschau-Modal – erscheint nach erfolgreicher Generierung oder währenddessen */}
      <Modal
        isOpen={isPreviewOpen}
        title="Generierte Folien"
        onClose={handlePreviewClose}
        size="large"
        variant="result"
        labelledById="slides-preview-title"
      >
        {showSkeleton ? (
          <>
            <GenerationSkeleton
              count={1}
              message={activeJob?.stageLabel ?? 'Generierung läuft …'}
              progress={form.jobProgress ?? undefined}
              stageLabel={form.jobStageLabel}
              part={activeJob && !activeJob.batchRetrying ? getJobPart(activeJob) : null}
            />
            {isGenerating && (
              <div className="questions-modal-actions">
                <button
                  type="button"
                  className="secondary-button"
                  onClick={async () => {
                    await form.cancelGeneration();
                    setGenerationResponse(null);
                    setIsModalHidden(false);
                  }}
                >
                  Generierung abbrechen
                </button>
              </div>
            )}
          </>
        ) : form.jobStatus === 'failed' && !generationResponse ? (
          <ErrorBanner message={form.submitError} />
        ) : generationResponse ? (
          <>
            <SlidesPreview
              slides={generationResponse.slides}
              deckTitle={form.formValues.topic}
              isEditing={isEditing}
              onSlideChange={handleSlideChange}
            />

            <ErrorBanner message={form.submitError} />

            <div className="questions-modal-actions">
              {hasUnsavedChanges && (
                <p className="form-helper">Bitte speichern Sie die Änderungen vor dem Export.</p>
              )}
              {form.savedDeckId && (
                <div className="success-banner" role="alert">
                  <strong>Gespeichert:</strong> Sie finden die Folien jetzt im Folien-Archiv.
                </div>
              )}
              <button
                type="button"
                className="secondary-button questions-modal-actions-start"
                onClick={form.regenerate}
                disabled={form.isSubmitting}
                aria-busy={form.isSubmitting}
              >
                {form.isSubmitting ? (
                  <span className="form-submit-button__loading">
                    <span className="form-button-spinner" aria-hidden="true" />
                    Neu generieren …
                  </span>
                ) : (
                  'Neu generieren'
                )}
              </button>
              {!form.savedDeckId && (
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => setIsEditing(!isEditing)}
                  disabled={form.isSubmitting}
                >
                  {isEditing ? 'Bearbeitungsmodus beenden' : 'Folien bearbeiten'}
                </button>
              )}
              {exportId !== null && (
                <SlidesExportDropdownButton
                  jobId={exportId}
                  mode={form.savedDeckId ? 'archive' : 'job'}
                  disabled={form.isSubmitting || hasUnsavedChanges}
                />
              )}
              {!form.savedDeckId && (
                <button
                  type="button"
                  className="primary-button"
                  onClick={() => setIsSaveDialogOpen(true)}
                  disabled={form.isSubmitting}
                >
                  Speichern
                </button>
              )}
            </div>
          </>
        ) : null}
      </Modal>

      {/* Speichern-Dialog – wird aus dem Vorschau-Modal heraus geöffnet */}
      <SlidesSaveDialog
        isOpen={isSaveDialogOpen}
        onClose={() => setIsSaveDialogOpen(false)}
        onSave={handleSave}
        // Nach einem Neuladen ist das Formular leer, das Ergebnis aber noch da.
        defaultTopic={form.formValues.topic || generationResponse?.slides[0]?.title || ''}
        defaultCourseIds={form.courseIds}
        isSaving={form.isSaving}
      />
    </div>
  );
};
