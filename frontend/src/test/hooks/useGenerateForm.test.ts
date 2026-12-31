import type { ChangeEvent, FocusEvent, FormEvent } from 'react';
import { renderHook, act, waitFor } from '@testing-library/react';
import { beforeEach, describe, it, expect, vi } from 'vitest';
import { useGenerateForm } from '../../hooks/questions/useGenerateForm';
import { DEFAULT_FORM_VALUES } from '../../constants/formConstants';

const mockGetGenerationModels = vi.hoisted(() => vi.fn());

vi.mock('../../services/generationModelsApi', () => ({
  getGenerationModels: mockGetGenerationModels,
}));

// Die Handler lesen nur diese Felder; ein vollständiges React-Event ist nicht nötig.
const changeTopic = (value: string) =>
  ({ target: { name: 'topic', value } }) as ChangeEvent<HTMLInputElement>;
const blurTopic = (value: string) =>
  ({ target: { name: 'topic', value } }) as FocusEvent<HTMLInputElement>;
const submitEvent = () => ({ preventDefault: () => {} }) as FormEvent<HTMLFormElement>;

const MODELS = [
  { provider: 'openai', model: 'gpt-4o', available: true, reason: null },
  { provider: 'ollama', model: 'qwen3:8b', available: true, reason: null },
];

beforeEach(() => {
  mockGetGenerationModels.mockReset();
  mockGetGenerationModels.mockResolvedValue({ models: MODELS });
});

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
    act(() => result.current.setCourseIds(['lv-1', 'lv-2']));
    expect(result.current.formValues.course_ids).toEqual(['lv-1', 'lv-2']);
    act(() => result.current.setCourseIds(['lv-2']));
    expect(result.current.formValues.course_ids).toEqual(['lv-2']);
  });

  it('sollte den Themen-State aktualisieren, wenn handleInputChange aufgerufen wird', () => {
    const { result } = renderHook(() => useGenerateForm({}));

    // Simulation einer Eingabe ins "topic"-Feld
    act(() => {
      result.current.handleInputChange(changeTopic('Web Programmierung'));
    });

    expect(result.current.formValues.topic).toBe('Web Programmierung');
  });
});

describe('useGenerateForm – Fehlermeldung zum Thema', () => {
  const TOPIC_ERROR = 'Thema muss mindestens 3 Zeichen lang sein.';

  function renderForm(onSubmit = vi.fn()) {
    return renderHook(() => useGenerateForm({ onSubmit })).result;
  }

  it('erscheint nicht, solange nur andere Felder geändert werden', () => {
    const result = renderForm();
    act(() => result.current.setUploadContext('Text aus dem PDF'));
    act(() => result.current.setCourseIds(['lv-1']));
    expect(result.current.errors).toEqual({});

    act(() => result.current.handleTypeToggle('SCQ'));
    expect(result.current.errors.types).toBeDefined();
    expect(result.current.errors.topic).toBeUndefined();
  });

  it('erscheint beim Verlassen des Feldes und verschwindet mit einem gültigen Thema', () => {
    const result = renderForm();
    const enterTopic = (value: string) =>
      act(() => result.current.handleInputChange(changeTopic(value)));

    enterTopic('KI');
    expect(result.current.errors.topic).toBeUndefined();
    act(() => result.current.handleBlur(blurTopic('KI')));
    expect(result.current.errors.topic).toBe(TOPIC_ERROR);

    enterTopic('KI-Ethik');
    expect(result.current.errors.topic).toBeUndefined();
  });

  it('erscheint beim Absenden ohne Thema, und es wird nichts gestartet', async () => {
    const onSubmit = vi.fn();
    const result = renderForm(onSubmit);
    await waitFor(() => expect(result.current.modelsLoading).toBe(false));

    act(() => result.current.handleSubmit(submitEvent()));

    expect(result.current.errors.topic).toBe(TOPIC_ERROR);
    expect(onSubmit).not.toHaveBeenCalled();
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
    expect(result.current.errors.topic).toBeUndefined();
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
      result.current.handleInputChange(changeTopic('Datenbanken'));
    });
    act(() => {
      result.current.handleSubmit(submitEvent());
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
