// src/pages/SlidesArchivePage.tsx
// Archivseite für gespeicherte Foliendecks.

import React from 'react';
import { SlidesDeckCard } from '../../components/slides';
import { ErrorBanner, ConfirmDialog } from '../../components/shared';
import { listDecks, deleteDeck } from '../../services/slidesApi';
import type { DeckListItem } from '../../types/slides';
import { formatDateToGerman } from '../../utils/dateUtils';
import { listCourses } from '../../services/coursesApi';
import type { Course } from '../../types/courses';

export const SlidesArchivePage: React.FC = () => {
  const [decks, setDecks] = React.useState<DeckListItem[]>([]);
  const [isLoading, setIsLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [deleteDeckId, setDeleteDeckId] = React.useState<string | null>(null);
  const [isDeleting, setIsDeleting] = React.useState(false);
  const [courses, setCourses] = React.useState<Course[]>([]);
  const [selectedCourseIds, setSelectedCourseIds] = React.useState<string[]>([]);
  const [filterUnassigned, setFilterUnassigned] = React.useState(false);
  const [coursesError, setCoursesError] = React.useState<string | null>(null);

  React.useEffect(() => {
    async function loadDecks() {
      try {
        setIsLoading(true);
        setError(null);

        const response = await listDecks();

        setDecks(response.decks);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Foliendecks konnten nicht geladen werden.');
      } finally {
        setIsLoading(false);
      }
    }

    loadDecks();
    listCourses().then(setCourses).catch((err) => setCoursesError(err instanceof Error ? err.message : 'Lehrveranstaltungen konnten nicht geladen werden.'));
  }, []);

  const visibleDecks = decks.filter((deck) => {
    if (filterUnassigned) return (deck.course_ids ?? []).length === 0;
    if (selectedCourseIds.length === 0) return true;
    return selectedCourseIds.some((courseId) => (deck.course_ids ?? []).includes(courseId));
  });

  const handleDeleteClick = (deckId: string) => {
    setDeleteDeckId(deckId);
  };

  const handleConfirmDelete = async () => {
    if (!deleteDeckId) return;

    try {
      setIsDeleting(true);
      await deleteDeck(deleteDeckId);
      setDecks(decks.filter((d) => d.id !== deleteDeckId));
      setDeleteDeckId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Foliendeck konnte nicht gelöscht werden.');
    } finally {
      setIsDeleting(false);
    }
  };

  const handleCancelDelete = () => {
    setDeleteDeckId(null);
  };

  return (
    <div className="page">
      <h1 className="page-title">Folien-Archiv</h1>
      <p className="page-description">
        Hier finden Sie alle gespeicherten Foliendecks.
      </p>

      {isLoading && (
        <div className="archive-loading-state">
          <div className="archive-loading-spinner" aria-hidden="true"></div>
          <p>Foliendecks werden geladen...</p>
        </div>
      )}

      <ErrorBanner message={error} />
      <ErrorBanner message={coursesError} />

      {!isLoading && decks.length > 0 && <div className="archive-filter-bar" role="toolbar" aria-label="Folienarchiv nach Lehrveranstaltungen filtern">
        <span className="archive-filter-label">Filter:</span>
        <button type="button" className={`archive-filter-btn ${selectedCourseIds.length === 0 && !filterUnassigned ? 'archive-filter-btn--active' : ''}`} aria-pressed={selectedCourseIds.length === 0 && !filterUnassigned} onClick={() => { setSelectedCourseIds([]); setFilterUnassigned(false); }}>Alle</button>
        <button type="button" className={`archive-filter-btn ${filterUnassigned ? 'archive-filter-btn--active' : ''}`} aria-pressed={filterUnassigned} onClick={() => { setSelectedCourseIds([]); setFilterUnassigned(true); }}>Ohne LV / Allgemein</button>
        {courses.map((course) => {
          const active = selectedCourseIds.includes(course.id);
          return <button key={course.id} type="button" className={`archive-filter-btn ${active ? 'archive-filter-btn--active' : ''}`} aria-pressed={active} onClick={() => { setFilterUnassigned(false); setSelectedCourseIds((current) => active ? current.filter((id) => id !== course.id) : [...current, course.id]); }}>{course.name}</button>;
        })}
      </div>}

      {!isLoading && !error && decks.length === 0 && (
        <div className="archive-empty-state">
          <div className="archive-empty-state-icon" aria-hidden="true">
            Folien
          </div>
          <p className="archive-empty-state-title">
            Noch keine Foliendecks gespeichert
          </p>
          <p className="archive-empty-state-description">
            Generieren und speichern Sie Folien, um sie hier wiederzufinden.
          </p>
        </div>
      )}

      {!isLoading && !error && decks.length > 0 && (
        <div className="archive-topics-list">
          {visibleDecks.length === 0 ? <p className="archive-group-empty">Keine Foliendecks für diesen Filter gefunden.</p> : visibleDecks.map((deck) => (
            <SlidesDeckCard
              key={deck.id}
              deck={deck}
              courseNames={(deck.course_ids ?? []).map((id) => courses.find((course) => course.id === id)?.name ?? 'Unbekannte LV')}
              formatDate={formatDateToGerman}
              onDeleteClick={handleDeleteClick}
              deleteDisabled={isDeleting}
            />
          ))}
        </div>
      )}
      <ConfirmDialog
        isOpen={!!deleteDeckId}
        title="Foliendeck löschen"
        description="Sind Sie sicher, dass Sie dieses Foliendeck dauerhaft löschen möchten? Diese Aktion kann nicht rückgängig gemacht werden."
        confirmLabel={isDeleting ? 'Lösche...' : 'Löschen'}
        onConfirm={handleConfirmDelete}
        onCancel={handleCancelDelete}
      />
    </div>
  );
};
