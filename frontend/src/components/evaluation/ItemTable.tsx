// src/components/evaluation/ItemTable.tsx
// Tabelle der Testfragen eines Test-Sets (SCRUM-20). Auf dem Handy erscheinen die Zeilen als Karten.

import React from 'react';
import type { EvaluationItem } from '../../types/evaluation';
import { formatInteger } from '../../utils/evaluationFormat';

interface ItemTableProps {
  items: EvaluationItem[];
  actionsDisabled: boolean;
  onEdit: (item: EvaluationItem) => void;
  onDelete: (item: EvaluationItem) => void;
}

export const ItemTable: React.FC<ItemTableProps> = ({ items, actionsDisabled, onEdit, onDelete }) => {
  return (
    <div className="evaluation-table-wrapper">
      <table className="evaluation-table evaluation-table--items">
        <thead>
          <tr>
            <th scope="col" className="evaluation-col-number">
              Nr.
            </th>
            <th scope="col">Frage</th>
            <th scope="col">Erwartete Antwort</th>
            <th scope="col" className="evaluation-col-context">
              Kontext
            </th>
            <th scope="col" className="evaluation-col-actions">
              <span className="sr-only">Aktionen</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              <td className="evaluation-col-number" data-label="Nr.">
                {item.position}
              </td>
              <td data-label="Frage" className="evaluation-cell-text">
                {item.question}
              </td>
              <td data-label="Erwartete Antwort" className="evaluation-cell-text">
                {item.expected_answer}
              </td>
              <td data-label="Kontext" className="evaluation-col-context">
                {item.context ? (
                  <details className="evaluation-context">
                    <summary>
                      Anzeigen ({formatInteger(item.context.length)} Zeichen)
                    </summary>
                    <p className="evaluation-context-text">{item.context}</p>
                  </details>
                ) : (
                  <span className="evaluation-muted">Kein Kontext</span>
                )}
              </td>
              <td className="evaluation-col-actions">
                <div className="evaluation-row-actions">
                  <button
                    type="button"
                    className="course-button"
                    aria-label={`Frage ${item.position} bearbeiten`}
                    disabled={actionsDisabled}
                    onClick={() => onEdit(item)}
                  >
                    Bearbeiten
                  </button>
                  <button
                    type="button"
                    className="course-button course-button--danger"
                    aria-label={`Frage ${item.position} löschen`}
                    disabled={actionsDisabled}
                    onClick={() => onDelete(item)}
                  >
                    Löschen
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};
