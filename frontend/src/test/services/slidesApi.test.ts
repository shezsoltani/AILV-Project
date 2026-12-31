import { beforeEach, describe, expect, it, vi } from 'vitest';
import { generateSlides, listDecks, getDeck, updateDeck, finalizeSlides, setDeckCourses } from '../../services/slidesApi';

describe('slidesApi', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn());
    localStorage.clear();
  });

  function mockJsonResponse(body: unknown) {
    vi.mocked(fetch, { partial: true }).mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers([['content-type', 'application/json']]),
      text: () => Promise.resolve(JSON.stringify(body)),
    });
  }

  it('generateSlides startet die asynchrone Generierung per POST und liefert job_id', async () => {
    const mockResponse = {
      job_id: 'slides-job-1',
      status: 'pending',
    };

    mockJsonResponse(mockResponse);

    const result = await generateSlides({
      topic: 'Neuronale Netze',
      slideCount: 5,
      language: 'de',
      contentMode: 'bullets',
    });

    expect(result).toEqual(mockResponse);
    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/slides/generate'),
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          topic: 'Neuronale Netze',
          language: 'de',
          slide_count: 5,
          content_mode: 'bullets',
          provider: 'openai',
        }),
      }),
    );
  });

  it('generateSlides verknüpft das hochgeladene PDF mit dem Auftrag', async () => {
    mockJsonResponse({ job_id: 'slides-job-3', status: 'pending' });

    await generateSlides({
      topic: 'Neuronale Netze', slideCount: 5, language: 'de', contentMode: 'bullets',
      uploadContext: 'Text', uploadDocumentId: 'doc-1',
    });

    const body = JSON.parse(vi.mocked(fetch).mock.calls[0][1]?.body as string);
    expect(body).toMatchObject({ upload_context: 'Text', upload_document_id: 'doc-1' });
  });

  it('generateSlides sendet gewählten Anbieter und Modell mit (SCRUM-71)', async () => {
    mockJsonResponse({ job_id: 'slides-job-2', status: 'pending' });

    await generateSlides({
      topic: 'Neuronale Netze',
      slideCount: 5,
      language: 'de',
      contentMode: 'bullets',
      provider: 'ollama',
      model: 'qwen3:8b',
    });

    const body = JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body));
    expect(body.provider).toBe('ollama');
    expect(body.model).toBe('qwen3:8b');
  });

  it('generateSlides sendet den Freitext-Modus als content_mode', async () => {
    mockJsonResponse({ job_id: 'slides-job-3', status: 'pending' });

    await generateSlides({
      topic: 'Neuronale Netze',
      slideCount: 5,
      language: 'de',
      contentMode: 'freetext',
    });

    const body = JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body));
    expect(body.content_mode).toBe('freetext');
  });

  it('listDecks lädt archivierte Foliendecks', async () => {
    const mockResponse = {
      decks: [
        {
          id: 'deck-1',
          request_id: 'req-1',
          name: 'Neuronale Netze',
          created_at: '2026-01-10T10:00:00Z',
          slide_count: 3,
        },
      ],
    };

    mockJsonResponse(mockResponse);

    const result = await listDecks();

    expect(result).toEqual(mockResponse);
    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/slides/archive'),
      expect.objectContaining({ method: 'GET' }),
    );
  });

  it('finalizeSlides sendet die optionale LV-Auswahl', async () => {
    mockJsonResponse({ deck_id: 'deck-1', saved_slides_count: 2, course_ids: ['course-a'] });
    await finalizeSlides({ request_id: 'req-1', name: 'Deck', course_ids: ['course-a'] });
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/api/slides/finalize'), expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ request_id: 'req-1', name: 'Deck', course_ids: ['course-a'] }),
    }));
  });

  it('finalizeSlides sendet bearbeitete Folien mit', async () => {
    mockJsonResponse({ deck_id: 'deck-1', saved_slides_count: 1 });
    const slides = [{ position: 1, slide_type: 'content', title: 'Neu', bullets: ['a'], examples: [] }];
    await finalizeSlides({ request_id: 'req-1', name: 'Deck', slides });
    expect(JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body)).slides).toEqual(slides);
  });

  it('setDeckCourses ersetzt die Deck-Zuordnung per PUT', async () => {
    mockJsonResponse({ deck_id: 'deck-1', course_ids: [] });
    await setDeckCourses('deck-1', []);
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/api/slides/archive/deck-1/courses'), expect.objectContaining({
      method: 'PUT',
      body: JSON.stringify({ course_ids: [] }),
    }));
  });

  it('getDeck lädt Deck-Details aus dem Archiv', async () => {
    const mockResponse = {
      id: 'deck-1',
      request_id: 'req-1',
      name: 'Neuronale Netze',
      created_at: '2026-01-10T10:00:00Z',
      slides: [],
    };

    mockJsonResponse(mockResponse);

    const result = await getDeck('deck-1');

    expect(result).toEqual(mockResponse);
    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/slides/archive/deck-1'),
      expect.objectContaining({ method: 'GET' }),
    );
  });

  it('updateDeck speichert bearbeitete Folien im Archiv', async () => {
    const slides = [
      {
        position: 1,
        slide_type: 'title',
        title: 'Titel',
        bullets: [],
        body_text: 'Fließtext der Folie.',
        examples: [],
      },
    ];
    const mockResponse = {
      id: 'deck-1',
      request_id: 'req-1',
      name: 'Neuronale Netze',
      created_at: '2026-01-10T10:00:00Z',
      slides: [],
    };

    mockJsonResponse(mockResponse);

    await updateDeck('deck-1', slides);

    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/slides/archive/deck-1'),
      expect.objectContaining({
        method: 'PUT',
        body: JSON.stringify({ slides }),
      }),
    );
  });
});
