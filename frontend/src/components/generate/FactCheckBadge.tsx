import type { FactCheckResult, FactCheckStatus } from '../../types/generatedQuestion';

interface FactCheckBadgeProps {
  factCheck?: FactCheckResult | null;
  questionId: string;
}

const STATUS_LABELS: Record<FactCheckStatus, string> = {
  supported: 'Belegt',
  partially_supported: 'Teilweise belegt',
  not_supported: 'Nicht belegt',
  not_checked: 'Nicht geprüft',
};

function getNotCheckedExplanation(note?: string | null): string {
  const normalizedNote = note?.toLocaleLowerCase('de') ?? '';
  if (normalizedNote.includes('bearbeitet') || normalizedNote.includes('nachbearbeitet') || normalizedNote.includes('geändert')) {
    return 'Frage wurde nach der Prüfung geändert.';
  }
  return 'Die Prüfung konnte nicht abgeschlossen werden.';
}

export function FactCheckBadge({ factCheck, questionId }: FactCheckBadgeProps) {
  if (!factCheck) return null;

  const statusLabel = STATUS_LABELS[factCheck.status];
  const notSupported = factCheck.status === 'not_supported';
  const notChecked = factCheck.status === 'not_checked';
  const note = notChecked ? getNotCheckedExplanation(factCheck.note) : factCheck.note;
  const detailsId = `fact-check-details-${questionId}`;

  return (
    <details className={`fact-check fact-check--${factCheck.status}`}>
      <summary className="fact-check__summary" aria-controls={detailsId}>
        <span className={`fact-check__badge fact-check__badge--${factCheck.status}`}>
          {statusLabel}
        </span>
        <span className="fact-check__toggle">Belege und Hinweis anzeigen</span>
      </summary>
      <div className="fact-check__details" id={detailsId}>
        {notSupported ? (
          <p className="fact-check__explanation">In den mitgegebenen Unterlagen steht dazu nichts.</p>
        ) : notChecked ? (
          <p className="fact-check__explanation">{note}</p>
        ) : factCheck.evidence.length > 0 ? (
          <div className="fact-check__evidence" aria-label="Wörtliche Belege aus den Unterlagen">
            {factCheck.evidence.map((quote, index) => (
              <blockquote className="fact-check__quote" key={`${questionId}-evidence-${index}`}>
                {quote}
              </blockquote>
            ))}
          </div>
        ) : (
          <p className="fact-check__explanation">Für diese Frage wurden keine Zitate zurückgegeben.</p>
        )}
        {!notChecked && factCheck.note && <p className="fact-check__note">{factCheck.note}</p>}
      </div>
    </details>
  );
}
