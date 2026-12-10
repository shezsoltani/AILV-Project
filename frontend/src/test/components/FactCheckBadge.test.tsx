import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { FactCheckBadge } from '../../components/generate/FactCheckBadge';
import type { FactCheckStatus } from '../../types/generatedQuestion';

const statuses: Array<[FactCheckStatus, string]> = [
  ['supported', 'Belegt'],
  ['partially_supported', 'Teilweise belegt'],
  ['not_supported', 'Nicht belegt'],
  ['not_checked', 'Nicht geprüft'],
];

describe('FactCheckBadge', () => {
  it.each(statuses)('zeigt den Status %s mit verständlichem Text', (status, label) => {
    render(<FactCheckBadge questionId="q-1" factCheck={{ status, evidence: [], note: null }} />);
    expect(screen.getByText(label)).toBeInTheDocument();
  });

  it('zeigt nichts, wenn fact_check leer ist', () => {
    const { container } = render(<FactCheckBadge questionId="q-1" factCheck={null} />);
    expect(container.firstChild).toBeNull();
  });

  it('klappt wörtliche Belege und Begründung auf', () => {
    render(<FactCheckBadge questionId="q-1" factCheck={{
      status: 'supported', evidence: ['Ein wörtlicher Satz aus der Vorlesung.'], note: 'Das Zitat belegt die Antwort.',
    }} />);

    fireEvent.click(screen.getByText('Belege und Hinweis anzeigen'));
    expect(screen.getByText('Ein wörtlicher Satz aus der Vorlesung.').closest('blockquote')).toBeInTheDocument();
    expect(screen.getByText('Das Zitat belegt die Antwort.')).toBeInTheDocument();
  });

  it('zeigt bei nicht belegten Fragen den Hinweis statt Zitaten', () => {
    render(<FactCheckBadge questionId="q-1" factCheck={{ status: 'not_supported', evidence: [], note: 'Kein Treffer.' }} />);
    fireEvent.click(screen.getByText('Belege und Hinweis anzeigen'));
    expect(screen.getByText('In den mitgegebenen Unterlagen steht dazu nichts.')).toBeInTheDocument();
    expect(screen.queryByRole('blockquote')).not.toBeInTheDocument();
  });

  it('erklärt, dass die Frage nach der Prüfung geändert wurde', () => {
    render(<FactCheckBadge questionId="q-1" factCheck={{ status: 'not_checked', evidence: [], note: 'Frage wurde manuell nachbearbeitet.' }} />);
    fireEvent.click(screen.getByText('Belege und Hinweis anzeigen'));
    expect(screen.getByText('Frage wurde nach der Prüfung geändert.')).toBeInTheDocument();
  });
});
