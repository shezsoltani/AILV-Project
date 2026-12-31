import { describe, it, expect, vi, beforeAll, beforeEach, afterAll } from 'vitest';
import { ApiError } from '../../error-handling/AppErrors';
import { getEvaluationErrorMessage } from '../../error-handling/errorMappers';

type AppErrorsModule = typeof import('../../error-handling/AppErrors');
type MappersModule = typeof import('../../error-handling/errorMappers');

type EvaluationApi = typeof import('../../services/evaluationApi');

function jsonResponse(status: number, body: unknown) {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: 'status',
    headers: new Headers([['content-type', 'application/json']]),
    text: () => Promise.resolve(JSON.stringify(body)),
  };
}

describe('evaluationApi', () => {
  let api: EvaluationApi;
  // Nach resetModules gibt es neue Modul-Instanzen; instanceof braucht dieselbe.
  let errors: AppErrorsModule;
  let mappers: MappersModule;

  beforeAll(async () => {
    vi.stubEnv('VITE_API_BASE', 'http://backend.test');
    vi.resetModules();
    api = await import('../../services/evaluationApi');
    errors = await import('../../error-handling/AppErrors');
    mappers = await import('../../error-handling/errorMappers');
  });

  afterAll(() => {
    vi.unstubAllEnvs();
  });

  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn());
    localStorage.clear();
  });

  function call(index = 0) {
    const [url, options] = vi.mocked(fetch).mock.calls[index];
    return {
      url: url as string,
      method: (options as RequestInit).method,
      body: (options as RequestInit).body ? JSON.parse((options as RequestInit).body as string) : undefined,
    };
  }

  it('ruft für jede Funktion den richtigen Endpunkt mit der richtigen Methode auf', async () => {
    vi.mocked(fetch, { partial: true }).mockResolvedValue(jsonResponse(200, {}));

    await api.listTestSets();
    await api.getTestSet('ts1');
    await api.createTestSet({ name: 'A', language: 'en' });
    await api.importTestSet({ name: 'B', language: 'de', items: [{ question: 'q', expected_answer: 'a' }] });
    await api.updateTestSet('ts1', { name: 'C', language: 'de', description: null });
    await api.deleteTestSet('ts1');
    await api.addItem('ts1', { question: 'q', expected_answer: 'a', context: null });
    await api.updateItem('it1', { question: 'q2', expected_answer: 'a2' });
    await api.deleteItem('it1');
    await api.startRun('ts1', { provider: 'ollama', model: 'qwen3:8b' });
    await api.listRuns('ts1');
    await api.getRun('run1');

    const base = 'http://backend.test/api/evaluation';
    const calls = vi.mocked(fetch).mock.calls.map((_: unknown, index: number) => {
      const { url, method } = call(index);
      return `${method} ${url.replace(base, '')}`;
    });
    expect(calls).toEqual([
      'GET /test-sets',
      'GET /test-sets/ts1',
      'POST /test-sets',
      'POST /test-sets/import',
      'PUT /test-sets/ts1',
      'DELETE /test-sets/ts1',
      'POST /test-sets/ts1/items',
      'PUT /items/it1',
      'DELETE /items/it1',
      'POST /test-sets/ts1/runs',
      'GET /test-sets/ts1/runs',
      'GET /runs/run1',
    ]);

    expect(call(2).body).toEqual({ name: 'A', language: 'en' });
    expect(call(4).body).toEqual({ name: 'C', language: 'de', description: null });
    expect(call(9).body).toEqual({ provider: 'ollama', model: 'qwen3:8b' });
  });

  it('kein PATCH: alle Änderungen laufen über PUT (CORS erlaubt kein PATCH)', async () => {
    vi.mocked(fetch, { partial: true }).mockResolvedValue(jsonResponse(200, {}));
    await api.updateTestSet('ts1', { name: 'C', language: 'de' });
    await api.updateItem('it1', { question: 'q', expected_answer: 'a' });
    expect(call(0).method).toBe('PUT');
    expect(call(1).method).toBe('PUT');
  });

  it('gibt bei leerer Antwort leere Listen zurück', async () => {
    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true,
      status: 200,
      statusText: 'OK',
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(''),
    });
    expect(await api.listTestSets()).toEqual([]);
    expect(await api.listRuns('ts1')).toEqual([]);
  });

  it('wirft ApiError mit dem deutschen Text des Backends beim Starten', async () => {
    vi.mocked(fetch, { partial: true }).mockResolvedValue(
      jsonResponse(422, { detail: 'Das Test-Set enthält keine Fragen.' })
    );
    const error = await api.startRun('ts1', { provider: 'openai', model: 'gpt-4o-mini' }).catch((e) => e);
    expect(error).toBeInstanceOf(errors.ApiError);
    expect(mappers.getEvaluationErrorMessage(error)).toBe('Das Test-Set enthält keine Fragen.');
  });
});

describe('getEvaluationErrorMessage', () => {
  it('zeigt eigene 422-Texte des Backends direkt an', () => {
    const error = new ApiError('Dieses Modell ist auf diesem Server nicht freigegeben.', 422);
    expect(getEvaluationErrorMessage(error)).toBe(
      'Dieses Modell ist auf diesem Server nicht freigegeben.'
    );
  });

  it('übersetzt die Obergrenze von 100 Fragen', () => {
    const error = new ApiError('A test set can contain at most 100 items', 422);
    expect(getEvaluationErrorMessage(error)).toBe('Ein Test-Set darf höchstens 100 Fragen enthalten.');
  });

  it('zeigt keine englischen Pydantic-Meldungen', () => {
    const error = new ApiError('body.name: Value error, ...', 422, 'validation_error');
    expect(getEvaluationErrorMessage(error)).toBe(
      'Bitte prüfen Sie Ihre Eingaben und versuchen Sie es erneut.'
    );
  });

  it('meldet gelöschte Einträge verständlich', () => {
    expect(getEvaluationErrorMessage(new ApiError('Test set not found', 404))).toContain(
      'existiert nicht mehr'
    );
  });
});
