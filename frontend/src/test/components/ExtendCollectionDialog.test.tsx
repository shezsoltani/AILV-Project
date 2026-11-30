import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ExtendCollectionDialog } from '../../components/archive/ExtendCollectionDialog';
import { ApiError } from '../../error-handling/AppErrors';

const addJob = vi.fn();
vi.mock('../../context/JobContext', () => ({
  useJobContext: () => ({ activeJob: null, addJob, dismissJob: vi.fn() }),
}));

const startMock = vi.fn();
const paramsMock = vi.fn();
vi.mock('../../services/questionsApi', () => ({
  startCollectionExtension: (...args: unknown[]) => startMock(...args),
  getCollectionExtensionParameters: (...args: unknown[]) => paramsMock(...args),
}));

const PARAMS = {
  request_id: 'req-1',
  topic: 'Lineare Algebra',
  language: 'de',
  count: 10,
  types: ['SCQ', 'MCQ'],
  difficulty_distribution: { easy: 3, medium: 5, hard: 2 },
  has_context: false,
  has_upload_context: false,
  course_ids: [],
};

function renderDialog(isOpen = true, onClose = vi.fn()) {
  render(<ExtendCollectionDialog isOpen={isOpen} requestId="req-1" onClose={onClose} />);
  return onClose;
}

describe('ExtendCollectionDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    paramsMock.mockResolvedValue(PARAMS);
  });

  it('rendert nichts, solange er geschlossen ist', () => {
    renderDialog(false);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(paramsMock).not.toHaveBeenCalled();
  });

  it('zeigt Parameter und Verwerfen-Hinweis beim Öffnen', async () => {
    renderDialog();
    expect(await screen.findByText(/Thema: Lineare Algebra/)).toBeInTheDocument();
    expect(screen.getByText(/offene Entwürfe.*verworfen/i)).toBeInTheDocument();
  });

  it.each(['0', '51', ''])('deaktiviert Start bei ungültiger Anzahl "%s"', async (value) => {
    renderDialog();
    await screen.findByText(/Thema:/);
    fireEvent.change(screen.getByLabelText(/Anzahl neuer Fragen/), { target: { value } });
    expect(screen.getByRole('button', { name: 'Generieren' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Generieren' }));
    expect(startMock).not.toHaveBeenCalled();
  });

  it('startet genau einen Job auch bei Doppelklick und schließt den Dialog', async () => {
    startMock.mockResolvedValue({ job_id: 'job-1', status: 'pending' });
    const onClose = renderDialog();
    await screen.findByText(/Thema:/);
    fireEvent.change(screen.getByLabelText(/Anzahl neuer Fragen/), { target: { value: '7' } });

    const button = screen.getByRole('button', { name: 'Generieren' });
    fireEvent.click(button);
    fireEvent.click(button);

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(startMock).toHaveBeenCalledTimes(1);
    expect(startMock).toHaveBeenCalledWith('req-1', 7);
    expect(addJob).toHaveBeenCalledTimes(1);
  });

  it('zeigt bei 409 eine verständliche Meldung und bleibt offen', async () => {
    startMock.mockRejectedValue(new ApiError('conflict', 409));
    const onClose = renderDialog();
    await screen.findByText(/Thema:/);
    fireEvent.click(screen.getByRole('button', { name: 'Generieren' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(/läuft bereits/);
    expect(onClose).not.toHaveBeenCalled();
  });

  it('zeigt Fehler beim Laden der Parameter (422)', async () => {
    paramsMock.mockRejectedValue(new ApiError('bad', 422));
    renderDialog();
    expect(await screen.findByRole('alert')).toHaveTextContent(/ungültig/);
  });
});

