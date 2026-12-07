import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { EvaluationPage } from '../../pages/evaluation/EvaluationPage';
import { ApiError, NetworkError } from '../../error-handling/AppErrors';
import {
  createTestSet,
  deleteTestSet,
  importTestSet,
  listTestSets,
  updateTestSet,
} from '../../services/evaluationApi';
import type { EvaluationTestSet, EvaluationTestSetDetail } from '../../types/evaluation';

vi.mock('../../services/evaluationApi', () => ({
  listTestSets: vi.fn(),
  createTestSet: vi.fn(),
  importTestSet: vi.fn(),
  updateTestSet: vi.fn(),
  deleteTestSet: vi.fn(),
}));

const mockList = vi.mocked(listTestSets);
const mockCreate = vi.mocked(createTestSet);
const mockImport = vi.mocked(importTestSet);
const mockUpdate = vi.mocked(updateTestSet);
const mockDelete = vi.mocked(deleteTestSet);

function testSet(id: string, name: string, itemCount = 0, language: 'de' | 'en' = 'de'): EvaluationTestSet {
  return {
    id,
    name,
    language,
    description: null,
    item_count: itemCount,
    created_at: '2026-12-07T10:00:00Z',
    updated_at: null,
  };
}

function detail(base: EvaluationTestSet, items = 0): EvaluationTestSetDetail {
  return {
    ...base,
    item_count: items,
    items: Array.from({ length: items }, (_, index) => ({
      id: `item-${index + 1}`,
      test_set_id: base.id,
      position: index + 1,
      question: `Frage ${index + 1}`,
      expected_answer: `Antwort ${index + 1}`,
      context: null,
      created_at: '2026-12-07T10:00:00Z',
    })),
  };
}

const DB = testSet('ts-db', 'Datenbanken', 16);
const OS = testSet('ts-os', 'Operating Systems', 8, 'en');

// Zeigt den Pfad und die Meldung der Detailseite, auf die nach Anlegen/Import weitergeleitet wird.
function DetailProbe() {
  const location = useLocation();
  const state = location.state as { successMessage?: string } | null;
  return (
    <div>
      <p data-testid="path">{location.pathname}</p>
      <p data-testid="message">{state?.successMessage}</p>
    </div>
  );
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/evaluation']}>
      <Routes>
        <Route path="/evaluation" element={<EvaluationPage />} />
        <Route path="/evaluation/test-sets/:testSetId" element={<DetailProbe />} />
      </Routes>
    </MemoryRouter>
  );
}

async function renderLoaded(testSets: EvaluationTestSet[] = [DB, OS]) {
  mockList.mockResolvedValue(testSets);
  renderPage();
  await screen.findByLabelText('Name');
}

