import { act, renderHook } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, NetworkError } from '../../error-handling/AppErrors';
import {
  useCollectionExtension,
  validateExtensionCount,
} from '../../hooks/questions/useCollectionExtension';

const addJob = vi.fn();
let activeJob: { status: string } | null = null;

vi.mock('../../context/JobContext', () => ({
  useJobContext: () => ({ activeJob, addJob, dismissJob: vi.fn() }),
}));

const startMock = vi.fn();
const paramsMock = vi.fn();
vi.mock('../../services/questionsApi', () => ({
  startCollectionExtension: (...args: unknown[]) => startMock(...args),
  getCollectionExtensionParameters: (...args: unknown[]) => paramsMock(...args),
}));

describe('validateExtensionCount', () => {
  it.each([0, 51, 1.5, NaN, ''])('lehnt %s ab', (value) => {
    expect(validateExtensionCount(value)).not.toBeNull();
  });
  it.each([1, 10, 50, '25'])('akzeptiert %s', (value) => {
    expect(validateExtensionCount(value)).toBeNull();
  });
});

describe('useCollectionExtension', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    activeJob = null;
  });

  it('startet den Job und registriert ihn im JobContext', async () => {
    startMock.mockResolvedValue({ job_id: 'job-1', status: 'pending' });
    const { result } = renderHook(() => useCollectionExtension('req-1'));

    let started = false;
    await act(async () => {
      started = await result.current.start(5);
    });

    expect(started).toBe(true);
    expect(startMock).toHaveBeenCalledWith('req-1', 5);
    expect(addJob).toHaveBeenCalledWith('job-1', 'extend_questions');
  });

  it('startet bei ungültiger Anzahl nicht', async () => {
    const { result } = renderHook(() => useCollectionExtension('req-1'));
    await act(async () => {
      await result.current.start(0);
    });
    expect(startMock).not.toHaveBeenCalled();
    expect(result.current.error).toMatch(/zwischen 1 und 50/);
  });

  it('startet bei Doppelklick genau einen Job', async () => {
    let resolve!: (value: unknown) => void;
    startMock.mockReturnValue(new Promise((r) => (resolve = r)));
    const { result } = renderHook(() => useCollectionExtension('req-1'));

    await act(async () => {
      const first = result.current.start(5);
      const second = result.current.start(5);
      resolve({ job_id: 'job-1', status: 'pending' });
      await Promise.all([first, second]);
    });

    expect(startMock).toHaveBeenCalledTimes(1);
    expect(addJob).toHaveBeenCalledTimes(1);
  });

  it('startet nicht, solange ein Job aktiv ist', async () => {
    activeJob = { status: 'running' };
    const { result } = renderHook(() => useCollectionExtension('req-1'));
    expect(result.current.hasActiveJob).toBe(true);
    await act(async () => {
      await result.current.start(5);
    });
    expect(startMock).not.toHaveBeenCalled();
  });

  it.each([
    [new ApiError('x', 409), /läuft bereits/],
    [new ApiError('x', 422), /ungültig/],
    [new NetworkError(), /nicht erreichbar/],
  ])('zeigt verständliche Fehlermeldung', async (error, pattern) => {
    startMock.mockRejectedValue(error);
    const { result } = renderHook(() => useCollectionExtension('req-1'));
    await act(async () => {
      expect(await result.current.start(5)).toBe(false);
    });
    expect(result.current.error).toMatch(pattern);
    expect(addJob).not.toHaveBeenCalled();
  });

  it('erlaubt nach einem Fehler einen neuen Start', async () => {
    startMock.mockRejectedValueOnce(new NetworkError());
    startMock.mockResolvedValueOnce({ job_id: 'job-2', status: 'pending' });
    const { result } = renderHook(() => useCollectionExtension('req-1'));
    await act(async () => { await result.current.start(5); });
    await act(async () => { await result.current.start(5); });
    expect(addJob).toHaveBeenCalledWith('job-2', 'extend_questions');
  });
});

