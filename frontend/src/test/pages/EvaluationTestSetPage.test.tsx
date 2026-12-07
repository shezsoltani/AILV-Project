import { act, render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { EvaluationTestSetPage } from '../../pages/evaluation/EvaluationTestSetPage';
import { ApiError } from '../../error-handling/AppErrors';
import {
  addItem,
  deleteItem,
  deleteTestSet,
  getTestSet,
  listRuns,
  startRun,
  updateItem,
  updateTestSet,
} from '../../services/evaluationApi';
import { cancelJob, getJobStatus } from '../../services/jobsApi';
import { getGenerationModels } from '../../services/generationModelsApi';
import type {
  EvaluationItem,
  EvaluationRun,
  EvaluationTestSetDetail,
} from '../../types/evaluation';
import type { JobStatusResponse } from '../../types/jobs';

vi.mock('../../services/evaluationApi', () => ({
  getTestSet: vi.fn(),
  listRuns: vi.fn(),
  addItem: vi.fn(),
  updateItem: vi.fn(),
  deleteItem: vi.fn(),
  deleteTestSet: vi.fn(),
  updateTestSet: vi.fn(),
  startRun: vi.fn(),
}));

vi.mock('../../services/jobsApi', () => ({
  getJobStatus: vi.fn(),
  cancelJob: vi.fn(),
}));

vi.mock('../../services/generationModelsApi', () => ({
  getGenerationModels: vi.fn(),
}));

const mockGetTestSet = vi.mocked(getTestSet);
const mockListRuns = vi.mocked(listRuns);
const mockAddItem = vi.mocked(addItem);
const mockUpdateItem = vi.mocked(updateItem);
const mockDeleteItem = vi.mocked(deleteItem);
const mockDeleteTestSet = vi.mocked(deleteTestSet);
const mockUpdateTestSet = vi.mocked(updateTestSet);
const mockStartRun = vi.mocked(startRun);
const mockGetJob = vi.mocked(getJobStatus);
const mockCancelJob = vi.mocked(cancelJob);
const mockModels = vi.mocked(getGenerationModels);

function item(position: number, overrides: Partial<EvaluationItem> = {}): EvaluationItem {
  return {
    id: `item-${position}`,
    test_set_id: 'ts1',
    position,
    question: `Frage ${position}?`,
    expected_answer: `Antwort ${position}.`,
    context: null,
    created_at: '2026-12-07T10:00:00Z',
    ...overrides,
  };
}

function testSet(items: EvaluationItem[]): EvaluationTestSetDetail {
  return {
    id: 'ts1',
    name: 'Grundlagen',
    language: 'de',
    description: 'Fragen zu Datenbanken',
    item_count: items.length,
    created_at: '2026-12-07T10:00:00Z',
    updated_at: null,
    items,
  };
}

function run(overrides: Partial<EvaluationRun> = {}): EvaluationRun {
  return {
    id: 'run-1',
    test_set_id: 'ts1',
    provider: 'ollama',
    model: 'qwen3:8b',
    status: 'completed',
    job_id: 'job-1',
    created_at: '2026-12-07T11:00:00Z',
    finished_at: '2026-12-07T11:00:20Z',
    item_count: 2,
    answered_count: 2,
    error_count: 0,
    scored_count: 2,
    matched_count: 1,
    average_score: 0.85,
    average_duration_ms: 1200,
    ...overrides,
  };
}

function job(overrides: Partial<JobStatusResponse> = {}): JobStatusResponse {
  return {
    job_id: 'job-new',
    job_type: 'evaluation',
    status: 'running',
    progress: 50,
    batch_current: 1,
    batch_total: 2,
    batch_retrying: false,
    stage_label: 'Frage 1 von 2 beantwortet',
    result_data: null,
    error_message: null,
    ...overrides,
  };
}

const TWO_ITEMS = [item(1, { context: 'Ein langer Kontext.' }), item(2)];

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/evaluation/test-sets/ts1']}>
      <Routes>
        <Route path="/evaluation" element={<p>Übersicht</p>} />
        <Route path="/evaluation/test-sets/:testSetId" element={<EvaluationTestSetPage />} />
      </Routes>
    </MemoryRouter>
  );
}

