// src/components/evaluation/ResultTable.tsx
// Ergebnisse eines Testlaufs pro Frage (SCRUM-20). Auf dem Handy als Karten.
// Fehlende Antworten und Scores werden mit Grund angezeigt statt leer zu bleiben.

import React from 'react';
import type { EvaluationResult } from '../../types/evaluation';
import { formatDuration, formatScore } from '../../utils/evaluationFormat';

interface ResultTableProps {
  results: EvaluationResult[];
}

function MatchBadge({ result }: { result: EvaluationResult }) {
  if (result.score === null) {
    return <span className="evaluation-badge evaluation-badge--neutral">Nicht bewertet</span>;
  }
  return result.matched ? (
    <span className="evaluation-badge evaluation-badge--completed">Ja</span>
  ) : (
    <span className="evaluation-badge evaluation-badge--failed">Nein</span>
  );
}

export const ResultTable: React.FC<ResultTableProps> = ({ results }) => {
  return (
    <div className="evaluation-table-wrapper">
      <table className="evaluation-table evaluation-table--results">
        <thead>
          <tr>
            <th scope="col" className="evaluation-col-number">
              Nr.
            </th>
            <th scope="col">Frage</th>
            <th scope="col">Erwartete Antwort</th>
            <th scope="col">Antwort des Modells</th>
            <th scope="col" className="evaluation-col-score">
              Score
            </th>
            <th scope="col" className="evaluation-col-match">
              Übereinstimmend
            </th>
            <th scope="col" className="evaluation-col-duration">
              Dauer
            </th>
          </tr>
        </thead>
        <tbody>
          {results.map((result) => {
            const noAnswer = result.answer === null;
            return (
              <tr
                key={result.id}
                className={
                  result.score === null
                    ? 'evaluation-result--unscored'
                    : result.matched
                      ? 'evaluation-result--matched'
                      : 'evaluation-result--mismatch'
                }
              >
                <td className="evaluation-col-number" data-label="Nr.">
                  {result.position}
                </td>
                <td data-label="Frage" className="evaluation-cell-text">
                  {result.question}
                </td>
                <td data-label="Erwartete Antwort" className="evaluation-cell-text">
                  {result.expected_answer}
                </td>
                <td data-label="Antwort des Modells" className="evaluation-cell-text">
                  {noAnswer ? (
                    <>
                      <span className="evaluation-muted">Keine Antwort</span>
                      {result.error && <p className="evaluation-cell-error">{result.error}</p>}
                    </>
                  ) : (
                    result.answer
                  )}
                </td>
                <td data-label="Score" className="evaluation-col-score">
                  {result.score === null ? (
                    <>
                      <span className="evaluation-muted">Kein Score</span>
                      {!noAnswer && result.error && (
                        <p className="evaluation-cell-error">{result.error}</p>
                      )}
                    </>
                  ) : (
                    <span className="evaluation-score">{formatScore(result.score)}</span>
                  )}
                </td>
                <td data-label="Übereinstimmend" className="evaluation-col-match">
                  <MatchBadge result={result} />
                </td>
                <td data-label="Dauer" className="evaluation-col-duration">
                  {formatDuration(result.duration_ms)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};
