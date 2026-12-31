import { renderHook, act, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import { useQuestionWorkflow } from '../../hooks/questions/useQuestionWorkflow';
import { JobContextProvider } from '../../context/JobContext';
import * as questionsApi from '../../services/questionsApi';
import * as jobsApi from '../../services/jobsApi';
import { ApiError } from '../../error-handling/AppErrors';

vi.mock('../../services/questionsApi', () => ({
  generateQuestions: vi.fn(),
  finalizeQuestions: vi.fn(),
}));

vi.mock('../../services/jobsApi', () => ({
  getJobStatus: vi.fn(),
  cancelJob: vi.fn(),
}));

type MockJob = {
  jobId: string;
  jobType: string;
  courseIds: string[];
  status: 'pending' | 'running' | 'completed' | 'failed';
  progress: number;
  batchCurrent: number;
  batchTotal: number;
  batchRetrying: boolean;
  stageLabel: string | null;
  resultData: unknown | null;
  errorMessage: string | null;
};

const jobControls = vi.hoisted(() => {
  let setActiveJob: React.Dispatch<React.SetStateAction<MockJob | null>> | null = null;

  return {
    register(setter: React.Dispatch<React.SetStateAction<MockJob | null>>) {
      setActiveJob = setter;
    },
    setJob(job: MockJob | null) {
      setActiveJob?.(job);
    },
    updateJob(patch: Partial<MockJob>) {
      setActiveJob?.((previous) => (previous ? { ...previous, ...patch } : previous));
    },
    reset() {
      setActiveJob?.(null);
    },
  };
});

vi.mock('../../context/JobContext', async () => {
  const ReactLib = await vi.importActual<typeof import('react')>('react');
  const MockJobContext = ReactLib.createContext<unknown>(null);

  function MockJobContextProvider({ children }: { children: React.ReactNode }) {
    const [activeJob, setActiveJob] = ReactLib.useState<MockJob | null>(null);

    ReactLib.useEffect(() => {
      jobControls.register(setActiveJob);
    }, []);

    const addJob = (jobId: string, jobType: string, courseIds: string[] = []) => {
      setActiveJob({
        jobId,
        jobType,
        courseIds,
        status: 'pending',
        progress: 0,
        batchCurrent: 0,
        batchTotal: 1,
        batchRetrying: false,
        stageLabel: null,
        resultData: null,
        errorMessage: null,
      });
    };

    const dismissJob = () => setActiveJob(null);

    return ReactLib.createElement(
      MockJobContext.Provider,
      { value: { activeJob, addJob, dismissJob } },
      children,
    );
  }

  return {
    JobContextProvider: MockJobContextProvider,
    useJobContext: () => ReactLib.useContext(MockJobContext),
  };
});

const formValues = {
  topic: 'Datenbanken',
  language: 'de' as const,
  count: 2,
  types: ['SCQ' as const],
  difficultyDistribution: { easy: 100, medium: 0, hard: 0 },
};

const completedQuestions = [
  {
    id: '1',
    question: 'Was ist ein Primaerschluessel?',
    type: 'SCQ',
    difficulty: 'easy',
  },
];

describe('useQuestionWorkflow Hook', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    jobControls.reset();
  });

  it('startet die Fragensgenerierung und registriert den Job', async () => {
    vi.mocked(questionsApi.generateQuestions).mockResolvedValue({
      job_id: 'job-q-1',
      status: 'pending',
    });

    const { result } = renderHook(() => useQuestionWorkflow(), {
      wrapper: JobContextProvider,
    });

    await act(async () => {
      await result.current.handleFormSubmit(formValues);
    });

    expect(questionsApi.generateQuestions).toHaveBeenCalledWith({ ...formValues, course_ids: [] });
    expect(result.current.jobId).toBe('job-q-1');
    expect(result.current.jobStatus).toBe('pending');
    expect(result.current.isLoading).toBe(false);
    expect(result.current.questions).toHaveLength(0);
    expect(result.current.errorMessage).toBeNull();
  });

  it('übernimmt dieselbe LV-Auswahl beim Generieren und Finalisieren', async () => {
    vi.mocked(questionsApi.generateQuestions).mockResolvedValue({ job_id: 'job-course', status: 'pending' });
    vi.mocked(questionsApi.finalizeQuestions).mockResolvedValue({
      success: true, request_id: 'req-1', finalized_count: 1, message: '',
    });

    const { result } = renderHook(() => useQuestionWorkflow(), {
      wrapper: JobContextProvider,
    });

    const submittedValues = {
      ...formValues,
      count: 1,
      types: ['MCQ' as const],
      course_ids: ['lv-1', 'lv-2'],
    };
    await act(async () => { await result.current.handleFormSubmit(submittedValues); });
    // Spätere Änderungen am Formularobjekt dürfen den Auftragssnapshot nicht ändern.
    submittedValues.course_ids = ['lv-3'];

    expect(questionsApi.generateQuestions).toHaveBeenCalledWith(
      expect.objectContaining({ course_ids: ['lv-1', 'lv-2'] }),
    );

    await act(async () => {
      jobControls.updateJob({
        status: 'completed',
        progress: 100,
        resultData: { request_id: 'req-123', questions: completedQuestions },
      });
    });
    await waitFor(() => expect(result.current.questions).toHaveLength(1));

    act(() => result.current.handleQuestionChange({ ...result.current.questions[0], question: 'Geändert?' }));
    await act(async () => { await result.current.handleFinalizeQuestions(); });

    expect(questionsApi.finalizeQuestions).toHaveBeenCalledWith(expect.objectContaining({
      request_id: 'req-123',
      course_ids: ['lv-1', 'lv-2'],
    }));
    // Der Job verschwindet nach dem Speichern aus der Statusleiste, das Ergebnis bleibt sichtbar.
    expect(result.current.jobStatus).toBeNull();
    expect(result.current.jobId).toBe('job-course');
  });

  it('verwendet nach einem Seitenwechsel die LV-Auswahl des Jobs', async () => {
    vi.mocked(questionsApi.finalizeQuestions).mockResolvedValue({
      success: true, request_id: 'req-1', finalized_count: 1, message: '',
    });
    const { result } = renderHook(() => useQuestionWorkflow(), { wrapper: JobContextProvider });

    act(() => {
      jobControls.setJob({
        jobId: 'job-restored', jobType: 'generate_questions', courseIds: ['lv-1'],
        status: 'completed', progress: 100, batchCurrent: 1, batchTotal: 1, batchRetrying: false,
        stageLabel: null, errorMessage: null,
        resultData: { request_id: 'req-123', questions: completedQuestions },
      });
    });
    act(() => result.current.handleQuestionChange({ ...result.current.questions[0], question: 'Geändert?' }));
    await act(async () => { await result.current.handleFinalizeQuestions(); });

    expect(questionsApi.finalizeQuestions).toHaveBeenCalledWith(
      expect.objectContaining({ course_ids: ['lv-1'] }),
    );
  });

  it('behält Entwürfe bei einem 404 der LV-Zuordnung und zeigt eine verständliche Meldung', async () => {
    vi.mocked(questionsApi.generateQuestions).mockResolvedValue({ job_id: 'job-course-404', status: 'pending' });
    vi.mocked(questionsApi.finalizeQuestions).mockRejectedValue(new ApiError('Course not found', 404));

    const { result } = renderHook(() => useQuestionWorkflow(), { wrapper: JobContextProvider });
    await act(async () => {
      await result.current.handleFormSubmit({
        ...formValues,
        count: 1,
        types: ['MCQ' as const],
        course_ids: ['deleted-course'],
      });
    });
    await act(async () => {
      jobControls.updateJob({
        status: 'completed',
        progress: 100,
        resultData: { request_id: 'req-123', questions: completedQuestions },
      });
    });
    await waitFor(() => expect(result.current.questions).toHaveLength(1));

    act(() => result.current.handleQuestionChange({ ...result.current.questions[0], question: 'Geändert?' }));
    await act(async () => { await result.current.handleFinalizeQuestions(); });

    expect(result.current.questions).toHaveLength(1);
    expect(result.current.errorMessage).toContain('Es wurde nichts gespeichert');
  });

  it('zeigt Lade- und Fortschrittszustand waehrend der Job laeuft', async () => {
    vi.mocked(questionsApi.generateQuestions).mockResolvedValue({
      job_id: 'job-q-progress',
      status: 'pending',
    });

    const { result } = renderHook(() => useQuestionWorkflow(), {
      wrapper: JobContextProvider,
    });

    await act(async () => {
      await result.current.handleFormSubmit(formValues);
    });

    await act(async () => {
      jobControls.updateJob({
        status: 'running',
        progress: 40,
        batchCurrent: 2,
        batchTotal: 5,
        stageLabel: 'Fragen werden generiert',
      });
    });

    expect(result.current.jobStatus).toBe('running');
    expect(result.current.jobProgress).toBe(28);
    expect(result.current.jobStageLabel).toBe('Fragen werden generiert');
    expect(result.current.questions).toHaveLength(0);
  });

  it('legt Fragen in den State, wenn der Job erfolgreich abgeschlossen ist', async () => {
    vi.mocked(questionsApi.generateQuestions).mockResolvedValue({
      job_id: 'job-q-success',
      status: 'pending',
    });

    const { result } = renderHook(() => useQuestionWorkflow(), {
      wrapper: JobContextProvider,
    });

    await act(async () => {
      await result.current.handleFormSubmit(formValues);
    });

    await act(async () => {
      jobControls.updateJob({
        status: 'completed',
        progress: 100,
        stageLabel: 'Fertig',
        resultData: {
          request_id: 'req-123',
          questions: completedQuestions,
        },
      });
    });

    await waitFor(() => {
      expect(result.current.questions).toHaveLength(1);
    });
    expect(result.current.questions[0].question).toBe('Was ist ein Primaerschluessel?');
    expect(result.current.requestId).toBe('req-123');
    expect(result.current.errorMessage).toBeNull();
  });

  it('setzt eine sichtbare Fehlermeldung, wenn der Job fehlschlaegt', async () => {
    vi.mocked(questionsApi.generateQuestions).mockResolvedValue({
      job_id: 'job-q-failed',
      status: 'pending',
    });

    const { result } = renderHook(() => useQuestionWorkflow(), {
      wrapper: JobContextProvider,
    });

    await act(async () => {
      await result.current.handleFormSubmit(formValues);
    });

    await act(async () => {
      jobControls.updateJob({
        status: 'failed',
        progress: 10,
        errorMessage: 'LLM-Timeout',
        resultData: null,
      });
    });

    await waitFor(() => {
      expect(result.current.errorMessage).toBe('LLM-Timeout');
    });
    expect(result.current.questions).toHaveLength(0);
  });

  it('setzt eine Fehlermeldung, wenn der Start-API-Aufruf fehlschlaegt', async () => {
    vi.mocked(questionsApi.generateQuestions).mockRejectedValue(new Error('Backend Fehler'));

    const { result } = renderHook(() => useQuestionWorkflow(), {
      wrapper: JobContextProvider,
    });

    await act(async () => {
      await result.current.handleFormSubmit(formValues);
    });

    expect(result.current.errorMessage).toBe('Backend Fehler');
    expect(result.current.questions).toHaveLength(0);
    expect(result.current.jobId).toBeNull();
  });

  it('zeigt die Meldung des Backends, wenn das Modell nicht freigegeben ist', async () => {
    const message = 'Dieses Modell ist auf diesem Server nicht freigegeben.';
    vi.mocked(questionsApi.generateQuestions).mockRejectedValue(new ApiError(message, 422));
    const { result } = renderHook(() => useQuestionWorkflow(), { wrapper: JobContextProvider });

    await act(async () => { await result.current.handleFormSubmit(formValues); });

    expect(result.current.errorMessage).toBe(message);
  });

  it('bricht einen laufenden Job ab und raeumt den State auf', async () => {
    vi.mocked(questionsApi.generateQuestions).mockResolvedValue({
      job_id: 'job-q-cancel',
      status: 'pending',
    });
    vi.mocked(jobsApi.cancelJob).mockResolvedValue({
      job_id: 'job-q-cancel',
      job_type: 'generate_questions',
      status: 'failed',
      progress: 0,
      batch_current: 0,
      batch_total: 0,
      batch_retrying: false,
      stage_label: null,
      result_data: null,
      error_message: null,
    });

    const { result } = renderHook(() => useQuestionWorkflow(), {
      wrapper: JobContextProvider,
    });

    await act(async () => {
      await result.current.handleFormSubmit(formValues);
    });

    await act(async () => {
      jobControls.updateJob({ status: 'running', progress: 20 });
    });

    await act(async () => {
      await result.current.cancelGeneration();
    });

    expect(jobsApi.cancelJob).toHaveBeenCalledWith('job-q-cancel');
    expect(result.current.jobId).toBeNull();
    expect(result.current.questions).toHaveLength(0);
  });
});