// Der Dialog enthält die eingegebenen Texte auch noch; erst nach dem Schließen in der Seite suchen.
async function waitForDialogClosed() {
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
}

async function renderLoaded(items = TWO_ITEMS, runs: EvaluationRun[] = []) {
  mockGetTestSet.mockResolvedValue(testSet(items));
  mockListRuns.mockResolvedValue(runs);
  renderPage();
  await screen.findByRole('heading', { level: 1, name: 'Grundlagen' });
}

beforeEach(() => {
  vi.clearAllMocks();
  mockModels.mockResolvedValue({
    models: [
      { provider: 'openai', model: 'gpt-4o-mini', available: true, reason: null },
      { provider: 'ollama', model: 'qwen3:8b', available: true, reason: null },
    ],
  });
});

afterEach(() => {
  vi.useRealTimers();
});

describe('EvaluationTestSetPage – Anzeige', () => {
  it('zeigt Kopf, Fragen-Tabelle mit Kontext und den Leerzustand der Testläufe', async () => {
    await renderLoaded();

    // Reihenfolge: Testlauf und bisherige Läufe vor der (oft langen) Fragenliste
    const headings = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent);
    expect(headings).toEqual(['Testlauf', 'Bisherige Testläufe0', 'Testfragen2']);

    expect(screen.getByText('Deutsch')).toBeInTheDocument();
    expect(screen.getByText('Fragen zu Datenbanken')).toBeInTheDocument();

    const table = within(screen.getByRole('region', { name: /^Testfragen/ })).getByRole('table');
    const rows = within(table).getAllByRole('row');
    expect(rows).toHaveLength(3); // Kopfzeile + 2 Fragen
    expect(within(rows[1]).getByText('Frage 1?')).toBeInTheDocument();
    expect(within(rows[1]).getByText('Antwort 1.')).toBeInTheDocument();
    expect(within(rows[1]).getByText('Anzeigen (19 Zeichen)')).toBeInTheDocument();
    expect(within(rows[2]).getByText('Kein Kontext')).toBeInTheDocument();

    expect(screen.getByText('Noch keine Testläufe')).toBeInTheDocument();
  });

  it('zeigt „nicht gefunden“ bei einem fremden oder gelöschten Test-Set', async () => {
    mockGetTestSet.mockRejectedValue(new ApiError('Test set not found', 404));
    renderPage();
    expect(await screen.findByText('Test-Set nicht gefunden')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Alle Test-Sets/ })).toHaveAttribute('href', '/evaluation');
  });

  it('zeigt die Liste der Testläufe mit Status und Anteil übereinstimmend', async () => {
    await renderLoaded(TWO_ITEMS, [
      run(),
      run({ id: 'run-2', status: 'failed', matched_count: 0, average_score: null, average_duration_ms: null }),
    ]);

    const table = within(screen.getByRole('region', { name: /^Bisherige Testläufe/ })).getByRole('table');
    const rows = within(table).getAllByRole('row');
    expect(within(rows[1]).getByText('Ollama · qwen3:8b')).toBeInTheDocument();
    expect(within(rows[1]).getByText('Abgeschlossen')).toBeInTheDocument();
    expect(within(rows[1]).getByText('1 von 2 (50 %)')).toBeInTheDocument();
    expect(within(rows[1]).getByText('0,85')).toBeInTheDocument();
    expect(within(rows[1]).getByText('1,2 s')).toBeInTheDocument();
    expect(within(rows[1]).getByRole('link', { name: /Ergebnisse/ })).toHaveAttribute(
      'href',
      '/evaluation/runs/run-1'
    );
    expect(within(rows[2]).getByText('Abgebrochen')).toBeInTheDocument();
  });
});

