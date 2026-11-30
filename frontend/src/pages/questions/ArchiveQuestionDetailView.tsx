// src/pages/archive/ArchiveQuestionDetailView.tsx
// Detail-Ansicht eines archivierten Themas: Liste der Fragen mit Edit-/Save-/Delete-Aktionen.

import React from 'react';
import { QuestionsList } from '../../components/generate';
import { ErrorBanner, ExportDropdownButton } from '../../components/shared';
import type { GeneratedQuestion, QuestionDifficulty } from '../../types/generatedQuestion';
import type { QuestionType } from '../../types/generate';
import type { Course } from '../../types/courses';
import { useEffect, useMemo, useRef, useState } from 'react';
import { ApiError } from '../../error-handling/AppErrors';
import { ClipboardList } from 'lucide-react';
import {
  DraftPreview,
  ExtendCollectionDialog,
  QuestionFilterBar,
  filterQuestionsByTypeAndDifficulty,
} from '../../components/archive';
import { useJobContext } from '../../context/JobContext';
import { useCollectionExtension } from '../../hooks/questions/useCollectionExtension';

interface ArchiveQuestionDetailViewProps {
  selectedRequestId: string;
  selectedTopic: string | null;
  archivedQuestions: GeneratedQuestion[];
  isLoadingQuestions: boolean;
  questionsError: string | null;
  saveError: string | null;
  deleteError: string | null;
  assignmentNotice?: string | null;
  courses: Course[];
  onSaveQuestionCourses: (questionId: string, courseIds: string[]) => Promise<void>;
  saveSuccess: boolean;
  isEditMode: boolean;
  editableQuestions: GeneratedQuestion[];
  isSaving: boolean;
  isDeleting: boolean;
  onBackToList: () => void;
  onStartEdit: () => void;
  onArchivedQuestionChange: (q: GeneratedQuestion) => void;
  onCancelEdit: () => void;
  onSaveArchivedQuestions: () => void | Promise<void>;
  onReloadCollection?: () => void | Promise<void>;
  onRequestDelete: (requestId: string) => void;
  activeFilterName?: string | null;
}

interface QuestionCourseAssignmentProps {
  question: GeneratedQuestion;
  courses?: Course[];
  onSave?: (questionId: string, courseIds: string[]) => Promise<void>;
}

const QuestionCourseAssignment: React.FC<QuestionCourseAssignmentProps> = ({ question, courses = [], onSave }) => {
  const [isEditing, setIsEditing] = useState(false);
  const [draftIds, setDraftIds] = useState<string[]>(question.course_ids ?? []);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  React.useEffect(() => {
    if (!isEditing) setDraftIds(question.course_ids ?? []);
  }, [question.course_ids, isEditing]);

  const assignedIds = question.course_ids ?? [];
  const assignedNames = assignedIds.map((id) => courses.find((course) => course.id === id)?.name ?? 'Unbekannte LV');

  const toggleCourse = (courseId: string) => {
    setDraftIds((current) => current.includes(courseId)
        ? current.filter((id) => id !== courseId)
        : [...current, courseId]);
  };

  const save = async () => {
    setIsSaving(true);
    setError(null);
    try {
      await onSave?.(question.id, draftIds);
      setIsEditing(false);
    } catch (saveError) {
      const message = saveError instanceof Error ? saveError.message : 'Die LV-Zuordnung konnte nicht gespeichert werden.';
      setError((saveError instanceof ApiError && saveError.statusCode === 404) || message.toLowerCase().includes('course not found') || message.includes('404')
          ? 'Eine ausgewählte LV wurde gelöscht oder gehört nicht zu Ihrem Konto. Die bisherige Zuordnung bleibt erhalten.'
          : `Die LV-Zuordnung konnte nicht gespeichert werden: ${message}`);
    } finally {
      setIsSaving(false);
    }
  };

  return (
      <section
          className={`archive-question-courses${isEditing ? ' archive-question-courses--editing' : ''}`}
          aria-label={`LV-Zuordnung für Frage ${question.id}`}
      >
        <div className="archive-question-courses-current">
          <strong>Zugeordnet:</strong>{' '}
          {assignedIds.length > 0
              ? assignedNames.map((name, index) => (
                  <span key={`${assignedIds[index]}-${index}`} className="archive-course-chip">{name}</span>
              ))
              : <span className="archive-course-chip archive-course-chip--general">Allgemein</span>}
        </div>
        {!isEditing ? (
            <button type="button" className="secondary-button archive-question-courses-edit" onClick={() => { setDraftIds(question.course_ids ?? []); setError(null); setIsEditing(true); }}>
              LV-Zuordnung ändern
            </button>
        ) : (
            <div className="archive-question-courses-editor">
              <fieldset disabled={isSaving}>
                <legend>Lehrveranstaltungen auswählen</legend>
                {courses.length === 0 ? <p>Keine eigenen LVs vorhanden.</p> : courses.map((course) => (
                    <label key={course.id} className="archive-course-option">
                      <input type="checkbox" checked={draftIds.includes(course.id)} onChange={() => toggleCourse(course.id)} />
                      {course.name}
                    </label>
                ))}
              </fieldset>
              <p className="archive-question-courses-hint">Keine Auswahl = Allgemein (alle Zuordnungen entfernen).</p>
              {error && <div className="error-banner" role="alert">{error}</div>}
              <div className="archive-question-courses-actions">
                <button type="button" className="primary-button" onClick={save} disabled={isSaving}>
                  {isSaving ? 'Wird gespeichert…' : 'Speichern'}
                </button>
                <button type="button" className="secondary-button" onClick={() => { setDraftIds(question.course_ids ?? []); setError(null); setIsEditing(false); }} disabled={isSaving}>
                  Abbrechen
                </button>
              </div>
            </div>
        )}
      </section>
  );
};

