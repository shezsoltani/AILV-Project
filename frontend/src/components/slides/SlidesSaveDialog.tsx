import { useState, useEffect } from 'react';
import { Modal } from '../shared/Modal';
import { ErrorBanner } from '../shared/ErrorBanner';
import { listCourses } from '../../services/coursesApi';
import type { Course } from '../../types/courses';
import { validateDeckName, MAX_DECK_NAME_LENGTH } from '../../validators/slidesFinalizeValidator';

interface SlidesSaveDialogProps {
  isOpen: boolean;
  onClose: () => void;
  onSave: (name: string, courseIds: string[]) => void;
  defaultTopic: string;
  isSaving?: boolean;
}

export function SlidesSaveDialog({
  isOpen,
  onClose,
  onSave,
  defaultTopic,
  isSaving = false,
}: SlidesSaveDialogProps) {
  const [name, setName] = useState(defaultTopic);
  const [courses, setCourses] = useState<Course[]>([]);
  const [courseIds, setCourseIds] = useState<string[]>([]);
  const [coursesLoading, setCoursesLoading] = useState(false);
  const [coursesError, setCoursesError] = useState<string | null>(null);

  const loadCourses = async () => {
    setCoursesLoading(true);
    setCoursesError(null);
    try {
      setCourses(await listCourses());
    } catch (error) {
      setCoursesError(error instanceof Error ? error.message : 'Lehrveranstaltungen konnten nicht geladen werden.');
    } finally {
      setCoursesLoading(false);
    }
  };

  // Set the default topic whenever the dialog is opened
  useEffect(() => {
    if (isOpen) {
      setName(defaultTopic);
      setCourseIds([]);
      void loadCourses();
    }
  }, [isOpen, defaultTopic]);

  const validationError = validateDeckName(name);
  const isValid = validationError === null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (isValid && !isSaving) {
      onSave(name.trim(), courseIds);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      title="Folien speichern"
      onClose={onClose}
      closeOnOverlayClick={!isSaving}
      closeOnEscape={!isSaving}
    >
      <form onSubmit={handleSubmit} className="slides-save-dialog-form">
        <div className="form-group">
          <label htmlFor="deckName" className="form-label">
            Name des Folien-Decks
          </label>
          <input
            type="text"
            id="deckName"
            className={`form-input${validationError && name.length > 0 ? ' form-input--error' : ''}`}
            value={name}
            onChange={(e) => setName(e.target.value)}
            disabled={isSaving}
            autoFocus
            maxLength={MAX_DECK_NAME_LENGTH}
          />
          <div className="slides-save-dialog-help">
            {validationError && name.length > 0 ? (
              <span className="form-error-message">{validationError}</span>
            ) : (
              <span className="form-helper">
                Geben Sie einen aussagekräftigen Namen ein, um das Deck später wiederzufinden.
              </span>
            )}
            <span className="slides-save-dialog-counter">
              {name.length}/{MAX_DECK_NAME_LENGTH} Zeichen
            </span>
          </div>
        </div>

        <div className="form-group">
          <p className="form-section-title">Lehrveranstaltungen (optional)</p>
          <p className="form-helper">Wählen Sie eine oder mehrere eigene Lehrveranstaltungen. Ohne Auswahl wird das Deck allgemein gespeichert.</p>
          <p className="sr-only" aria-live="polite">
            {courseIds.length === 0 ? 'Aktuelle Auswahl: Keine LV / Allgemein' : `Aktuelle Auswahl: ${courseIds.length} Lehrveranstaltung(en)`}
          </p>
          {coursesLoading && <p className="form-helper" role="status">Lehrveranstaltungen werden geladen …</p>}
          {coursesError && <>
            <ErrorBanner message={coursesError} />
            <button type="button" className="secondary-button" onClick={loadCourses} disabled={coursesLoading || isSaving}>Erneut laden</button>
            <p className="form-helper">Das Deck kann auch ohne LV-Zuordnung gespeichert werden.</p>
          </>}
          {!coursesLoading && !coursesError && courses.length === 0 && <p className="form-helper">Keine eigenen Lehrveranstaltungen vorhanden – das Deck wird allgemein gespeichert.</p>}
          {courses.length > 0 && <div className="checkbox-group" role="group" aria-label="Lehrveranstaltungen">
            {courses.map((course) => <label key={course.id} className={`form-label checkbox-label ${courseIds.includes(course.id) ? 'checkbox-label--checked' : ''}`}>
              <input type="checkbox" className="form-input" checked={courseIds.includes(course.id)} disabled={isSaving || coursesLoading} onChange={() => setCourseIds((current) => current.includes(course.id) ? current.filter((id) => id !== course.id) : [...current, course.id])} />
              <span>{course.name}</span>
            </label>)}
          </div>}
        </div>

        <div className="questions-modal-actions slides-save-dialog-actions">
          <button
            type="button"
            className="secondary-button"
            onClick={onClose}
            disabled={isSaving}
          >
            Abbrechen
          </button>
          <button
            type="submit"
            className="primary-button"
            disabled={!isValid || isSaving}
          >
            {isSaving ? 'Wird gespeichert...' : 'Speichern'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
