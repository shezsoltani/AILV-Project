// src/components/archive/DraftPreview.tsx
// Vorschau für generierte Entwürfe einer Sammlungserweiterung:
// Einzelne Auswahl, Duplikat-Kennzeichnung, LV-Vorauswahl, Übernehmen & Verwerfen.

import React from 'react';
import { EditableQuestionCard, QuestionsList } from '../generate';
import { ErrorBanner } from '../shared';
import type { ArchiveDraft, DuplicateOf } from '../../types/collectionExtension';
import type { Course } from '../../types/courses';
import type { GeneratedQuestion } from '../../types/generatedQuestion';

interface DraftPreviewProps {
  drafts: ArchiveDraft[];
  selectedDraftIds: string[];
  selectedCourseIds: string[];
  courses: Course[];
  targetQuestion?: GeneratedQuestion | null;
  isLoading?: boolean;
  isSubmitting?: boolean;
  error?: string | null;
  onToggleDraft: (draftId: string) => void;
  onDraftChange: (updatedDraft: ArchiveDraft) => void;
  onToggleCourse: (courseId: string) => void;
  onAccept: () => void | Promise<unknown>;
  onReplace?: () => void | Promise<unknown>;
  onAddAlternative?: () => void | Promise<unknown>;
  onDiscard: () => void | Promise<unknown>;
}

function formatDuplicateKind(kind: DuplicateOf['kind']): string {
  switch (kind) {
    case 'existing':
      return 'bereits in Sammlung';
    case 'original':
      return 'wie Originalfrage';
    case 'draft':
      return 'wie anderer Entwurf';
  }
}

export const DraftPreview: React.FC<DraftPreviewProps> = ({
  drafts,
  selectedDraftIds,
  selectedCourseIds,
  courses,
  targetQuestion = null,
  isLoading = false,
  isSubmitting = false,
  error = null,
  onToggleDraft,
  onDraftChange,
  onToggleCourse,
  onAccept,
  onReplace,
  onAddAlternative,
  onDiscard,
}) => {
  if (isLoading) {
    return (
      <section className="draft-preview" aria-label="Vorschau neuer Fragen">
        <p className="draft-preview__loading">Entwürfe werden geladen…</p>
      </section>
    );
  }

  if (drafts.length === 0) {
    return error ? (
      <section className="draft-preview" aria-label="Vorschau neuer Fragen">
        <ErrorBanner message={error} />
      </section>
    ) : null;
  }

  if (targetQuestion) {
    const alternativeDraft = drafts[0];
    return (
      <section className="draft-preview draft-preview--comparison" aria-label="Vergleich neuer Frage">
        <div className="draft-preview__header">
          <div>
            <h2 className="draft-preview__title">Vergleich: Bisherige Frage &amp; Alternative</h2>
            <p className="draft-preview__subtitle">
              Prüfen Sie die neu generierte Alternative und entscheiden Sie, ob sie die bisherige Frage ersetzen oder zusätzlich übernommen werden soll.
            </p>
          </div>
          <div className="draft-preview__actions">
            <button
              type="button"
              className="secondary-button"
              onClick={onDiscard}
              disabled={isSubmitting}
            >
              Verwerfen
            </button>
            <button
              type="button"
              className="secondary-button"
              onClick={onAddAlternative ?? onAccept}
              disabled={isSubmitting}
            >
              Zusätzlich übernehmen
            </button>
            <button
              type="button"
              className="primary-button"
              onClick={onReplace}
              disabled={isSubmitting || !onReplace}
            >
              {isSubmitting ? 'Wird übernommen…' : 'Ersetzen'}
            </button>
          </div>
        </div>

        <ErrorBanner message={error} />

        <div className="draft-preview__comparison">
          <div className="draft-preview__comparison-column">
            <h3 className="draft-preview__comparison-heading">Bisherige Frage</h3>
            <EditableQuestionCard question={targetQuestion} readOnly showCorrectAnswer />
          </div>
          <div className="draft-preview__comparison-column">
            <h3 className="draft-preview__comparison-heading">Neue Alternative</h3>
            <EditableQuestionCard
              question={alternativeDraft}
              onQuestionChange={(updated) => onDraftChange(updated as ArchiveDraft)}
              showCorrectAnswer
              headerExtra={
                alternativeDraft.duplicate_of ? (
                  <span className="draft-preview__duplicate-badge" role="status">
                    Mögliches Duplikat ({formatDuplicateKind(alternativeDraft.duplicate_of.kind)})
                  </span>
                ) : undefined
              }
            />
          </div>
        </div>
      </section>
    );
  }

  const duplicateCount = drafts.filter((draft) => Boolean(draft.duplicate_of)).length;

  return (
    <section className="draft-preview" aria-label="Vorschau neuer Fragen">
      <div className="draft-preview__header">
        <div>
          <h2 className="draft-preview__title">
            Vorschau neuer Fragen ({drafts.length})
          </h2>
          <p className="draft-preview__subtitle">
            {selectedDraftIds.length} von {drafts.length} ausgewählt
            {duplicateCount > 0 &&
              ` · ${duplicateCount} mögliche${duplicateCount === 1 ? 's Duplikat' : ' Duplikate'} standardmäßig abgewählt`}
          </p>
        </div>
        <div className="draft-preview__actions">
          <button
            type="button"
            className="secondary-button"
            onClick={onDiscard}
            disabled={isSubmitting}
          >
            Verwerfen
          </button>
          <button
            type="button"
            className="primary-button"
            onClick={onAccept}
            disabled={isSubmitting || selectedDraftIds.length === 0}
          >
            {isSubmitting ? 'Wird übernommen…' : 'Übernehmen'}
          </button>
        </div>
      </div>

      <ErrorBanner message={error} />

      {courses.length > 0 && (
        <fieldset className="draft-preview__courses" disabled={isSubmitting}>
          <legend>Lehrveranstaltungen für übernommene Fragen</legend>
          <div className="draft-preview__course-list">
            {courses.map((course) => (
              <label key={course.id} className="archive-course-option">
                <input
                  type="checkbox"
                  checked={selectedCourseIds.includes(course.id)}
                  onChange={() => onToggleCourse(course.id)}
                />
                <span>{course.name}</span>
              </label>
            ))}
          </div>
          <p className="draft-preview__courses-hint">
            Keine Auswahl = Allgemein (ohne LV-Zuordnung).
          </p>
        </fieldset>
      )}

      <QuestionsList<ArchiveDraft>
        questions={drafts}
        onQuestionChange={onDraftChange}
        description={null}
        renderQuestionHeader={(draft, index) => {
          const isSelected = selectedDraftIds.includes(draft.id);
          return (
            <div className="draft-preview__card-controls">
              <label className="draft-preview__select-toggle">
                <input
                  type="checkbox"
                  checked={isSelected}
                  onChange={() => onToggleDraft(draft.id)}
                  disabled={isSubmitting}
                  aria-label={`Frage ${index + 1} auswählen`}
                />
                <span>Ausgewählt</span>
              </label>
              {draft.duplicate_of && (
                <span className="draft-preview__duplicate-badge" role="status">
                  Mögliches Duplikat ({formatDuplicateKind(draft.duplicate_of.kind)})
                </span>
              )}
            </div>
          );
        }}
      />
    </section>
  );
};
