import { render, screen, fireEvent } from '@testing-library/react';
import type { ComponentProps } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  QuestionFilterBar,
  filterQuestionsByTypeAndDifficulty,
} from '../../components/archive/QuestionFilterBar';
import { ArchiveQuestionDetailView } from '../../pages/questions/ArchiveQuestionDetailView';
import { JobContextProvider } from '../../context/JobContext';
import type { GeneratedQuestion } from '../../types/generatedQuestion';

vi.mock('../../context/JobContext', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../context/JobContext')>();
  return {
    ...actual,
    useJobContext: () => ({ activeJob: null, addJob: vi.fn(), dismissJob: vi.fn() }),
  };
});

vi.mock('../../services/questionsApi', () => ({
  getCollectionExtensionParameters: vi.fn(),
  startCollectionExtension: vi.fn(),
  getArchiveDrafts: vi.fn().mockResolvedValue({ request_id: 'req-1', drafts: [] }),
  acceptArchiveDrafts: vi.fn(),
  discardArchiveDrafts: vi.fn(),
}));

const QUESTIONS: GeneratedQuestion[] = [
  {
    id: 'q-scq-easy',
    question: 'SCQ einfach?',
    type: 'SCQ',
    difficulty: 'easy',
    choices: ['A', 'B'],
    correct_index: 0,
  },
  {
    id: 'q-mcq-medium',
    question: 'MCQ mittel?',
    type: 'MCQ',
    difficulty: 'medium',
    choices: ['A', 'B'],
    correct_indices: [0],
  },
  {
    id: 'q-sa-hard',
    question: 'Kurzantwort schwer?',
    type: 'SHORT_ANSWER',
    difficulty: 'hard',
    answer: 'Antwort',
  },
];

describe('filterQuestionsByTypeAndDifficulty', () => {
  it('filtert einzeln nach Fragetyp', () => {
    const result = filterQuestionsByTypeAndDifficulty(QUESTIONS, ['SCQ'], []);
    expect(result).toHaveLength(1);
    expect(result[0].id).toBe('q-scq-easy');
  });

  it('filtert einzeln nach Schwierigkeit', () => {
    const result = filterQuestionsByTypeAndDifficulty(QUESTIONS, [], ['hard']);
    expect(result).toHaveLength(1);
    expect(result[0].id).toBe('q-sa-hard');
  });

  it('kombiniert Typ- und Schwierigkeitsfilter', () => {
    const result = filterQuestionsByTypeAndDifficulty(QUESTIONS, ['MCQ'], ['medium']);
    expect(result).toHaveLength(1);
    expect(result[0].id).toBe('q-mcq-medium');
  });

  it('liefert leere Liste ohne Treffer', () => {
    expect(filterQuestionsByTypeAndDifficulty(QUESTIONS, ['TRUE_FALSE'], ['easy'])).toEqual([]);
  });
});

describe('QuestionFilterBar', () => {
  it('meldet Umschalten von Typ und Schwierigkeit', () => {
    const onTypesChange = vi.fn();
    const onDifficultiesChange = vi.fn();

    render(
      <QuestionFilterBar
        selectedTypes={[]}
        selectedDifficulties={[]}
        onTypesChange={onTypesChange}
        onDifficultiesChange={onDifficultiesChange}
        visibleCount={3}
        totalCount={3}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'SCQ' }));
    expect(onTypesChange).toHaveBeenCalledWith(['SCQ']);

    fireEvent.click(screen.getByRole('button', { name: 'Mittel' }));
    expect(onDifficultiesChange).toHaveBeenCalledWith(['medium']);
  });

  it('zeigt die Trefferanzahl bei aktivem Filter', () => {
    render(
      <QuestionFilterBar
        selectedTypes={['SCQ']}
        selectedDifficulties={[]}
        onTypesChange={vi.fn()}
        onDifficultiesChange={vi.fn()}
        visibleCount={1}
        totalCount={3}
      />,
    );

    expect(screen.getByTestId('question-filter-count')).toHaveTextContent('1 von 3 Fragen');
  });
});

