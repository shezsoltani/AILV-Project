import { describe, it, expect, vi, beforeEach } from 'vitest';
import {
  generateQuestions,
  getArchiveTopics,
  getArchiveQuestions,
  updateArchiveQuestions,
} from '../../services/questionsApi';
import { loginUser } from '../../services/authApi';

describe('API Services', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn());
    localStorage.clear();
  });

  const validFormValues = {
    topic: 'React',
    language: 'de' as const,
    count: 5,
    types: ['MCQ' as const],
    difficultyDistribution: { easy: 40, medium: 40, hard: 20 },
    course_ids: [] as string[]
  };

  it('generateQuestions sollte den richtigen Endpunkt mit POST aufrufen und job_id zurueckgeben', async () => {
    const mockResponse = {
      job_id: 'job-123',
      status: 'pending',
    };

    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(JSON.stringify(mockResponse)),
    });

    const result = await generateQuestions(validFormValues);

    expect(result).toEqual(mockResponse);
    expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/generate'),
        expect.objectContaining({
          method: 'POST',
        })
    );
  });


  it('generateQuestions verknüpft das hochgeladene PDF mit dem Auftrag', async () => {
    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true,
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(JSON.stringify({ job_id: 'job-1', status: 'pending' })),
    });

    await generateQuestions({ ...validFormValues, uploadContext: 'Text', uploadDocumentId: 'doc-1' });

    const body = JSON.parse(vi.mocked(fetch).mock.calls[0][1]?.body as string);
    expect(body).toMatchObject({ upload_context: 'Text', upload_document_id: 'doc-1' });
  });

  it('generateQuestions übergibt keine LV als leere Liste', async () => {
    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true, status: 200,
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(JSON.stringify({ job_id: 'job-1' })),
    });

    await generateQuestions(validFormValues);
    const payload = JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body));
    expect(payload.course_ids).toEqual([]);
  });

  it('generateQuestions übergibt eine oder mehrere ausgewählte LV-IDs', async () => {
    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true, status: 200,
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(JSON.stringify({ job_id: 'job-1' })),
    });

    await generateQuestions({ ...validFormValues, course_ids: ['lv-1', 'lv-2'] });
    const payload = JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body));
    expect(payload.course_ids).toEqual(['lv-1', 'lv-2']);
  });

  it('sollte den gespeicherten Token automatisch als Authorization-Header mitsenden', async () => {
    const mockResponse = {
      job_id: 'job-123',
      status: 'pending',
    };

    localStorage.setItem('authToken', 'mein-token');

    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(JSON.stringify(mockResponse)),
    });

    await generateQuestions(validFormValues);

    const requestOptions = vi.mocked(fetch).mock.calls[0][1];
    const headers = new Headers(requestOptions?.headers);

    expect(headers.get('Authorization')).toBe('Bearer mein-token');
  });

  it('loginUser sendet keinen alten Token mit', async () => {
    localStorage.setItem('authToken', 'alter-token');
    const fetchMock = vi.fn().mockResolvedValue(new Response('{}', { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);

    await loginUser('emma', 'geheim');

    expect(fetchMock.mock.calls[0][1].headers.get('Authorization')).toBeNull();
  });

  it('loginUser sollte den Login-Endpunkt mit Benutzername und Passwort aufrufen', async () => {
    const mockResponse = {
      access_token: 'jwt-token',
      token_type: 'bearer',
    };

    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(JSON.stringify(mockResponse)),
    });

    const result = await loginUser('max', 'geheim');

    expect(result.access_token).toBe('jwt-token');
    expect(fetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/auth/login'),
        expect.objectContaining({
          method: 'POST',
          body: JSON.stringify({
            username: 'max',
            password: 'geheim',
          }),
        })
    );

    const requestOptions = vi.mocked(fetch).mock.calls[0][1];
    const headers = new Headers(requestOptions?.headers);

    expect(headers.get('Authorization')).toBeNull();
  });

  it('sollte einen Fehler werfen, wenn der Server mit 500 antwortet', async () => {
    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: false,
      status: 500,
      statusText: 'Internal Server Error',
      headers: new Headers(),
      text: () => Promise.resolve('Server kaputt'),
    });

    // Wir suchen nur nach dem Hauptteil der Fehlermeldung per Regex.
    // Das 'i' am Ende steht für case-insensitive (Groß-/Kleinschreibung egal).
    await expect(generateQuestions(validFormValues)).rejects.toThrow(/Server kaputt/i);
  });

  it('getArchiveTopics lädt archivierte Themen', async () => {
    const mockResponse = {
      topics: [
        {
          request_id: 'req-1',
          topic: 'Datenbanken',
          language: 'de',
          question_count: 2,
          types: ['SCQ'],
          created_at: '2026-01-10T10:00:00Z',
          finalized_at: '2026-01-10T11:00:00Z',
        },
      ],
    };

    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(JSON.stringify(mockResponse)),
    });

    const result = await getArchiveTopics();

    expect(result).toEqual(mockResponse);
    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/archive/topics'),
      expect.objectContaining({ method: 'GET' }),
    );
  });

  it('getArchiveQuestions lädt Fragen eines Archiv-Themas', async () => {
    const mockResponse = {
      request_id: 'req-1',
      topic: 'Datenbanken',
      language: 'de',
      questions: [
        {
          id: 'q1',
          question: 'Was ist ein Primärschlüssel?',
          type: 'SHORT_ANSWER',
          difficulty: 'easy',
          answer: 'UUID',
        },
      ],
    };

    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(JSON.stringify(mockResponse)),
    });

    const result = await getArchiveQuestions('req-1');

    expect(result).toEqual(mockResponse);
    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/archive/req-1/questions'),
      expect.objectContaining({ method: 'GET' }),
    );
  });

  it('updateArchiveQuestions speichert bearbeitete Fragen', async () => {
    const questions = [
      {
        id: 'q1',
        question: 'Was ist ein Primärschlüssel?',
        type: 'SHORT_ANSWER' as const,
        difficulty: 'easy' as const,
        answer: 'Neue Antwort',
      },
    ];
    const mockResponse = {
      request_id: 'req-1',
      topic: 'Datenbanken',
      language: 'de',
      questions,
    };

    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(JSON.stringify(mockResponse)),
    });

    const result = await updateArchiveQuestions('req-1', questions);

    expect(result).toEqual(mockResponse);
    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/archive/req-1/questions'),
      expect.objectContaining({ method: 'PUT' }),
    );
  });

  it('getArchiveTopics sollte Filterparameter course_id und unassigned korrekt in der URL übergeben', async () => {
    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(JSON.stringify({ topics: [] })),
    });

    await getArchiveTopics('algebra', { courseIds: ['id-1', 'id-2'] });

    const calledUrl = vi.mocked(fetch).mock.calls[0][0];
    expect(calledUrl).toContain('q=algebra');
    expect(calledUrl).toContain('course_id=id-1');
    expect(calledUrl).toContain('course_id=id-2');

    await getArchiveTopics(undefined, { unassigned: true });
    const calledUrlUnassigned = vi.mocked(fetch).mock.calls[1][0];
    expect(calledUrlUnassigned).toContain('unassigned=true');
  });

  it('getArchiveQuestions sollte Filterparameter an den Fragen-Endpunkt anhängen', async () => {
    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(JSON.stringify({ questions: [] })),
    });

    await getArchiveQuestions('req-1', { courseIds: ['id-1'] });

    const calledUrl = vi.mocked(fetch).mock.calls[0][0];
    expect(calledUrl).toContain('/api/archive/req-1/questions?course_id=id-1');
  });
});
