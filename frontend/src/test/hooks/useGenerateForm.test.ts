import { renderHook, act, waitFor } from '@testing-library/react';
import { beforeEach, describe, it, expect, vi } from 'vitest';
import { useGenerateForm } from '../../hooks/questions/useGenerateForm';
import { DEFAULT_FORM_VALUES } from '../../constants/formConstants';

const mockGetGenerationModels = vi.hoisted(() => vi.fn());

vi.mock('../../services/generationModelsApi', () => ({
  getGenerationModels: mockGetGenerationModels,
}));

const MODELS = [
  { provider: 'openai', model: 'gpt-4o', available: true, reason: null },
  { provider: 'ollama', model: 'qwen3:8b', available: true, reason: null },
];

beforeEach(() => {
  mockGetGenerationModels.mockReset();
  mockGetGenerationModels.mockResolvedValue({ models: MODELS });
});

vi.mock('../../services/coursesApi', () => ({
  listCourses: vi.fn().mockResolvedValue([
    { id: 'lv-1', name: 'InnoLab', created_at: '', question_count: 0 },
    { id: 'lv-2', name: 'Projektmanagement', created_at: '', question_count: 0 },
  ]),
}));

describe('useGenerateForm Hook', () => {
  it('sollte mit den Default-Werten initialisieren', () => {
    const { result } = renderHook(() => useGenerateForm({}));

    // Prüfen, ob die Startwerte aus den Konstanten geladen wurden
    expect(result.current.formValues.topic).toBe(DEFAULT_FORM_VALUES.topic);
    expect(result.current.formValues.language).toBe(DEFAULT_FORM_VALUES.language);
  });


  it('sollte ohne LV mit einer leeren course_ids-Liste starten', () => {
    const { result } = renderHook(() => useGenerateForm({}));
    expect(result.current.formValues.course_ids).toEqual([]);
  });

  it('sollte eine und mehrere Lehrveranstaltungen auswählen und wieder abwählen können', () => {
    const { result } = renderHook(() => useGenerateForm({}));
    act(() => result.current.toggleCourse('lv-1'));
    expect(result.current.formValues.course_ids).toEqual(['lv-1']);
    act(() => result.current.toggleCourse('lv-2'));
    expect(result.current.formValues.course_ids).toEqual(['lv-1', 'lv-2']);
    act(() => result.current.toggleCourse('lv-1'));
    expect(result.current.formValues.course_ids).toEqual(['lv-2']);
  });

  it('sollte den Themen-State aktualisieren, wenn handleInputChange aufgerufen wird', () => {
    const { result } = renderHook(() => useGenerateForm({}));

    // Simulation einer Eingabe ins "topic"-Feld
    act(() => {
      result.current.handleInputChange({
        target: { name: 'topic', value: 'Web Programmierung' }
      } as any);
    });

    expect(result.current.formValues.topic).toBe('Web Programmierung');
  });
});

// KI-Auswahl nach dem Herausziehen in useGenerationModels (SCRUM-71): Verhalten wie vorher.
describe('useGenerateForm – KI-Auswahl', () => {
  it('wählt nach dem Laden OpenAI mit dem ersten verfügbaren Modell', async () => {
    const { result } = renderHook(() => useGenerateForm({}));

    await waitFor(() => expect(result.current.modelsLoading).toBe(false));
    expect(result.current.formValues.provider).toBe('openai');
    expect(result.current.formValues.model).toBe('gpt-4o');
    expect(result.current.selectionValid).toBe(true);
  });

  it('wechselt zu Ollama und übernimmt dessen Modell', async () => {
    const { result } = renderHook(() => useGenerateForm({}));
    await waitFor(() => expect(result.current.modelsLoading).toBe(false));

    act(() => result.current.setProvider('ollama'));

    expect(result.current.formValues.provider).toBe('ollama');
    expect(result.current.formValues.model).toBe('qwen3:8b');
    expect(result.current.selectionError).toBeNull();
  });

  it('nennt den Grund, wenn Ollama nicht verfügbar ist, und sendet nicht ab', async () => {
    mockGetGenerationModels.mockResolvedValue({
      models: [
        MODELS[0],
        { provider: 'ollama', model: 'qwen3:8b', available: false, reason: 'Ollama ist nicht erreichbar.' },
      ],
    });
    const onSubmit = vi.fn();
    const { result } = renderHook(() => useGenerateForm({ onSubmit }));
    await waitFor(() => expect(result.current.modelsLoading).toBe(false));

    act(() => result.current.setProvider('ollama'));
    expect(result.current.formValues.model).toBe('');
    expect(result.current.selectionError).toBe('Ollama ist nicht erreichbar.');
    expect(result.current.selectionValid).toBe(false);

    act(() => {
      result.current.handleInputChange({ target: { name: 'topic', value: 'Datenbanken' } } as any);
    });
    act(() => {
      result.current.handleSubmit({ preventDefault: () => {} } as any);
    });
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('meldet einen Ladefehler und blockiert die Auswahl', async () => {
    mockGetGenerationModels.mockRejectedValue(new Error('offline'));
    const { result } = renderHook(() => useGenerateForm({}));

    await waitFor(() => expect(result.current.modelsLoading).toBe(false));
    expect(result.current.modelsError).toMatch(/konnten nicht geladen werden/);
    expect(result.current.selectionValid).toBe(false);
  });
});
