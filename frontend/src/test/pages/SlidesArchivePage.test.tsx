import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { SlidesArchivePage } from '../../pages/slides/SlidesArchivePage';
import * as slidesApi from '../../services/slidesApi';
import * as coursesApi from '../../services/coursesApi';

vi.mock('../../services/slidesApi', () => ({
  listDecks: vi.fn(),
  deleteDeck: vi.fn(),
}));
vi.mock('../../services/coursesApi', () => ({ listCourses: vi.fn() }));

const mockDeck = {
  id: 'deck-1',
  request_id: 'req-slides-1',
  name: 'Neuronale Netze',
  created_at: '2026-01-10T10:00:00Z',
  slide_count: 3,
};

function renderPage() {
  return render(
    <MemoryRouter>
      <SlidesArchivePage />
    </MemoryRouter>,
  );
}

describe('SlidesArchivePage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(coursesApi.listCourses).mockResolvedValue([{ id: 'course-a', name: 'Algorithmen', created_at: '', question_count: 0 }]);
  });

  it('lädt und zeigt archivierte Foliendecks an', async () => {
    vi.mocked(slidesApi.listDecks).mockResolvedValue({ decks: [mockDeck] });

    renderPage();

    expect(screen.getByText(/Foliendecks werden geladen/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText('Neuronale Netze')).toBeInTheDocument();
    });

    expect(screen.getByText(/3 Folien/i)).toBeInTheDocument();
    expect(slidesApi.listDecks).toHaveBeenCalled();
  });

  it('zeigt Empty-State, wenn keine Decks vorhanden sind', async () => {
    vi.mocked(slidesApi.listDecks).mockResolvedValue({ decks: [] });

    renderPage();

    await waitFor(() => {
      expect(screen.getByText(/Noch keine Foliendecks gespeichert/i)).toBeInTheDocument();
    });
  });

  it('stellt Ladefehler sichtbar dar', async () => {
    vi.mocked(slidesApi.listDecks).mockRejectedValue(
      new Error('Foliendecks konnten nicht geladen werden.'),
    );

    renderPage();

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        /Foliendecks konnten nicht geladen werden/i,
      );
    });
  });

  it('filtert Decks nach LV und nach ohne LV', async () => {
    vi.mocked(slidesApi.listDecks).mockResolvedValue({ decks: [
      { ...mockDeck, course_ids: ['course-a'] },
      { ...mockDeck, id: 'deck-general', name: 'Allgemeines Deck', course_ids: [] },
    ] });
    renderPage();
    await screen.findByText('Neuronale Netze');

    fireEvent.click(screen.getByRole('button', { name: 'Algorithmen' }));
    expect(screen.getByText('Neuronale Netze')).toBeInTheDocument();
    expect(screen.queryByText('Allgemeines Deck')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Ohne LV / Allgemein' }));
    expect(screen.getByText('Allgemeines Deck')).toBeInTheDocument();
    expect(screen.queryByText('Neuronale Netze')).not.toBeInTheDocument();
  });
});
