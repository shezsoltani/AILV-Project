import { act, render, screen, fireEvent, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { EvaluationRunPage, RUN_REFRESH_INTERVAL_MS } from '../../pages/evaluation/EvaluationRunPage';
import { ApiError } from '../../error-handling/AppErrors';
import { getRun } from '../../services/evaluationApi';
import { getJobStatus } from '../../services/jobsApi';
import type { EvaluationResult, EvaluationRunDetail } from '../../types/evaluation';

vi.mock('../../services/evaluationApi', () => ({
  getRun: vi.fn(),
}));

vi.mock('../../services/jobsApi', () => ({
  getJobStatus: vi.fn(),
}));

const mockGetRun = vi.mocked(getRun);
const mockGetJob = vi.mocked(getJobStatus);

function result(position: number, overrides: Partial<EvaluationResult> = {}): EvaluationResult {
  return {
    id: `res-${position}`,
    item_id: `item-${position}`,
    position,
    question: `Frage ${position}?`,
    expected_answer: `Erwartet ${position}.`,
    answer: `Antwort ${position}.`,
    score: 0.93,
    matched: true,
    duration_ms: 1071,
    error: null,
    ...overrides,
  };
}

const RESULTS = [
  result(1),
  result(2, { score: 0.7781, matched: false, duration_ms: 532 }),
  result(3, {
    score: null,
    matched: false,
    error: 'Bewertung nicht möglich: Embedding-Modell nicht erreichbar.',
  }),
  result(4, { answer: null, score: null, matched: false, duration_ms: null, error: 'KI-Dienst antwortet nicht.' }),
];

function runDetail(overrides: Partial<EvaluationRunDetail> = {}): EvaluationRunDetail {
  return {
    id: 'run-1',
    test_set_id: 'ts1',
    provider: 'ollama',
    model: 'qwen3:8b',
    status: 'completed',
    job_id: 'job-1',
    created_at: '2026-12-07T11:00:00Z',
    finished_at: '2026-12-07T11:00:20Z',
    item_count: 4,
    answered_count: 3,
    error_count: 1,
    scored_count: 2,
    matched_count: 1,
    average_score: 0.8541,
    average_duration_ms: 801,
    test_set_name: 'Grundlagen',
    match_threshold: 0.8,
    embedding_model: 'nomic-embed-text',
    results: RESULTS,
    ...overrides,
  };
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/evaluation/runs/run-1']}>
      <Routes>
        <Route path="/evaluation/runs/:runId" element={<EvaluationRunPage />} />
      </Routes>
    </MemoryRouter>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('EvaluationRunPage', () => {
  it('zeigt Kopf, Zusammenfassung und den Weg zurück zum Test-Set', async () => {
    mockGetRun.mockResolvedValue(runDetail());
    renderPage();

    expect(await screen.findByRole('heading', { level: 1, name: 'Grundlagen' })).toBeInTheDocument();
    expect(screen.getByText('Abgeschlossen')).toBeInTheDocument();
    expect(screen.getByText('Ollama · qwen3:8b')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Zurück zu „Grundlagen“/ })).toHaveAttribute(
      'href',
      '/evaluation/test-sets/ts1'
    );

    const summary = screen.getByRole('region', { name: 'Zusammenfassung' });
    expect(within(summary).getByText('1 von 4')).toBeInTheDocument();
    expect(within(summary).getByText('25 %')).toBeInTheDocument();
    expect(within(summary).getByText('0,85')).toBeInTheDocument();
    expect(within(summary).getByText('Schwellwert 0,80')).toBeInTheDocument();
    expect(within(summary).getByText('801 ms')).toBeInTheDocument();
    expect(within(summary).getByText('3 von 4')).toBeInTheDocument();
    expect(within(summary).getByText('1 ohne Antwort')).toBeInTheDocument();

    // Hinweis auf die Grenze des Scores
    expect(screen.getByText(/Der Score misst Ähnlichkeit, nicht Richtigkeit/)).toBeInTheDocument();
    expect(screen.getByText('nomic-embed-text')).toBeInTheDocument();
  });

  it('zeigt pro Frage Antwort, Score, Übereinstimmung und Dauer, fehlende Werte mit Grund', async () => {
    mockGetRun.mockResolvedValue(runDetail());
    renderPage();

    const table = await screen.findByRole('table');
    const rows = within(table).getAllByRole('row');
    expect(rows).toHaveLength(5);

    expect(within(rows[1]).getByText('Antwort 1.')).toBeInTheDocument();
    expect(within(rows[1]).getByText('0,93')).toBeInTheDocument();
    expect(within(rows[1]).getByText('Ja')).toBeInTheDocument();
    expect(within(rows[1]).getByText('1,1 s')).toBeInTheDocument();

    expect(within(rows[2]).getByText('0,78')).toBeInTheDocument();
    expect(within(rows[2]).getByText('Nein')).toBeInTheDocument();
    expect(within(rows[2]).getByText('532 ms')).toBeInTheDocument();

    // Antwort da, aber kein Score: Grund unter „Kein Score“
    expect(within(rows[3]).getByText('Kein Score')).toBeInTheDocument();
    expect(
      within(rows[3]).getByText('Bewertung nicht möglich: Embedding-Modell nicht erreichbar.')
    ).toBeInTheDocument();
    expect(within(rows[3]).getByText('Nicht bewertet')).toBeInTheDocument();

    // Keine Antwort: Grund unter „Keine Antwort“, nicht doppelt beim Score
    expect(within(rows[4]).getByText('Keine Antwort')).toBeInTheDocument();
    expect(within(rows[4]).getAllByText('KI-Dienst antwortet nicht.')).toHaveLength(1);
    expect(within(rows[4]).getByText('–')).toBeInTheDocument();
  });

  it('filtert auf nicht übereinstimmende Antworten', async () => {
    mockGetRun.mockResolvedValue(runDetail());
    renderPage();
    await screen.findByRole('table');

    fireEvent.click(screen.getByRole('button', { name: 'Nicht übereinstimmend (3)' }));
    const rows = within(screen.getByRole('table')).getAllByRole('row');
    expect(rows).toHaveLength(4);
    expect(screen.queryByText('Antwort 1.')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Nicht übereinstimmend (3)' })).toHaveAttribute(
      'aria-pressed',
      'true'
    );

    fireEvent.click(screen.getByRole('button', { name: 'Alle (4)' }));
    expect(screen.getByText('Antwort 1.')).toBeInTheDocument();
  });

  it('zeigt bei einem abgebrochenen Lauf den Grund und die fehlenden Fragen', async () => {
    mockGetRun.mockResolvedValue(
      runDetail({
        status: 'failed',
        item_count: 6,
        results: RESULTS.slice(0, 2),
        answered_count: 2,
        error_count: 0,
      })
    );
    mockGetJob.mockResolvedValue({
      job_id: 'job-1',
      job_type: 'evaluation',
      status: 'failed',
      progress: 33,
      batch_current: 2,
      batch_total: 6,
      batch_retrying: false,
      stage_label: null,
      result_data: null,
      error_message: 'Generierung wurde vom Nutzer abgebrochen.',
    });
    renderPage();

    expect(await screen.findByText(/Der Testlauf wurde abgebrochen\./)).toBeInTheDocument();
    expect(mockGetJob).toHaveBeenCalledWith('job-1');
    expect(screen.getByText('4 Fragen wurden in diesem Lauf nicht beantwortet.')).toBeInTheDocument();
  });

  it('aktualisiert einen laufenden Testlauf automatisch', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    mockGetRun.mockResolvedValueOnce(
      runDetail({ status: 'running', finished_at: null, results: [], answered_count: 0 })
    );
    mockGetRun.mockResolvedValueOnce(runDetail());
    renderPage();

    expect(await screen.findByText(/Der Testlauf läuft noch: 0 von 4 Fragen beantwortet/)).toBeInTheDocument();
    expect(screen.getByText('Noch keine Ergebnisse')).toBeInTheDocument();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(RUN_REFRESH_INTERVAL_MS + 100);
    });

    expect(await screen.findByText('Abgeschlossen')).toBeInTheDocument();
    expect(screen.queryByText(/Der Testlauf läuft noch/)).not.toBeInTheDocument();
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(mockGetRun).toHaveBeenCalledTimes(2);
  });

  it('zeigt „nicht gefunden“, wenn es den Lauf nicht gibt', async () => {
    mockGetRun.mockRejectedValue(new ApiError('Run not found', 404));
    renderPage();
    expect(await screen.findByText('Testlauf nicht gefunden')).toBeInTheDocument();
  });
});
