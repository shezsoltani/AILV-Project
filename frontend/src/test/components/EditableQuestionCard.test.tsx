import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { EditableQuestionCard } from '../../components/generate';

describe('EditableQuestionCard Interactions', () => {
  const mockQuestion = {
    id: 'q1',
    question: 'Was ist die Hauptstadt?',
    type: 'SHORT_ANSWER',
    difficulty: 'easy',
    answer: 'Wien'
  };

  it('sollte onQuestionChange aufrufen, wenn die Antwort bearbeitet wird', () => {
    const mockOnChange = vi.fn();
    render(<EditableQuestionCard question={mockQuestion as any} onQuestionChange={mockOnChange} />);
    
    // Suche das Feld mit dem aktuellen Antwort-Wert
    const input = screen.getByDisplayValue('Wien');
    fireEvent.change(input, { target: { value: 'Salzburg' } });

    // Prüfen, ob die Callback-Funktion getriggert wurde
    expect(mockOnChange).toHaveBeenCalled();
  });

  it('sollte im readOnly-Modus keine Bearbeitung zulassen', () => {
    render(<EditableQuestionCard question={mockQuestion as any} readOnly={true} onQuestionChange={() => {}} />);
    const input = screen.getByDisplayValue('Wien');
    expect(input).toHaveAttribute('readOnly');
  });

  it('sollte leere Fragetexte weitergeben (Validierung erfolgt serverseitig)', () => {
    const mockOnChange = vi.fn();
    render(<EditableQuestionCard question={mockQuestion as any} onQuestionChange={mockOnChange} />);

    const questionInput = screen.getByDisplayValue('Was ist die Hauptstadt?');
    fireEvent.change(questionInput, { target: { value: '' } });

    expect(mockOnChange).toHaveBeenCalledWith(
      expect.objectContaining({ question: '', answer: 'Wien' }),
    );
  });

  it('setzt die Fact-Check-Anzeige nach einer Bearbeitung auf Nicht geprüft', () => {
    const mockOnChange = vi.fn();
    render(<EditableQuestionCard
      question={{
        ...mockQuestion,
        fact_check: { status: 'supported', evidence: ['Zitat'], note: 'Belegt.' },
      } as any}
      onQuestionChange={mockOnChange}
    />);

    fireEvent.change(screen.getByDisplayValue('Wien'), { target: { value: 'Graz' } });

    expect(screen.getByText('Nicht geprüft')).toBeInTheDocument();
    expect(mockOnChange).toHaveBeenCalledWith(expect.objectContaining({
      fact_check: {
        status: 'not_checked',
        evidence: [],
        note: 'Frage wurde manuell nachbearbeitet. Bitte erneut prüfen.',
      },
    }));
  });
});
