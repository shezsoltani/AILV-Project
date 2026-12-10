// src/components/QuestionsList.tsx
// Container, der alle generierten Fragen anzeigt und verwaltet.
import React, { useState } from 'react';
import type { GeneratedQuestion } from '../../types/generatedQuestion';
import { EditableQuestionCard } from './EditableQuestionCard';

// Definiert, welche Daten (Props) diese Komponente von außen erhält
interface QuestionsListProps<T extends GeneratedQuestion = GeneratedQuestion> {
  questions: T[]; // Array aller generierten Fragen
  onQuestionChange?: (updatedQuestion: T) => void; // Funktion bei Frageänderung (optional für read-only)
  readOnly?: boolean; // Wenn true, werden Fragen nicht editierbar angezeigt
  onRegenerateQuestion?: (questionId: string) => void; // optionaler "Neu generieren"-Trigger je Karte
  isRegenerateDisabled?: boolean;
  description?: React.ReactNode; // Optionaler Beschreibungstext (null blendet Beschreibung aus)
  renderQuestionHeader?: (question: T, index: number) => React.ReactNode; // optionaler Zusatz im Kartenkopf
  renderQuestionFooter?: (question: T) => React.ReactNode; // optionaler Zusatz unter jeder Frage
}

export function QuestionsList<T extends GeneratedQuestion = GeneratedQuestion>({
  questions,
  onQuestionChange,
  readOnly = false,
  onRegenerateQuestion,
  isRegenerateDisabled = false,
  description,
  renderQuestionHeader,
  renderQuestionFooter,
}: QuestionsListProps<T>) {
  // State für die Anzeige der richtigen Antworten (bei MCQ und TRUE_FALSE-Fragen relevant)
  const [showCorrectAnswer, setShowCorrectAnswer] = useState<boolean>(false);

  // Wenn keine Fragen vorhanden sind, nichts anzeigen
  if (questions.length === 0) {
    return null;
  }

  const descriptionContent =
    description !== undefined
      ? description
      : readOnly
        ? 'Archivierte Fragen (nur lesend)'
        : 'Die Generierung der Prüfungsfragen ist abgeschlossen. Die Inhalte, Schwierigkeitsgrade und Antwortoptionen können nun überprüft, editiert und final gespeichert werden.';
  const checkedQuestions = questions.filter((question) => question.fact_check != null);
  const supportedCount = checkedQuestions.filter((question) => question.fact_check?.status === 'supported').length;

  return (
    <section className="questions-section">
      {descriptionContent !== null && (
        <p className="questions-description">{descriptionContent}</p>
      )}

      {checkedQuestions.length > 0 && (
        <p className="fact-check-summary" role="status">
          {supportedCount} von {checkedQuestions.length} {checkedQuestions.length === 1 ? 'geprüften Frage' : 'geprüften Fragen'} belegt
        </p>
      )}

      {/* Für jede Frage wird eine bearbeitbare Karte gerendert */}
      <div className="questions-list">
        {questions.map((q, index) => (
          <EditableQuestionCard
            key={q.id}
            question={q}
            questionNumber={index + 1}
            totalQuestions={questions.length}
            onQuestionChange={onQuestionChange ? (updated) => onQuestionChange(updated as T) : undefined}
            showCorrectAnswer={showCorrectAnswer}
            readOnly={readOnly}
            onRegenerate={onRegenerateQuestion}
            isRegenerateDisabled={isRegenerateDisabled}
            headerExtra={renderQuestionHeader?.(q, index)}
            footer={renderQuestionFooter?.(q)}
          />
        ))}
      </div>

      {/* Button anzeigen, wenn es mindestens eine MCQ oder TRUE_FALSE-Frage mit richtiger Antwort gibt */}
      {questions.some((q) => (q.type === 'MCQ' || q.type === 'TRUE_FALSE') && q.correct_index !== undefined) && (
        <div className="questions-toggle-wrapper">
          <button
            type="button"
            className="secondary-button"
            onClick={() => setShowCorrectAnswer(!showCorrectAnswer)}
          >
            {showCorrectAnswer ? 'Antwort ausblenden' : 'Richtige Antwort anzeigen'}
          </button>
        </div>
      )}
    </section>
  );
};
