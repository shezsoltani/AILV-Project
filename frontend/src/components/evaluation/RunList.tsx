// src/components/evaluation/RunList.tsx
// Liste der Testläufe eines Test-Sets (SCRUM-20): Datum, Modell, Status, Anteil übereinstimmend.

import React from 'react';
import { Link } from 'react-router-dom';
import type { EvaluationRun } from '../../types/evaluation';
import { formatDateToGerman } from '../../utils/dateUtils';
import {
  formatDuration,
  formatMatchShare,
  formatModel,
  formatScore,
  runStatusLabel,
} from '../../utils/evaluationFormat';
import { RunStatusBadge } from './RunStatusBadge';

interface RunListProps {
  runs: EvaluationRun[];
}

export const RunList: React.FC<RunListProps> = ({ runs }) => {
  return (
    <div className="evaluation-table-wrapper">
      <table className="evaluation-table evaluation-table--runs">
        <thead>
          <tr>
            <th scope="col">Gestartet</th>
            <th scope="col">Modell</th>
            <th scope="col">Status</th>
            <th scope="col">Übereinstimmend</th>
            <th scope="col">Ø Score</th>
            <th scope="col">Ø Dauer</th>
            <th scope="col" className="evaluation-col-actions">
              <span className="sr-only">Ergebnisse</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => {
            const started = formatDateToGerman(run.created_at);
            return (
              <tr key={run.id}>
                <td data-label="Gestartet">{started}</td>
                <td data-label="Modell">{formatModel(run.provider, run.model)}</td>
                <td data-label="Status">
                  <RunStatusBadge status={run.status} />
                </td>
                <td data-label="Übereinstimmend">
                  {formatMatchShare(run.matched_count, run.item_count)}
                </td>
                <td data-label="Ø Score">{formatScore(run.average_score)}</td>
                <td data-label="Ø Dauer">{formatDuration(run.average_duration_ms)}</td>
                <td className="evaluation-col-actions">
                  <Link
                    to={`/evaluation/runs/${run.id}`}
                    className="course-button evaluation-link-button"
                    aria-label={`Ergebnisse des Testlaufs vom ${started} (${runStatusLabel(run.status)}) ansehen`}
                  >
                    Ergebnisse
                  </Link>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};