function chooseFile(content: string, name = 'testset.json') {
  const file = new File([content], name, { type: 'application/json' });
  const input = screen.getByLabelText('JSON-Datei für den Import auswählen');
  fireEvent.change(input, { target: { files: [file] } });
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe('EvaluationPage – Laden', () => {
  it('zeigt Ladezustand und danach die Test-Sets mit Sprache und Anzahl der Fragen', async () => {
    mockList.mockResolvedValue([DB, OS]);
    renderPage();

    expect(screen.getByText('Test-Sets werden geladen...')).toBeInTheDocument();
    const link = await screen.findByRole('link', { name: 'Datenbanken' });
    expect(link).toHaveAttribute('href', '/evaluation/test-sets/ts-db');

    const items = screen.getAllByRole('listitem');
    expect(within(items[0]).getByText('Deutsch')).toBeInTheDocument();
    expect(within(items[0]).getByText('16 Fragen')).toBeInTheDocument();
    expect(within(items[1]).getByText('Englisch')).toBeInTheDocument();
    expect(within(items[1]).getByText('8 Fragen')).toBeInTheDocument();
  });

  it('zeigt einen Leerzustand ohne Test-Sets', async () => {
    await renderLoaded([]);
    expect(screen.getByText('Noch keine Test-Sets')).toBeInTheDocument();
    expect(screen.queryByRole('list')).not.toBeInTheDocument();
  });

  it('zeigt einen Ladefehler und lädt auf Knopfdruck erneut', async () => {
    mockList.mockRejectedValueOnce(new NetworkError('Backend nicht erreichbar.'));
    mockList.mockResolvedValueOnce([DB]);
    renderPage();

    expect(await screen.findByRole('alert')).toHaveTextContent('Backend nicht erreichbar.');
    expect(screen.queryByLabelText('Name')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Erneut laden' }));
    expect(await screen.findByRole('link', { name: 'Datenbanken' })).toBeInTheDocument();
  });
});

describe('EvaluationPage – Anlegen', () => {
  it('fängt einen leeren Namen ab, ohne das Backend aufzurufen', async () => {
    await renderLoaded();
    fireEvent.change(screen.getByLabelText('Name'), { target: { value: '   ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Anlegen' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Bitte geben Sie einen Namen ein.');
    expect(mockCreate).not.toHaveBeenCalled();
  });

  it('legt ein Test-Set mit Sprache an und öffnet es', async () => {
    await renderLoaded();
    mockCreate.mockResolvedValue(detail(testSet('ts-new', 'Netzwerke', 0, 'en')));

    fireEvent.change(screen.getByLabelText('Name'), { target: { value: '  Netzwerke ' } });
    fireEvent.change(screen.getByLabelText('Sprache'), { target: { value: 'en' } });
    fireEvent.click(screen.getByRole('button', { name: 'Anlegen' }));

    expect(await screen.findByTestId('path')).toHaveTextContent('/evaluation/test-sets/ts-new');
    expect(mockCreate).toHaveBeenCalledWith({ name: 'Netzwerke', language: 'en' });
    expect(screen.getByTestId('message')).toHaveTextContent('„Netzwerke“ wurde angelegt.');
  });

  it('zeigt einen Fehler des Backends beim Anlegen', async () => {
    await renderLoaded();
    mockCreate.mockRejectedValue(new NetworkError('Backend nicht erreichbar.'));

    fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'X' } });
    fireEvent.click(screen.getByRole('button', { name: 'Anlegen' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Backend nicht erreichbar.');
    expect(screen.getByRole('button', { name: 'Anlegen' })).not.toBeDisabled();
  });
});

describe('EvaluationPage – Import', () => {
  it('importiert eine gültige JSON-Datei und öffnet das neue Test-Set', async () => {
    await renderLoaded();
    mockImport.mockResolvedValue(detail(testSet('ts-imp', 'Grundlagen', 2), 2));

    chooseFile(
      JSON.stringify({
        name: ' Grundlagen ',
        language: 'de',
        items: [
          { question: 'F1', expected_answer: 'A1' },
          { question: 'F2', expected_answer: 'A2', context: 'Kontext' },
        ],
      })
    );

    expect(await screen.findByTestId('path')).toHaveTextContent('/evaluation/test-sets/ts-imp');
    expect(mockImport).toHaveBeenCalledWith({
      name: 'Grundlagen',
      language: 'de',
      description: null,
      items: [
        { question: 'F1', expected_answer: 'A1', context: null },
        { question: 'F2', expected_answer: 'A2', context: 'Kontext' },
      ],
    });
    expect(screen.getByTestId('message')).toHaveTextContent('mit 2 Fragen importiert');
  });

  it('meldet eine ungültige Datei mit Dateinamen und ruft das Backend nicht auf', async () => {
    await renderLoaded();
    chooseFile('{ kaputt', 'meine.json');

    expect(await screen.findByRole('alert')).toHaveTextContent(
      '„meine.json“: Die Datei ist kein gültiges JSON.'
    );
    expect(mockImport).not.toHaveBeenCalled();
  });

  it('zeigt Fehler des Backends beim Import', async () => {
    await renderLoaded();
    mockImport.mockRejectedValue(new ApiError('A test set can contain at most 100 items', 422));
    chooseFile(JSON.stringify({ name: 'X', items: [{ question: 'F', expected_answer: 'A' }] }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'konnte nicht importiert werden. Ein Test-Set darf höchstens 100 Fragen enthalten.'
    );
  });
});

describe('EvaluationPage – Bearbeiten und Löschen', () => {
  it('benennt ein Test-Set im Dialog um', async () => {
    await renderLoaded();
    mockUpdate.mockResolvedValue({ ...detail(DB, 16), name: 'Datenbanksysteme' });

    fireEvent.click(screen.getByRole('button', { name: 'Test-Set Datenbanken bearbeiten' }));
    const dialog = await screen.findByRole('dialog');
    const nameInput = within(dialog).getByLabelText('Name');
    fireEvent.change(nameInput, { target: { value: 'Datenbanksysteme' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Speichern' }));

    expect(await screen.findByRole('link', { name: 'Datenbanksysteme' })).toBeInTheDocument();
    expect(mockUpdate).toHaveBeenCalledWith('ts-db', {
      name: 'Datenbanksysteme',
      language: 'de',
      description: null,
    });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByText('16 Fragen')).toBeInTheDocument();
  });

  it('löscht erst nach Bestätigung und weist auf Fragen und Testläufe hin', async () => {
    await renderLoaded();
    mockDelete.mockResolvedValue({
      success: true,
      test_set_id: 'ts-db',
      removed_items: 16,
      removed_runs: 2,
    });

    fireEvent.click(screen.getByRole('button', { name: 'Test-Set Datenbanken löschen' }));
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('16 Fragen werden ebenfalls gelöscht');
    expect(dialog).toHaveTextContent('alle Testläufe');
    expect(mockDelete).not.toHaveBeenCalled();

    fireEvent.click(within(dialog).getByRole('button', { name: 'Löschen' }));

    await waitFor(() =>
      expect(screen.queryByRole('link', { name: 'Datenbanken' })).not.toBeInTheDocument()
    );
    expect(screen.getByRole('status')).toHaveTextContent(
      '„Datenbanken“ wurde mit 16 Fragen und 2 Testläufen gelöscht.'
    );
  });

  it('bricht das Löschen ohne Aufruf ab', async () => {
    await renderLoaded();
    fireEvent.click(screen.getByRole('button', { name: 'Test-Set Datenbanken löschen' }));
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Abbrechen' }));

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(mockDelete).not.toHaveBeenCalled();
    expect(screen.getByRole('link', { name: 'Datenbanken' })).toBeInTheDocument();
  });
});
