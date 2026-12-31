import { act, renderHook, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { JobContextProvider, useJobContext } from '../../context/JobContext';
import { ApiError, NetworkError } from '../../error-handling/AppErrors';
import * as jobsApi from '../../services/jobsApi';

const auth = vi.hoisted(() => ({ isAuthenticated: true }));
vi.mock('../../context/AuthContext', () => ({ useAuth: () => auth }));

vi.mock('../../services/jobsApi', () => ({
  getJobStatus: vi.fn(),
  cancelJob: vi.fn(),
}));

describe('JobContext – Polling und Statusaktualisierung', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers({ shouldAdvanceTime: true });
    localStorage.clear();
    auth.isAuthenticated = true;
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('pollt den Jobstatus erneut und aktualisiert Fortschritt', async () => {
    vi.mocked(jobsApi.getJobStatus)
      .mockResolvedValueOnce({
        job_id: 'job-poll-1',
        job_type: 'generate_questions',
        status: 'running',
        progress: 35,
        batch_current: 1,
        batch_total: 1,
        batch_retrying: false,
        stage_label: 'Schritt 1',
        result_data: null,
        error_message: null,
      })
      .mockResolvedValueOnce({
        job_id: 'job-poll-1',
        job_type: 'generate_questions',
        status: 'completed',
        progress: 100,
        batch_current: 1,
        batch_total: 1,
        batch_retrying: false,
        stage_label: 'Fertig',
        result_data: { request_id: 'req-1', questions: [] },
        error_message: null,
      });

    const { result } = renderHook(() => useJobContext(), {
      wrapper: JobContextProvider,
    });

    act(() => {
      result.current.addJob('job-poll-1', 'generate_questions');
    });

    expect(result.current.activeJob?.status).toBe('pending');
    expect(result.current.activeJob?.progress).toBe(0);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000);
    });

    await waitFor(() => {
      expect(result.current.activeJob?.status).toBe('running');
    });
    expect(result.current.activeJob?.progress).toBe(35);
    expect(result.current.activeJob?.stageLabel).toBe('Schritt 1');
    expect(jobsApi.getJobStatus).toHaveBeenCalledWith('job-poll-1');

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000);
    });

    await waitFor(() => {
      expect(result.current.activeJob?.status).toBe('completed');
    });
    expect(result.current.activeJob?.progress).toBe(100);
    expect(result.current.activeJob?.resultData).toEqual({
      request_id: 'req-1',
      questions: [],
    });
  });

  it('markiert den Job als failed, wenn das Polling fehlschlaegt', async () => {
    vi.mocked(jobsApi.getJobStatus).mockRejectedValueOnce(new Error('Netzwerk weg'));

    const { result } = renderHook(() => useJobContext(), {
      wrapper: JobContextProvider,
    });

    act(() => {
      result.current.addJob('job-poll-fail', 'generate_slides');
    });

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000);
    });

    await waitFor(() => {
      expect(result.current.activeJob?.status).toBe('failed');
    });
    expect(result.current.activeJob?.errorMessage).toBe('Netzwerk weg');
  });

  it('stellt einen gespeicherten Job beim Laden erneut her', async () => {
    localStorage.setItem(
      'activeJobId',
      JSON.stringify({ jobId: 'job-restore', jobType: 'generate_questions' }),
    );
    vi.mocked(jobsApi.getJobStatus).mockResolvedValueOnce({
      job_id: 'job-restore',
      job_type: 'generate_questions',
      status: 'running',
      progress: 50,
      batch_current: 1,
      batch_total: 2,
      batch_retrying: false,
      stage_label: 'Batch laeuft',
      result_data: null,
      error_message: null,
    });

    const { result } = renderHook(() => useJobContext(), {
      wrapper: JobContextProvider,
    });

    await waitFor(() => {
      expect(result.current.activeJob?.jobId).toBe('job-restore');
    });
    expect(result.current.activeJob?.status).toBe('running');
    expect(result.current.activeJob?.progress).toBe(50);
    expect(result.current.activeJob?.stageLabel).toBe('Batch laeuft');
    expect(jobsApi.getJobStatus).toHaveBeenCalledWith('job-restore');
    expect(result.current.activeJob?.courseIds).toEqual([]); // alter Eintrag ohne LV-Auswahl
  });

  const response = (patch: object = {}) => ({
    job_id: 'job-1', job_type: 'generate_questions', status: 'running', progress: 50,
    batch_current: 1, batch_total: 1, batch_retrying: false, stage_label: null,
    result_data: null, error_message: null, ...patch,
  });
  const getJobStatus = vi.mocked(jobsApi.getJobStatus);
  const renderJobContext = () => renderHook(() => useJobContext(), { wrapper: JobContextProvider });
  const wait = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

  it.each([new NetworkError(), new ApiError('Bad Gateway', 502)])(
    'fragt nach einem kurzen Ausfall weiter ab (%s)',
    async (error) => {
      getJobStatus.mockRejectedValueOnce(error).mockResolvedValueOnce(response());
      const { result } = renderJobContext();
      act(() => result.current.addJob('job-1', 'generate_questions'));

      await wait(2000);
      expect(result.current.activeJob).toMatchObject({ status: 'pending', isReconnecting: true });

      await wait(2000);
      expect(result.current.activeJob).toMatchObject({ status: 'running', isReconnecting: false });
    },
  );

  it('meldet einen dauerhaften Ausfall, merkt sich den Job aber für das nächste Laden', async () => {
    getJobStatus.mockRejectedValue(new NetworkError('Backend nicht erreichbar.'));
    const { result } = renderJobContext();
    act(() => result.current.addJob('job-1', 'generate_questions'));

    await wait(28000);
    expect(result.current.activeJob?.status).toBe('pending');
    await wait(2000);
    expect(result.current.activeJob).toMatchObject({
      status: 'failed', errorMessage: 'Backend nicht erreichbar.',
    });
    await wait(10000);
    expect(getJobStatus).toHaveBeenCalledTimes(15);
    expect(localStorage.getItem('activeJobId')).not.toBeNull();
  });

  it('beendet die Abfrage bei 404 sofort', async () => {
    getJobStatus.mockRejectedValue(new ApiError('Job nicht gefunden.', 404));
    const { result } = renderJobContext();
    act(() => result.current.addJob('job-1', 'generate_questions'));

    await wait(6000);

    expect(result.current.activeJob?.status).toBe('failed');
    expect(getJobStatus).toHaveBeenCalledTimes(1);
    expect(localStorage.getItem('activeJobId')).toBeNull();
  });

  it('zeigt die Fehlermeldung des Backends für einen fehlgeschlagenen Job', async () => {
    getJobStatus.mockResolvedValue(response({ status: 'failed', error_message: 'Unterbrochen' }));
    const { result } = renderJobContext();
    act(() => result.current.addJob('job-1', 'generate_questions'));

    await wait(4000);

    expect(result.current.activeJob).toMatchObject({ status: 'failed', errorMessage: 'Unterbrochen' });
    expect(getJobStatus).toHaveBeenCalledTimes(1);
    expect(localStorage.getItem('activeJobId')).toBeNull();
  });

  it('behält Ergebnis und LV-Auswahl über Minuten und nach dem Neuladen', async () => {
    getJobStatus.mockResolvedValue(response({ status: 'completed' }));
    const first = renderJobContext();
    act(() => first.result.current.addJob('job-1', 'generate_questions', ['lv-1']));
    await wait(5 * 60 * 1000);
    expect(first.result.current.activeJob?.status).toBe('completed');
    first.unmount();

    const second = renderJobContext();
    await wait(0);

    expect(second.result.current.activeJob).toMatchObject({ status: 'completed', courseIds: ['lv-1'] });
  });

  it('behält den gemerkten Job, wenn das Backend beim Neuladen kurz ausfällt', async () => {
    localStorage.setItem('activeJobId', JSON.stringify({ jobId: 'job-1', jobType: 'generate_questions' }));
    getJobStatus.mockRejectedValueOnce(new NetworkError()).mockResolvedValueOnce(response());
    const { result } = renderJobContext();

    await wait(0);
    expect(result.current.activeJob?.isReconnecting).toBe(true);
    await wait(2000);
    expect(result.current.activeJob?.status).toBe('running');
  });

  it('vergisst beim Neuladen einen Job, auf den das Konto keinen Zugriff hat', async () => {
    localStorage.setItem('activeJobId', JSON.stringify({ jobId: 'job-1', jobType: 'generate_questions' }));
    getJobStatus.mockRejectedValue(new ApiError('Zugriff verweigert.', 403));
    const { result } = renderJobContext();

    await wait(0);

    expect(result.current.activeJob).toBeNull();
    expect(localStorage.getItem('activeJobId')).toBeNull();
  });

  it('ignoriert ungültige Werte im localStorage', () => {
    localStorage.setItem('activeJobId', '{kaputt');
    expect(renderJobContext().result.current.activeJob).toBeNull();
  });

  it('entfernt den Job beim Abmelden und fragt nicht weiter ab', async () => {
    getJobStatus.mockResolvedValue(response());
    const { result, rerender } = renderJobContext();
    act(() => result.current.addJob('job-1', 'generate_questions'));
    await wait(2000);

    auth.isAuthenticated = false;
    rerender();
    await wait(6000);

    expect(result.current.activeJob).toBeNull();
    expect(getJobStatus).toHaveBeenCalledTimes(1);
    expect(localStorage.getItem('activeJobId')).toBeNull();
  });
});
