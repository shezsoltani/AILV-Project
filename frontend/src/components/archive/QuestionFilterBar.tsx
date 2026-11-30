// Filterleiste für Fragetyp und Schwierigkeitsgrad in der Archiv-Detailansicht.
import React from 'react';
import type { QuestionType } from '../../types/generate';
import type { GeneratedQuestion, QuestionDifficulty } from '../../types/generatedQuestion';
import { QUESTION_TYPE_OPTIONS } from '../../constants/formConstants';

export const DIFFICULTY_OPTIONS: QuestionDifficulty[] = ['easy', 'medium', 'hard'];

const TYPE_CHIP_LABELS: Record<QuestionType, string> = {
  SCQ: 'SCQ',
  MCQ: 'MCQ',
  SHORT_ANSWER: 'Kurzantwort',
  TRUE_FALSE: 'Wahr/Falsch',
};

const DIFFICULTY_CHIP_LABELS: Record<QuestionDifficulty, string> = {
  easy: 'Einfach',
  medium: 'Mittel',
  hard: 'Schwer',
};

export interface QuestionFilterBarProps {
  selectedTypes: QuestionType[];
  selectedDifficulties: QuestionDifficulty[];
  onTypesChange: (types: QuestionType[]) => void;
  onDifficultiesChange: (difficulties: QuestionDifficulty[]) => void;
  visibleCount: number;
  totalCount: number;
}

export function matchesTypeAndDifficultyFilter(
  question: GeneratedQuestion,
  selectedTypes: QuestionType[],
  selectedDifficulties: QuestionDifficulty[],
): boolean {
  const typeOk = selectedTypes.length === 0 || selectedTypes.includes(question.type);
  const difficultyOk =
    selectedDifficulties.length === 0 || selectedDifficulties.includes(question.difficulty);
  return typeOk && difficultyOk;
}

export function filterQuestionsByTypeAndDifficulty(
  questions: GeneratedQuestion[],
  selectedTypes: QuestionType[],
  selectedDifficulties: QuestionDifficulty[],
): GeneratedQuestion[] {
  return questions.filter((question) =>
    matchesTypeAndDifficultyFilter(question, selectedTypes, selectedDifficulties),
  );
}

function toggleValue<T>(values: T[], value: T): T[] {
  return values.includes(value) ? values.filter((entry) => entry !== value) : [...values, value];
}

export const QuestionFilterBar: React.FC<QuestionFilterBarProps> = ({
  selectedTypes,
  selectedDifficulties,
  onTypesChange,
  onDifficultiesChange,
  visibleCount,
  totalCount,
}) => {
  const hasActiveFilter = selectedTypes.length > 0 || selectedDifficulties.length > 0;

  return (
    <div className="archive-question-filter" data-testid="question-filter-bar">
      <div
        className="archive-filter-bar"
        role="toolbar"
        aria-label="Fragen nach Typ und Schwierigkeit filtern"
      >
        <span className="archive-filter-label">Fragetyp:</span>
        {QUESTION_TYPE_OPTIONS.map((type) => {
          const active = selectedTypes.includes(type);
          return (
            <button
              key={type}
              type="button"
              className={`archive-filter-btn ${active ? 'archive-filter-btn--active' : ''}`}
              aria-pressed={active}
              onClick={() => onTypesChange(toggleValue(selectedTypes, type))}
            >
              {TYPE_CHIP_LABELS[type]}
            </button>
          );
        })}

        <span className="archive-filter-label archive-filter-label--spaced">Schwierigkeit:</span>
        {DIFFICULTY_OPTIONS.map((difficulty) => {
          const active = selectedDifficulties.includes(difficulty);
          return (
            <button
              key={difficulty}
              type="button"
              className={`archive-filter-btn ${active ? 'archive-filter-btn--active' : ''}`}
              aria-pressed={active}
              onClick={() => onDifficultiesChange(toggleValue(selectedDifficulties, difficulty))}
            >
              {DIFFICULTY_CHIP_LABELS[difficulty]}
            </button>
          );
        })}

        {hasActiveFilter && (
          <button
            type="button"
            className="archive-filter-btn"
            onClick={() => {
              onTypesChange([]);
              onDifficultiesChange([]);
            }}
          >
            Filter zurücksetzen
          </button>
        )}
      </div>

      <p className="archive-question-filter-count" data-testid="question-filter-count">
        {hasActiveFilter
          ? `${visibleCount} von ${totalCount} Fragen`
          : `${totalCount} Fragen`}
      </p>
    </div>
  );
};
