import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ArchiveQuestionDetailView } from '../../pages/questions/ArchiveQuestionDetailView';
import { JobContextProvider, type ActiveJob } from '../../context/JobContext';
import type { Course } from '../../types/courses';
import type { GeneratedQuestion } from '../../types/generatedQuestion';

let mockActiveJob: ActiveJob | null = null;
vi.mock('../../context/JobContext', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../context/JobContext')>();
  return {
    ...actual,
    useJobContext: () => ({ activeJob: mockActiveJob, addJob: vi.fn(), dismissJob: vi.fn() }),
  };
});

const getParamsMock = vi.fn().mockResolvedValue({
  request_id: 'request-1',
  topic: 'Lineare Algebra',
  language: 'de',
  count: 10,
  types: ['SCQ'],
  difficulty_distribution: { easy: 1, medium: 0, hard: 0 },
  has_context: false,
  has_upload_context: false,
  course_ids: [],
});

vi.mock('../../services/questionsApi', () => ({
  getCollectionExtensionParameters: (...args: unknown[]) => getParamsMock(...args),
  startCollectionExtension: vi.fn(),
  getArchiveDrafts: vi.fn().mockResolvedValue({ request_id: 'request-1', drafts: [] }),
  acceptArchiveDrafts: vi.fn(),
  discardArchiveDrafts: vi.fn(),
}));

const COURSES: Course[] = [
  { id: 'course-a', name: 'Mathematik 1', created_at: '2026-11-01T10:00:00Z', question_count: 1 },
  { id: 'course-b', name: 'Software Engineering', created_at: '2026-11-01T10:00:00Z', question_count: 1 },
];

const QUESTION: GeneratedQuestion = {
  id: 'question-1',
  question: 'Was ist eine Matrix?',
  type: 'SCQ',
  difficulty: 'easy',
  choices: ['Eine Tabelle', 'Ein Text'],
  correct_index: 0,
  course_ids: ['course-a'],
};

const renderDetail = (
  onSaveQuestionCourses = vi.fn().mockResolvedValue(undefined),
  question: GeneratedQuestion = QUESTION,
) => render(
  <JobContextProvider>
  <ArchiveQuestionDetailView
    selectedRequestId="request-1"
    selectedTopic="Lineare Algebra"
    archivedQuestions={[question]}
    isLoadingQuestions={false}
    questionsError={null}
    saveError={null}
    deleteError={null}
    assignmentNotice={null}
    courses={COURSES}
    onSaveQuestionCourses={onSaveQuestionCourses}
    saveSuccess={false}
    isEditMode={false}
    editableQuestions={[]}
    isSaving={false}
    isDeleting={false}
    onBackToList={vi.fn()}
    onStartEdit={vi.fn()}
    onArchivedQuestionChange={vi.fn()}
    onCancelEdit={vi.fn()}
    onSaveArchivedQuestions={vi.fn()}
    onRequestDelete={vi.fn()}
  />
  </JobContextProvider>
);

describe('Archivfrage: LV-Zuordnung ändern', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockActiveJob = null;
  });

  it('zeigt vorhandene Zuordnungen als LV-Namen an', () => {
    renderDetail();
    expect(screen.getByText('Mathematik 1')).toBeInTheDocument();
    expect(screen.getByText('Zugeordnet:')).toBeInTheDocument();
  });

  it('fügt eine weitere LV hinzu und speichert die vollständige ID-Liste', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    renderDetail(save);

    fireEvent.click(screen.getByRole('button', { name: 'LV-Zuordnung ändern' }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Software Engineering' }));
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));

    await waitFor(() => expect(save).toHaveBeenCalledWith('question-1', ['course-a', 'course-b']));
    expect(screen.queryByRole('checkbox', { name: 'Software Engineering' })).not.toBeInTheDocument();
  });

  it('entfernt alle Zuordnungen mit einer leeren Liste', async () => {
    const save = vi.fn().mockResolvedValue(undefined);
    renderDetail(save);

    fireEvent.click(screen.getByRole('button', { name: 'LV-Zuordnung ändern' }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Mathematik 1' }));
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));

    await waitFor(() => expect(save).toHaveBeenCalledWith('question-1', []));
  });

  it('verwirft Änderungen beim Abbrechen', () => {
    const save = vi.fn();
    renderDetail(save);

    fireEvent.click(screen.getByRole('button', { name: 'LV-Zuordnung ändern' }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Software Engineering' }));
    fireEvent.click(screen.getByRole('button', { name: 'Abbrechen' }));

    expect(save).not.toHaveBeenCalled();
    expect(screen.getByText('Zugeordnet:').parentElement).toHaveTextContent('Mathematik 1');
    expect(screen.getByText('Zugeordnet:').parentElement).not.toHaveTextContent('Software Engineering');
  });

  it('zeigt bei fehlgeschlagenem Speichern einen Fehler und behält die bisherige Zuordnung', async () => {
    const save = vi.fn().mockRejectedValue(new Error('Course not found'));
    renderDetail(save);

    fireEvent.click(screen.getByRole('button', { name: 'LV-Zuordnung ändern' }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Software Engineering' }));
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Eine ausgewählte LV wurde gelöscht oder gehört nicht zu Ihrem Konto');
    expect(screen.getByText('Zugeordnet:').parentElement).toHaveTextContent('Mathematik 1');
    expect(screen.getByRole('checkbox', { name: 'Software Engineering' })).toBeInTheDocument();
  });
});

describe('Archivfrage: Fact-Check-Ergebnis', () => {
  it('zeigt den Status und aufklappbare Belege in der Archiv-Detailansicht', () => {
    renderDetail(undefined, {
      ...QUESTION,
      fact_check: { status: 'supported', evidence: ['Wörtliches Archivzitat.'], note: 'Belegt durch die Unterlagen.' },
    });

    expect(screen.getByText('Belegt')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Belege und Hinweis anzeigen'));
    expect(screen.getByText('Wörtliches Archivzitat.')).toBeInTheDocument();
    expect(screen.getByText('Belegt durch die Unterlagen.')).toBeInTheDocument();
  });
});

describe('Archivfrage: Weitere Fragen generieren', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockActiveJob = null;
  });

  it('öffnet den Dialog über den Button "Weitere Fragen generieren"', async () => {
    renderDetail();

    const button = screen.getByRole('button', { name: 'Weitere Fragen generieren' });
    expect(button).toBeEnabled();

    fireEvent.click(button);

    expect(await screen.findByRole('dialog')).toBeInTheDocument();
    expect(await screen.findByText(/Thema: Lineare Algebra/)).toBeInTheDocument();
  });

  it.each(['pending', 'running'] as const)(
    'sperrt den Button, solange ein Job aktiv ist (%s)',
    (status) => {
      mockActiveJob = {
        jobId: 'job-1',
        jobType: 'extend_questions',
        status,
        progress: 25,
        batchCurrent: 1,
        batchTotal: 2,
        batchRetrying: false,
        stageLabel: null,
        resultData: null,
        errorMessage: null,
      };
      renderDetail();

      expect(screen.getByRole('button', { name: 'Weitere Fragen generieren' })).toBeDisabled();
    },
  );
});
