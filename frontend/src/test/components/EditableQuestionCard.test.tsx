import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { EditableQuestionCard } from '../../components/generate';
import type { GeneratedQuestion } from '../../types/generatedQuestion';

describe('EditableQuestionCard Interactions', () => {
  const mockQuestion: GeneratedQuestion = {
    id: 'q1',
    question: 'Was ist die Hauptstadt?',
    type: 'SHORT_ANSWER',
    difficulty: 'easy',
    answer: 'Wien'
  };

  it('sollte onQuestionChange aufrufen, wenn die Antwort bearbeitet wird', () => {
    const mockOnChange = vi.fn();
    render(<EditableQuestionCard question={mockQuestion} onQuestionChange={mockOnChange} />);
    
    // Suche das Feld mit dem aktuellen Antwort-Wert
    const input = screen.getByDisplayValue('Wien');
    fireEvent.change(input, { target: { value: 'Salzburg' } });

    // Prüfen, ob die Callback-Funktion getriggert wurde
    expect(mockOnChange).toHaveBeenCalled();
  });

  it('misst die Textfelder nur neu, wenn sich diese Frage ändert', async () => {
    const measure = vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockReturnValue(40);
    const { rerender } = render(<EditableQuestionCard question={mockQuestion} onQuestionChange={() => {}} />);
    await waitFor(() => expect(measure).toHaveBeenCalled());
    measure.mockClear();

    // So rendert die Liste alle Karten, während in einer anderen getippt wird.
    rerender(<EditableQuestionCard question={mockQuestion} onQuestionChange={() => {}} />);
    await Promise.resolve();
    expect(measure).not.toHaveBeenCalled();

    fireEvent.change(screen.getByDisplayValue('Wien'), { target: { value: 'Salzburg' } });
    await waitFor(() => expect(measure).toHaveBeenCalled());
    expect(screen.getByDisplayValue('Salzburg')).toHaveStyle({ height: '40px' });
    measure.mockRestore();
  });

  it('misst die Textfelder aller Karten in einem Durchgang', async () => {
    // Jedes Lesen nach einem Schreiben zwingt den Browser, die ganze Seite neu zu berechnen.
    const heightsWhileMeasuring: string[][] = [];
    const readHeights = () => screen.getAllByRole('textbox').map((field) => field.style.height);
    const measure = vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockImplementation(() => {
      heightsWhileMeasuring.push(readHeights());
      return 40;
    });
    render(<>
      <EditableQuestionCard question={mockQuestion} />
      <EditableQuestionCard question={{ ...mockQuestion, id: 'q2' }} />
    </>);

    await waitFor(() => expect(readHeights()).toEqual(['40px', '40px', '40px', '40px']));
    expect(heightsWhileMeasuring).toEqual(Array(4).fill(['auto', 'auto', 'auto', 'auto']));
    measure.mockRestore();
  });

  it('misst die Textfelder neu, wenn eine Schrift nachgeladen wurde', async () => {
    const fonts = new EventTarget();
    Object.defineProperty(document, 'fonts', { value: fonts, configurable: true });
    const measure = vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockReturnValue(37);
    render(<EditableQuestionCard question={mockQuestion} onQuestionChange={() => {}} />);

    measure.mockReturnValue(61);
    fonts.dispatchEvent(new Event('loadingdone'));

    await waitFor(() => expect(screen.getByDisplayValue('Wien')).toHaveStyle({ height: '61px' }));
    measure.mockRestore();
    Reflect.deleteProperty(document, 'fonts');
  });

  it('sollte im readOnly-Modus keine Bearbeitung zulassen', () => {
    render(<EditableQuestionCard question={mockQuestion} readOnly={true} onQuestionChange={() => {}} />);
    const input = screen.getByDisplayValue('Wien');
    expect(input).toHaveAttribute('readOnly');
  });

  it('sollte leere Fragetexte weitergeben (Validierung erfolgt serverseitig)', () => {
    const mockOnChange = vi.fn();
    render(<EditableQuestionCard question={mockQuestion} onQuestionChange={mockOnChange} />);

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
      }}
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

describe('EditableQuestionCard – Begründung', () => {
  const question: GeneratedQuestion = {
    id: 'q2',
    question: 'Welche Sprache fragt Datenbanken ab?',
    type: 'SCQ',
    difficulty: 'easy',
    choices: ['SQL', 'CSS'],
    correct_index: 0,
    rationale: 'SQL ist eine Abfragesprache.',
  };

  it('zeigt die Begründung erst zusammen mit der richtigen Antwort', () => {
    const { rerender } = render(<EditableQuestionCard question={question} readOnly />);
    expect(screen.queryByLabelText('Begründung:')).not.toBeInTheDocument();

    rerender(<EditableQuestionCard question={question} readOnly showCorrectAnswer />);
    expect(screen.getByLabelText('Begründung:')).toHaveValue('SQL ist eine Abfragesprache.');
    expect(screen.getByLabelText('Begründung:')).toHaveAttribute('readOnly');
  });

  it('gibt geänderte und geleerte Begründungen weiter', () => {
    const onQuestionChange = vi.fn();
    render(<EditableQuestionCard question={question} onQuestionChange={onQuestionChange} />);

    fireEvent.change(screen.getByLabelText('Begründung:'), { target: { value: 'Neu' } });
    expect(onQuestionChange).toHaveBeenLastCalledWith(expect.objectContaining({ rationale: 'Neu' }));

    fireEvent.change(screen.getByLabelText('Begründung:'), { target: { value: '' } });
    expect(onQuestionChange).toHaveBeenLastCalledWith(expect.objectContaining({ rationale: '' }));
    expect(screen.getByLabelText('Begründung:')).toBeInTheDocument();
  });

  it.each([undefined, ''])('zeigt ohne Begründung (%j) keinen leeren Abschnitt', (rationale) => {
    render(<EditableQuestionCard question={{ ...question, rationale }} readOnly showCorrectAnswer />);
    expect(screen.queryByLabelText('Begründung:')).not.toBeInTheDocument();
  });
});

describe('Reihenfolge der Antworten ändern', () => {
  const question: GeneratedQuestion = {
    id: 'q1', question: 'Wer?', type: 'SCQ', difficulty: 'easy', choices: ['Yamchu', 'Tenshinhan'], correct_index: 1,
  };

  it('verschiebt eine Antwort mit den Pfeiltasten und behält den Fokus auf ihr', () => {
    const onQuestionChange = vi.fn();
    render(<EditableQuestionCard question={question} onQuestionChange={onQuestionChange} />);

    fireEvent.keyDown(screen.getByRole('button', { name: 'Antwort B verschieben' }), { key: 'ArrowUp' });

    expect(onQuestionChange).toHaveBeenLastCalledWith({ ...question, choices: ['Tenshinhan', 'Yamchu'], correct_index: 0 });
    expect(screen.getByRole('button', { name: 'Antwort A verschieben' })).toHaveFocus();

    onQuestionChange.mockClear();
    fireEvent.keyDown(screen.getByRole('button', { name: 'Antwort A verschieben' }), { key: 'ArrowUp' });
    expect(onQuestionChange).not.toHaveBeenCalled();
  });

  it.each([
    ['in der Leseansicht', <EditableQuestionCard question={question} readOnly />],
    ['bei Wahr/Falsch', <EditableQuestionCard question={{ ...question, type: 'TRUE_FALSE' }} onQuestionChange={vi.fn()} />],
  ])('bietet das Verschieben nicht an: %s', (_name, card) => {
    render(card);
    expect(screen.queryByRole('button', { name: /verschieben/ })).not.toBeInTheDocument();
  });
});

describe('EditableQuestionCard – Formeln', () => {
  const question: GeneratedQuestion = {
    id: 'q1',
    question: 'Wie ist $P(A \\mid B)$ definiert?',
    type: 'SCQ',
    difficulty: 'easy',
    choices: ['\\frac{P(A \\cap B)}{P(B)}', 'Gar nicht'],
    correct_index: 0,
  };

  it('setzt Formeln in Frage und Antworten', () => {
    const { container } = render(<EditableQuestionCard question={question} readOnly showCorrectAnswer />);

    expect(container.querySelectorAll('.katex')).toHaveLength(2);
    expect(screen.getAllByRole('textbox').map((field) => (field as HTMLTextAreaElement).value)).toEqual(['Gar nicht']);
  });

  it('zeigt beim Bearbeiten das LaTeX und darunter die gesetzte Formel, ohne den Fokus zu verlieren', () => {
    const { container } = render(
      <EditableQuestionCard question={{ ...question, question: 'Was ist' }} onQuestionChange={() => {}} />
    );
    expect(container.querySelectorAll('.question-formula-preview')).toHaveLength(1);
    const field = screen.getByLabelText('Fragetext');
    field.focus();

    fireEvent.change(field, { target: { value: 'Was ist $x^2$' } });

    expect(field).toHaveValue('Was ist $x^2$');
    expect(field).toHaveFocus();
    expect(container.querySelectorAll('.question-formula-preview .katex')).toHaveLength(2);
  });
});