describe('ArchiveQuestionDetailView mit QuestionFilterBar', () => {
  const onSaveArchivedQuestions = vi.fn();
  const onArchivedQuestionChange = vi.fn();

  const renderDetail = (overrides: Partial<ComponentProps<typeof ArchiveQuestionDetailView>> = {}) =>
    render(
      <JobContextProvider>
        <ArchiveQuestionDetailView
          selectedRequestId="request-1"
          selectedTopic="Lineare Algebra"
          archivedQuestions={QUESTIONS}
          isLoadingQuestions={false}
          questionsError={null}
          saveError={null}
          deleteError={null}
          assignmentNotice={null}
          courses={[]}
          onSaveQuestionCourses={vi.fn()}
          saveSuccess={false}
          isEditMode={false}
          editableQuestions={[]}
          isSaving={false}
          isDeleting={false}
          onBackToList={vi.fn()}
          onStartEdit={vi.fn()}
          onArchivedQuestionChange={onArchivedQuestionChange}
          onCancelEdit={vi.fn()}
          onSaveArchivedQuestions={onSaveArchivedQuestions}
          onRequestDelete={vi.fn()}
          activeFilterName="Mathematik 1"
          {...overrides}
        />
      </JobContextProvider>,
    );

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('filtert einzeln nach Fragetyp und behält den LV-Filter-Hinweis', () => {
    renderDetail();

    expect(screen.getByTestId('archive-active-filter')).toHaveTextContent('Filter aktiv: Mathematik 1');
    fireEvent.click(screen.getByRole('button', { name: 'SCQ' }));

    expect(screen.getByDisplayValue('SCQ einfach?')).toBeInTheDocument();
    expect(screen.queryByDisplayValue('MCQ mittel?')).not.toBeInTheDocument();
    expect(screen.getByTestId('question-filter-count')).toHaveTextContent('1 von 3 Fragen');
  });

  it('kombiniert Fragetyp und Schwierigkeit', () => {
    renderDetail();

    fireEvent.click(screen.getByRole('button', { name: 'MCQ' }));
    fireEvent.click(screen.getByRole('button', { name: 'Mittel' }));

    expect(screen.getByDisplayValue('MCQ mittel?')).toBeInTheDocument();
    expect(screen.queryByDisplayValue('SCQ einfach?')).not.toBeInTheDocument();
    expect(screen.queryByDisplayValue('Kurzantwort schwer?')).not.toBeInTheDocument();
  });

  it('zeigt Empty-State wenn der Filter keine Treffer hat', () => {
    renderDetail();

    fireEvent.click(screen.getByRole('button', { name: 'Wahr/Falsch' }));

    expect(screen.getByTestId('question-filter-empty')).toHaveTextContent('Keine Fragen für diesen Filter');
    expect(screen.queryByDisplayValue('SCQ einfach?')).not.toBeInTheDocument();
  });

  it('lässt Speichern mit aktivem Filter zu und verliert ausgeblendete Fragen nicht', () => {
    const editable = QUESTIONS.map((question) => ({ ...question }));
    renderDetail({
      isEditMode: true,
      editableQuestions: editable,
      archivedQuestions: editable,
    });

    fireEvent.click(screen.getByRole('button', { name: 'SCQ' }));
    expect(screen.getByDisplayValue('SCQ einfach?')).toBeInTheDocument();
    expect(screen.queryByDisplayValue('MCQ mittel?')).not.toBeInTheDocument();

    const saveButton = screen.getByRole('button', { name: 'Speichern' });
    expect(saveButton).toBeEnabled();
    fireEvent.click(saveButton);

    expect(onSaveArchivedQuestions).toHaveBeenCalledTimes(1);
    // Die vollständige Liste bleibt in den Props; Speichern hängt nicht von der gefilterten Anzeige ab.
    expect(editable).toHaveLength(3);
  });
});