describe('EvaluationTestSetPage – Testfragen', () => {
  it('fängt leere Felder beim Hinzufügen ab, ohne das Backend aufzurufen', async () => {
    await renderLoaded();
    fireEvent.click(screen.getByRole('button', { name: 'Frage hinzufügen' }));
    const dialog = await screen.findByRole('dialog');

    fireEvent.change(within(dialog).getByLabelText('Frage *'), { target: { value: '   ' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Frage hinzufügen' }));

    expect(within(dialog).getByText('Bitte geben Sie eine Frage ein.')).toBeInTheDocument();
    expect(within(dialog).getByText('Bitte geben Sie die erwartete Antwort ein.')).toBeInTheDocument();
    expect(mockAddItem).not.toHaveBeenCalled();
  });

  it('fängt zu langen Kontext ab', async () => {
    await renderLoaded();
    fireEvent.click(screen.getByRole('button', { name: 'Frage hinzufügen' }));
    const dialog = await screen.findByRole('dialog');

    fireEvent.change(within(dialog).getByLabelText('Frage *'), { target: { value: 'F' } });
    fireEvent.change(within(dialog).getByLabelText('Erwartete Antwort *'), { target: { value: 'A' } });
    fireEvent.change(within(dialog).getByLabelText('Kontext (optional)'), {
      target: { value: 'x'.repeat(5001) },
    });
    expect(within(dialog).getByText('5.001 / 5.000')).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Frage hinzufügen' }));

    expect(within(dialog).getByRole('alert')).toHaveTextContent('höchstens 5.000 Zeichen');
    expect(mockAddItem).not.toHaveBeenCalled();
  });

  it('fügt eine Frage hinzu und zeigt sie in der Tabelle', async () => {
    await renderLoaded();
    mockAddItem.mockResolvedValue(item(3, { question: 'Neue Frage?', expected_answer: 'Neu.' }));

    fireEvent.click(screen.getByRole('button', { name: 'Frage hinzufügen' }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.change(within(dialog).getByLabelText('Frage *'), { target: { value: ' Neue Frage? ' } });
    fireEvent.change(within(dialog).getByLabelText('Erwartete Antwort *'), { target: { value: 'Neu.' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Frage hinzufügen' }));

    await waitForDialogClosed();
    expect(screen.getByText('Neue Frage?')).toBeInTheDocument();
    expect(mockAddItem).toHaveBeenCalledWith('ts1', {
      question: 'Neue Frage?',
      expected_answer: 'Neu.',
      context: null,
    });
    expect(screen.getByText('3 Fragen')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Frage 3 wurde hinzugefügt.');
  });

  it('bearbeitet eine Frage mit den vorhandenen Werten', async () => {
    await renderLoaded();
    mockUpdateItem.mockResolvedValue(item(1, { question: 'Geändert?', context: null }));

    fireEvent.click(screen.getByRole('button', { name: 'Frage 1 bearbeiten' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('heading', { name: 'Frage 1 bearbeiten' })).toBeInTheDocument();
    expect(within(dialog).getByLabelText('Kontext (optional)')).toHaveValue('Ein langer Kontext.');

    fireEvent.change(within(dialog).getByLabelText('Frage *'), { target: { value: 'Geändert?' } });
    fireEvent.change(within(dialog).getByLabelText('Kontext (optional)'), { target: { value: '' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Speichern' }));

    await waitForDialogClosed();
    expect(screen.getByText('Geändert?')).toBeInTheDocument();
    expect(screen.queryByText('Frage 1?')).not.toBeInTheDocument();
    expect(mockUpdateItem).toHaveBeenCalledWith('item-1', {
      question: 'Geändert?',
      expected_answer: 'Antwort 1.',
      context: null,
    });
  });

  it('löscht eine Frage nach Bestätigung und lädt die neue Reihenfolge', async () => {
    await renderLoaded();
    mockDeleteItem.mockResolvedValue({ success: true, item_id: 'item-1', test_set_id: 'ts1' });
    mockGetTestSet.mockResolvedValue(testSet([item(1, { id: 'item-2', question: 'Frage 2?' })]));

    fireEvent.click(screen.getByRole('button', { name: 'Frage 1 löschen' }));
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('Ergebnisse in früheren Testläufen werden ebenfalls gelöscht');
    fireEvent.click(within(dialog).getByRole('button', { name: 'Löschen' }));

    await waitFor(() => expect(screen.queryByText('Frage 1?')).not.toBeInTheDocument());
    expect(mockDeleteItem).toHaveBeenCalledWith('item-1');
    expect(screen.getByText('1 Frage')).toBeInTheDocument();
  });

  it('zeigt den Leerzustand und sperrt den Start ohne Fragen', async () => {
    await renderLoaded([]);
    expect(screen.getByText('Noch keine Fragen')).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Testlauf starten/ })).toBeDisabled()
    );
    expect(screen.getByText('Fügen Sie zuerst mindestens eine Frage hinzu.')).toBeInTheDocument();
  });
});

describe('EvaluationTestSetPage – Test-Set bearbeiten und löschen', () => {
  it('ändert Sprache und Beschreibung im Dialog', async () => {
    await renderLoaded();
    mockUpdateTestSet.mockResolvedValue({ ...testSet(TWO_ITEMS), language: 'en', description: null });

    fireEvent.click(screen.getByRole('button', { name: 'Bearbeiten' }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.change(within(dialog).getByLabelText('Sprache der Fragen'), { target: { value: 'en' } });
    fireEvent.change(within(dialog).getByLabelText('Beschreibung (optional)'), { target: { value: ' ' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Speichern' }));

    await waitForDialogClosed();
    expect(screen.getByText('Englisch')).toBeInTheDocument();
    expect(screen.queryByText('Fragen zu Datenbanken')).not.toBeInTheDocument();
    expect(mockUpdateTestSet).toHaveBeenCalledWith('ts1', {
      name: 'Grundlagen',
      language: 'en',
      description: null,
    });
  });

  it('löscht das Test-Set nach Bestätigung und geht zur Übersicht', async () => {
    await renderLoaded(TWO_ITEMS, [run()]);
    mockDeleteTestSet.mockResolvedValue({
      success: true,
      test_set_id: 'ts1',
      removed_items: 2,
      removed_runs: 1,
    });

    fireEvent.click(screen.getByRole('button', { name: 'Löschen' }));
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('2 Fragen und 1 Testlauf mit allen Ergebnissen');
    fireEvent.click(within(dialog).getByRole('button', { name: 'Löschen' }));

    expect(await screen.findByText('Übersicht')).toBeInTheDocument();
  });
});

describe('EvaluationTestSetPage – Testlauf', () => {
  async function selectOllamaAndStart() {
    await waitFor(() => expect(screen.getByLabelText('KI-Anbieter')).not.toBeDisabled());
    fireEvent.change(screen.getByLabelText('KI-Anbieter'), { target: { value: 'ollama' } });
    fireEvent.click(screen.getByRole('button', { name: /Testlauf starten/ }));
  }

  it('startet mit der gewählten KI, zeigt den Fortschritt und meldet das Ende', async () => {
    await renderLoaded();
    mockStartRun.mockResolvedValue({
      run_id: 'run-new',
      job_id: 'job-new',
      status: 'pending',
      provider: 'ollama',
      model: 'qwen3:8b',
      item_count: 2,
    });
    mockGetJob.mockResolvedValueOnce(job());
    mockGetJob.mockResolvedValueOnce(
      job({ status: 'completed', progress: 100, batch_current: 2, stage_label: 'Testlauf abgeschlossen' })
    );

    vi.useFakeTimers({ shouldAdvanceTime: true });
    await selectOllamaAndStart();

    expect(await screen.findByText('Frage 1 von 2 beantwortet')).toBeInTheDocument();
    expect(mockStartRun).toHaveBeenCalledWith('ts1', { provider: 'ollama', model: 'qwen3:8b' });
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '50');
    expect(screen.getByText('Ollama · qwen3:8b · 1 von 2 Fragen')).toBeInTheDocument();
    // Während des Laufs keine KI-Auswahl und kein zweiter Start
    expect(screen.queryByRole('button', { name: /Testlauf starten/ })).not.toBeInTheDocument();

    mockListRuns.mockResolvedValue([run({ id: 'run-new', job_id: 'job-new' })]);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2100);
    });

    expect(await screen.findByText('Der Testlauf ist abgeschlossen.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ergebnisse ansehen' })).toHaveAttribute(
      'href',
      '/evaluation/runs/run-new'
    );
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Testlauf starten/ })).toBeInTheDocument();
    expect(mockGetJob).toHaveBeenCalledTimes(2);
  });

  it('bricht einen laufenden Test nach Bestätigung ab', async () => {
    await renderLoaded();
    mockStartRun.mockResolvedValue({
      run_id: 'run-new',
      job_id: 'job-new',
      status: 'pending',
      provider: 'openai',
      model: 'gpt-4o-mini',
      item_count: 2,
    });
    mockGetJob.mockResolvedValue(job());
    mockCancelJob.mockResolvedValue(
      job({ status: 'failed', error_message: 'Generierung wurde vom Nutzer abgebrochen.' })
    );

    await waitFor(() => expect(screen.getByLabelText('KI-Anbieter')).not.toBeDisabled());
    fireEvent.click(screen.getByRole('button', { name: /Testlauf starten/ }));
    await screen.findByRole('progressbar');

    fireEvent.click(screen.getByRole('button', { name: 'Testlauf abbrechen' }));
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('Bereits beantwortete Fragen bleiben gespeichert');
    fireEvent.click(within(dialog).getByRole('button', { name: 'Testlauf abbrechen' }));

    expect(
      await screen.findByText(/Der Testlauf wurde abgebrochen\. Bereits beantwortete Fragen/)
    ).toBeInTheDocument();
    expect(mockCancelJob).toHaveBeenCalledWith('job-new');
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
  });

  it('zeigt den deutschen Fehlertext des Backends, wenn der Start abgelehnt wird', async () => {
    await renderLoaded();
    mockStartRun.mockRejectedValue(
      new ApiError('Für OpenAI ist auf diesem Server kein API-Key hinterlegt.', 422)
    );

    await waitFor(() => expect(screen.getByLabelText('KI-Anbieter')).not.toBeDisabled());
    fireEvent.click(screen.getByRole('button', { name: /Testlauf starten/ }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Für OpenAI ist auf diesem Server kein API-Key hinterlegt.'
    );
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
  });

  it('übernimmt nach dem Neuladen einen noch laufenden Testlauf', async () => {
    mockGetJob.mockResolvedValue(job({ job_id: 'job-1', batch_current: 1, stage_label: 'Frage 1 von 2 beantwortet' }));
    await renderLoaded(TWO_ITEMS, [run({ status: 'running', job_id: 'job-1' })]);

    expect(await screen.findByRole('progressbar')).toBeInTheDocument();
    expect(mockGetJob).toHaveBeenCalledWith('job-1');
    expect(screen.queryByRole('button', { name: /Testlauf starten/ })).not.toBeInTheDocument();
  });

  it('meldet, wenn der Fortschritt mehrmals nicht abgerufen werden kann', async () => {
    mockGetJob.mockRejectedValue(new Error('offline'));
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await renderLoaded(TWO_ITEMS, [run({ status: 'running', job_id: 'job-1' })]);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(4500);
    });

    expect(await screen.findByText(/Der Fortschritt konnte nicht abgerufen werden/)).toBeInTheDocument();
    expect(mockGetJob).toHaveBeenCalledTimes(3);
    expect(screen.getByRole('button', { name: 'Erneut abfragen' })).toBeInTheDocument();
  });
});