export const ArchiveQuestionDetailView: React.FC<ArchiveQuestionDetailViewProps> = ({
                                                                                      selectedRequestId,
                                                                                      selectedTopic,
                                                                                      archivedQuestions,
                                                                                      isLoadingQuestions,
                                                                                      questionsError,
                                                                                      saveError,
                                                                                      deleteError,
                                                                                      assignmentNotice,
                                                                                      courses = [],
                                                                                      onSaveQuestionCourses = async () => {},
                                                                                      saveSuccess,
                                                                                      isEditMode,
                                                                                      editableQuestions,
                                                                                      isSaving,
                                                                                      isDeleting,
                                                                                      onBackToList,
                                                                                      onStartEdit,
                                                                                      onArchivedQuestionChange,
                                                                                      onCancelEdit,
                                                                                      onSaveArchivedQuestions,
                                                                                      onReloadCollection,
                                                                                      onRequestDelete,
                                                                                      activeFilterName,
                                                                                    }) => {
  const { activeJob } = useJobContext();
  const [isExtendDialogOpen, setIsExtendDialogOpen] = useState(false);
  const [selectedTypes, setSelectedTypes] = useState<QuestionType[]>([]);
  const [selectedDifficulties, setSelectedDifficulties] = useState<QuestionDifficulty[]>([]);
  const hasActiveJob = activeJob?.status === 'pending' || activeJob?.status === 'running';

  const {
    isStarting: isStartingExtension,
    error: extensionError,
    drafts,
    targetQuestionId,
    selectedDraftIds,
    selectedCourseIds: draftCourseIds,
    isLoadingDrafts,
    isSubmittingDrafts,
    draftsError,
    extensionJobError,
    loadDrafts,
    toggleDraftSelection,
    updateDraft,
    toggleCourseSelection: toggleDraftCourseSelection,
    acceptSelectedDrafts,
    replaceTargetQuestion,
    addAlternativeQuestion,
    discardAllDrafts,
    regenerateQuestion,
  } = useCollectionExtension(selectedRequestId);

  const targetQuestion = useMemo(
    () =>
      targetQuestionId
        ? archivedQuestions.find((question) => question.id === targetQuestionId) ?? null
        : null,
    [targetQuestionId, archivedQuestions],
  );

  const archivedQuestionsRef = useRef(archivedQuestions);
  archivedQuestionsRef.current = archivedQuestions;

  // Offene Entwürfe beim Öffnen der Sammlung sowie nach Abschluss eines Erweiterungsjobs laden.
  useEffect(() => {
    void loadDrafts(archivedQuestionsRef.current);
  }, [selectedRequestId, loadDrafts]);

  useEffect(() => {
    if (activeJob?.jobType === 'extend_questions' && activeJob.status === 'completed') {
      void loadDrafts(archivedQuestionsRef.current);
    }
  }, [activeJob?.jobId, activeJob?.jobType, activeJob?.status, loadDrafts]);

  const sourceQuestions = isEditMode ? editableQuestions : archivedQuestions;
  const visibleQuestions = useMemo(
    () => filterQuestionsByTypeAndDifficulty(sourceQuestions, selectedTypes, selectedDifficulties),
    [sourceQuestions, selectedTypes, selectedDifficulties],
  );
  const hasTypeOrDifficultyFilter = selectedTypes.length > 0 || selectedDifficulties.length > 0;

  return (
      <div className="page">
        <ExtendCollectionDialog
            isOpen={isExtendDialogOpen}
            requestId={selectedRequestId}
            onClose={() => setIsExtendDialogOpen(false)}
        />
        {/* Button zum Zurückkehren zur Themen-Liste */}
        <div className="archive-back-button">
          <button
              type="button"
              className="secondary-button"
              onClick={onBackToList}
              disabled={isLoadingQuestions || isSaving || isDeleting}
          >
            <svg
                className="archive-back-icon"
                width="16"
                height="16"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
                aria-hidden="true"
            >
              <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M10 19l-7-7m0 0l7-7m-7 7h18"
              />
            </svg>
            Zurück zur Liste
          </button>
        </div>

        {/* Titel mit dem Namen des ausgewählten Themas */}
        <h1 className="page-title">
          Archiv: {selectedTopic || 'Laden...'}
        </h1>

        {activeFilterName && (
            <div className="archive-active-filter-badge" data-testid="archive-active-filter">
              <span>Filter aktiv: {activeFilterName}</span>
            </div>
        )}

        {/* Loading-State während Fragen geladen werden */}
        {isLoadingQuestions && (
            <div className="archive-loading-state">
              <div className="archive-loading-spinner" aria-hidden="true"></div>
              <p>Fragen werden geladen...</p>
            </div>
        )}

        <ErrorBanner message={questionsError} />
        <ErrorBanner message={saveError} />
        <ErrorBanner message={deleteError} />
        <ErrorBanner message={extensionError} />
        <ErrorBanner message={extensionJobError} />
        {assignmentNotice && <div className="success-banner" role="status">{assignmentNotice}</div>}
        {saveSuccess && (
            <div className="success-banner" role="status">
              <div className="success-banner-content">
                <strong>Gespeichert:</strong> Die Fragen wurden erfolgreich aktualisiert.
              </div>
            </div>
        )}

        <DraftPreview
          drafts={drafts}
          selectedDraftIds={selectedDraftIds}
          selectedCourseIds={draftCourseIds}
          courses={courses}
          targetQuestion={targetQuestion}
          isLoading={isLoadingDrafts}
          isSubmitting={isSubmittingDrafts}
          error={draftsError}
          onToggleDraft={toggleDraftSelection}
          onDraftChange={updateDraft}
          onToggleCourse={toggleDraftCourseSelection}
          onAccept={() => acceptSelectedDrafts(onReloadCollection)}
          onReplace={() => replaceTargetQuestion(onReloadCollection)}
          onAddAlternative={() => addAlternativeQuestion(onReloadCollection)}
          onDiscard={() => discardAllDrafts(onReloadCollection)}
        />

        {/* Empty-State wenn keine Fragen gefunden wurden */}
        {!isLoadingQuestions && !questionsError && archivedQuestions.length === 0 && (
            <div className="archive-empty-state">
              <div className="archive-empty-state-icon" aria-hidden="true">
                <ClipboardList />
              </div>
              <p className="archive-empty-state-title">Keine Fragen gefunden</p>
              <p className="archive-empty-state-description">
                {activeFilterName
                    ? `Für den aktiven Filter (${activeFilterName}) wurden zu diesem Thema keine archivierten Fragen gefunden.`
                    : 'Zu diesem Thema wurden keine archivierten Fragen gefunden.'}
              </p>
            </div>
        )}

        {/* Liste aller archivierten Fragen */}
        {!isLoadingQuestions && !questionsError && archivedQuestions.length > 0 && (
            <>
              {/* Aktionsleiste: Edit-Button oder Save/Cancel-Buttons */}
              {!isEditMode && (
                  <div className="archive-action-bar">
                    <button
                        type="button"
                        className="primary-button archive-button-with-icon"
                        onClick={onStartEdit}
                        disabled={isLoadingQuestions || isSaving || isDeleting}
                    >
                      <svg
                          className="archive-btn-icon"
                          width="18"
                          height="18"
                          fill="none"
                          stroke="currentColor"
                          viewBox="0 0 24 24"
                          aria-hidden="true"
                      >
                        <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            strokeWidth={2}
                            d="m16.862 4.487 1.687-1.688a1.875 1.875 0 1 1 2.652 2.652L10.582 16.07a4.5 4.5 0 0 1-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 0 1 1.13-1.897l8.932-8.931Zm0 0L19.5 7.125M18 14v4.75A2.25 2.25 0 0 1 15.75 21H5.25A2.25 2.25 0 0 1 3 18.75V8.25A2.25 2.25 0 0 1 5.25 6h4.75"
                        />
                      </svg>
                      Bearbeiten
                    </button>
                    <button
                        type="button"
                        className="secondary-button archive-button-with-icon"
                        onClick={() => setIsExtendDialogOpen(true)}
                        disabled={isLoadingQuestions || isSaving || isDeleting || hasActiveJob}
                        title={hasActiveJob ? 'Es läuft bereits ein Job.' : undefined}
                    >
                      Weitere Fragen generieren
                    </button>
                    <ExportDropdownButton
                        jobId={selectedRequestId}
                        mode="archive"
                        disabled={isLoadingQuestions || isSaving || isDeleting}
                    />
                    <button
                        type="button"
                        className="secondary-button archive-button-with-icon"
                        onClick={() => onRequestDelete(selectedRequestId)}
                        disabled={isLoadingQuestions || isSaving || isDeleting}
                        aria-label="Archiv-Eintrag löschen"
                    >
                      <svg
                          className="archive-btn-icon"
                          width="18"
                          height="18"
                          fill="none"
                          stroke="currentColor"
                          viewBox="0 0 24 24"
                          aria-hidden="true"
                      >
                        <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            strokeWidth={2}
                            d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                        />
                      </svg>
                      Löschen
                    </button>
                  </div>
              )}

              {isEditMode && (
                  <div className="archive-action-bar archive-action-bar--edit">
                    <button
                        type="button"
                        className="primary-button archive-button-with-icon"
                        onClick={onSaveArchivedQuestions}
                        disabled={isSaving || editableQuestions.length === 0 || isDeleting}
                    >
                      {isSaving ? (
                          <>
                            <span className="archive-btn-spinner" aria-hidden="true" />
                            Wird gespeichert…
                          </>
                      ) : (
                          <>
                            <svg
                                className="archive-btn-icon"
                                width="18"
                                height="18"
                                fill="none"
                                stroke="currentColor"
                                viewBox="0 0 24 24"
                                aria-hidden="true"
                            >
                              <path
                                  strokeLinecap="round"
                                  strokeLinejoin="round"
                                  strokeWidth={2}
                                  d="M3 16.5v2.25A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75V16.5m-13.5-9L12 3m0 0 4.5 4.5M12 3v13.5"
                              />
                            </svg>
                            Speichern
                          </>
                      )}
                    </button>
                    <button
                        type="button"
                        className="secondary-button archive-button-with-icon"
                        onClick={onCancelEdit}
                        disabled={isSaving || isDeleting}
                    >
                      <svg
                          className="archive-btn-icon"
                          width="18"
                          height="18"
                          fill="none"
                          stroke="currentColor"
                          viewBox="0 0 24 24"
                          aria-hidden="true"
                      >
                        <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            strokeWidth={2}
                            d="M6 18 18 6M6 6l12 12"
                        />
                      </svg>
                      Abbrechen
                    </button>
                  </div>
              )}

              {/* Nur Anzeige filtern – Speichern nutzt weiter die vollständige editableQuestions-Liste. */}
              <QuestionFilterBar
                  selectedTypes={selectedTypes}
                  selectedDifficulties={selectedDifficulties}
                  onTypesChange={setSelectedTypes}
                  onDifficultiesChange={setSelectedDifficulties}
                  visibleCount={visibleQuestions.length}
                  totalCount={sourceQuestions.length}
              />

              {visibleQuestions.length === 0 ? (
                  <div className="archive-empty-state" data-testid="question-filter-empty">
                    <div className="archive-empty-state-icon" aria-hidden="true">
                      <ClipboardList />
                    </div>
                    <p className="archive-empty-state-title">Keine Fragen für diesen Filter</p>
                    <p className="archive-empty-state-description">
                      {hasTypeOrDifficultyFilter
                          ? 'Für die gewählte Kombination aus Fragetyp und Schwierigkeit gibt es keine Treffer.'
                          : 'Zu diesem Thema wurden keine archivierten Fragen gefunden.'}
                    </p>
                  </div>
              ) : (
                  <QuestionsList
                      questions={visibleQuestions}
                      onQuestionChange={isEditMode ? onArchivedQuestionChange : undefined}
                      readOnly={!isEditMode}
                      onRegenerateQuestion={!isEditMode ? regenerateQuestion : undefined}
                      isRegenerateDisabled={hasActiveJob || isStartingExtension || isLoadingQuestions || isSaving || isDeleting}
                      renderQuestionFooter={isEditMode ? undefined : (question) => (
                          <QuestionCourseAssignment question={question} courses={courses} onSave={onSaveQuestionCourses} />
                      )}
                  />
              )}
            </>
        )}
      </div>
  );
};
