import React, { useState, useEffect } from 'react';
import { useParams } from 'react-router-dom';
import { ArrowLeft, Pencil, Trash2 } from 'lucide-react';
import type { DeckSlideItem, SlideDraft } from '../../types/slides';
import type { Course } from '../../types/courses';
import { CoursePicker } from '../../components/courses';
import { RegenerateSlideDialog } from '../../components/slides/RegenerateSlideDialog';
import { SlidesPreview } from '../../components/slides/SlidesPreview';
import { ErrorBanner, ConfirmDialog, Modal, RenameDialog, SlidesExportDropdownButton, SourceDocumentButton } from '../../components/shared';
import { formatDateToGerman } from '../../utils/dateUtils';
import { useDeckDetail } from '../../hooks/slides/useDeckDetail';
import { useUnsavedChanges } from '../../hooks/shared/useUnsavedChanges';
import { listCourses } from '../../services/coursesApi';
import { getCourseAssignmentErrorMessage, getUserFriendlyMessage } from '../../error-handling/errorMappers';

const toDrafts = (slides: DeckSlideItem[]): SlideDraft[] =>
  slides.map((slide) => ({
    position: slide.position,
    slide_type: slide.slide_type || 'content',
    title: slide.title || '',
    bullets: slide.bullets || [],
    body_text: slide.body_text ?? null,
    examples: slide.examples || [],
    layout: slide.layout ?? null,
    columns: slide.columns ?? [],
    notes: slide.notes ?? null,
  }));

export const SlidesDeckDetailPage: React.FC = () => {
  const { deckId } = useParams<{ deckId: string }>();
  const [isPreviewOpen] = useState(true);
  const [editedSlides, setEditedSlides] = useState<SlideDraft[]>([]);
  const [isEditing, setIsEditing] = useState(false);
  const [courses, setCourses] = useState<Course[]>([]);
  const [courseDraft, setCourseDraft] = useState<string[]>([]);
  const [isEditingCourses, setIsEditingCourses] = useState(false);
  const [isSavingCourses, setIsSavingCourses] = useState(false);
  const [isRenaming, setIsRenaming] = useState(false);
  const [regenerateIndex, setRegenerateIndex] = useState<number | null>(null);
  const [courseError, setCourseError] = useState<string | null>(null);

  useEffect(() => {
    listCourses().then(setCourses).catch((loadError) => setCourseError(getUserFriendlyMessage(loadError)));
  }, []);

  const {
    deck,
    isLoading,
    error,
    isDeleteDialogOpen,
    isDeleting,
    isUpdating,
    updateSuccess,
    setIsDeleteDialogOpen,
    handleDeleteConfirm,
    handleUpdateDeck,
    handleUpdateCourses,
    handleRename,
    handleBack,
  } = useDeckDetail(deckId);

  // Initialisiere die lokalen Bearbeitungs-Folien, wenn das Deck geladen wurde
  useEffect(() => {
    if (deck && deck.slides) {
      setEditedSlides(toDrafts(deck.slides));
    }
  }, [deck?.slides]);

  const hasUnsavedChanges =
    isEditing && !isDeleting && deck !== null &&
    JSON.stringify(editedSlides) !== JSON.stringify(toDrafts(deck.slides));
  const { dialogProps: unsavedChangesDialog } = useUnsavedChanges(hasUnsavedChanges);

  if (isLoading) {
    return (
      <div className="page">
        <div className="archive-loading-state">
          <div className="archive-loading-spinner" aria-hidden="true"></div>
          <p>Foliendeck wird geladen …</p>
        </div>
      </div>
    );
  }

  if (error && !deck) {
    return (
      <div className="page">
        <button type="button" className="back-link" onClick={handleBack}>
          <ArrowLeft aria-hidden="true" />
          Zurück zum Archiv
        </button>
        <ErrorBanner message={error} />
      </div>
    );
  }

  if (!deck) {
    return null;
  }

  const handleSlideChange = (index: number, updatedSlide: SlideDraft) => {
    const newSlides = [...editedSlides];
    newSlides[index] = updatedSlide;
    setEditedSlides(newSlides);
  };

  const handleSave = async () => {
    if (await handleUpdateDeck(editedSlides)) {
      setIsEditing(false);
    }
  };

  const toggleCourse = (courseId: string) => {
    setCourseDraft((current) => current.includes(courseId)
      ? current.filter((id) => id !== courseId)
      : [...current, courseId]);
  };

  const saveCourseAssignment = async () => {
    if (!deckId) return;
    setIsSavingCourses(true);
    setCourseError(null);
    try {
      await handleUpdateCourses(courseDraft);
      setIsEditingCourses(false);
    } catch (saveError) {
      setCourseError(getCourseAssignmentErrorMessage(saveError));
    }
    setIsSavingCourses(false);
  };

  return (
    <div className="page">
      <button type="button" className="back-link" onClick={handleBack} disabled={isDeleting}>
        <ArrowLeft aria-hidden="true" />
        Zurück zum Archiv
      </button>

      <h1 className="page-title">{deck.name}</h1>
      <p className="page-description">
        {deck.slides.length} {deck.slides.length === 1 ? 'Folie' : 'Folien'}
        {deck.created_at && `, erstellt am ${formatDateToGerman(deck.created_at)}`}
      </p>

      {/* Folien-Vorschau im Modal */}
      <Modal
        isOpen={isPreviewOpen}
        title={deck.name}
        titleAction={(
          <button
            type="button"
            className="icon-button"
            aria-label="Titel ändern"
            title="Titel ändern"
            onClick={() => setIsRenaming(true)}
          >
            <Pencil aria-hidden="true" />
          </button>
        )}
        onClose={handleBack}
        size="large"
        variant="result"
        labelledById="deck-preview-title"
      >
        <section className={`archive-question-courses${isEditingCourses ? ' archive-question-courses--editing' : ''}`} aria-label="LV-Zuordnung des Foliendecks">
          <div className="archive-question-courses-current">
            <strong>Lehrveranstaltungen:</strong>{' '}
            {(deck.course_ids ?? []).length ? (deck.course_ids ?? []).map((id) => <span key={id} className="archive-course-chip">{courses.find((course) => course.id === id)?.name ?? 'Unbekannte LV'}</span>) : <span className="archive-course-chip archive-course-chip--general">Allgemein</span>}
          </div>
          {deck.request_id && deck.document_name && (
            <SourceDocumentButton requestId={deck.request_id} name={deck.document_name} />
          )}
          {!isEditingCourses ? <button type="button" className="secondary-button archive-question-courses-edit" onClick={() => { setCourseDraft(deck.course_ids ?? []); setCourseError(null); setIsEditingCourses(true); }}>LV-Zuordnung ändern</button> : <div className="archive-question-courses-editor">
            <fieldset disabled={isSavingCourses}>
              <legend>Lehrveranstaltungen auswählen</legend>
              {courses.length === 0
                ? <p>Keine eigenen LVs verfügbar.</p>
                : <CoursePicker courses={courses} selectedIds={courseDraft} onToggle={toggleCourse} disabled={isSavingCourses} />}
            </fieldset>
            <p className="archive-question-courses-hint">Keine Auswahl = Allgemein (alle Zuordnungen entfernen).</p>
            {courseError && <ErrorBanner message={courseError} />}
            <div className="archive-question-courses-actions">
              <button type="button" className="primary-button" onClick={saveCourseAssignment} disabled={isSavingCourses}>{isSavingCourses ? 'Wird gespeichert…' : 'Speichern'}</button>
              <button type="button" className="secondary-button" onClick={() => { setCourseDraft(deck.course_ids ?? []); setCourseError(null); setIsEditingCourses(false); }} disabled={isSavingCourses}>Abbrechen</button>
            </div>
          </div>}
        </section>

        {courseError && !isEditingCourses && <ErrorBanner message={courseError} />}

        <SlidesPreview
          slides={editedSlides}
          deckTitle={deck.name}
          isEditing={isEditing}
          onSlideChange={handleSlideChange}
          onRegenerate={isEditing ? setRegenerateIndex : undefined}
        />

        <ErrorBanner message={error} />

        {updateSuccess && (
          <div className="success-banner success-banner--modal" role="status">
            <strong>Gespeichert:</strong> Die Folien wurden aktualisiert.
          </div>
        )}

        <div className="questions-modal-actions">
          <button
            type="button"
            className="secondary-button danger-text-button questions-modal-actions-start"
            onClick={() => setIsDeleteDialogOpen(true)}
            disabled={isDeleting || isUpdating}
          >
            <Trash2 aria-hidden="true" />
            Löschen
          </button>

          <button
            type="button"
            className="secondary-button"
            onClick={handleBack}
            disabled={isUpdating}
          >
            Schließen
          </button>
          <SlidesExportDropdownButton
            jobId={deckId ?? ''}
            mode="archive"
            disabled={isDeleting || isUpdating}
          />
          {isEditing ? (
            <>
              <button
                type="button"
                className="secondary-button"
                onClick={() => {
                  if (deck && deck.slides) {
                    setEditedSlides(toDrafts(deck.slides));
                  }
                  setIsEditing(false);
                }}
                disabled={isUpdating}
              >
                Abbrechen
              </button>
              <button
                type="button"
                className="primary-button"
                onClick={handleSave}
                disabled={isUpdating}
              >
                {isUpdating ? 'Wird gespeichert …' : 'Änderungen speichern'}
              </button>
            </>
          ) : (
            <button
              type="button"
              className="primary-button"
              onClick={() => setIsEditing(true)}
              disabled={isUpdating}
            >
              Folien bearbeiten
            </button>
          )}
        </div>
      </Modal>

      {deckId && regenerateIndex !== null && (
        <RegenerateSlideDialog
          deckId={deckId}
          slide={editedSlides[regenerateIndex]}
          onAccept={(slide) => {
            handleSlideChange(regenerateIndex, slide);
            setRegenerateIndex(null);
          }}
          onClose={() => setRegenerateIndex(null)}
        />
      )}
      {isRenaming && (
        <RenameDialog currentTitle={deck.name} onSave={handleRename} onClose={() => setIsRenaming(false)} />
      )}
      <ConfirmDialog
        isOpen={isDeleteDialogOpen}
        title="Foliendeck löschen"
        description={`Möchten Sie das Foliendeck „${deck.name}“ wirklich löschen? Diese Aktion kann nicht rückgängig gemacht werden.`}
        confirmLabel={isDeleting ? 'Wird gelöscht …' : 'Endgültig löschen'}
        cancelLabel="Abbrechen"
        onConfirm={handleDeleteConfirm}
        onCancel={() => !isDeleting && setIsDeleteDialogOpen(false)}
        isLoading={isDeleting}
      />
      <ConfirmDialog {...unsavedChangesDialog} />
    </div>
  );
};
