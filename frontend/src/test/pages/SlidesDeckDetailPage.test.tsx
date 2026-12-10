import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { SlidesDeckDetailPage } from '../../pages/slides/SlidesDeckDetailPage';
import * as slidesHook from '../../hooks/slides/useDeckDetail';
import * as coursesApi from '../../services/coursesApi';

vi.mock('../../hooks/slides/useDeckDetail', () => ({ useDeckDetail: vi.fn() }));
vi.mock('../../services/coursesApi', () => ({ listCourses: vi.fn() }));

describe('SlidesDeckDetailPage – LV-Zuordnung', () => {
  const handleUpdateCourses = vi.fn();
  const deck = {
    id: 'deck-1', request_id: 'req-1', name: 'Grundlagen', created_at: null,
    course_ids: [], slides: [],
  };

  beforeEach(() => {
    vi.clearAllMocks();
    (coursesApi.listCourses as any).mockResolvedValue([
      { id: 'course-a', name: 'Algorithmen', created_at: '', question_count: 0 },
    ]);
    (slidesHook.useDeckDetail as any).mockReturnValue({
      deck, isLoading: false, error: null, isDeleteDialogOpen: false, isDeleting: false,
      isUpdating: false, updateSuccess: false, setIsDeleteDialogOpen: vi.fn(),
      handleDeleteConfirm: vi.fn(), handleUpdateDeck: vi.fn(), handleUpdateCourses,
      handleBack: vi.fn(),
    });
  });

  it('zeigt die Zuordnung und speichert eine geänderte Auswahl', async () => {
    render(<MemoryRouter initialEntries={['/slides/archive/deck-1']}><Routes>
      <Route path="/slides/archive/:deckId" element={<SlidesDeckDetailPage />} />
    </Routes></MemoryRouter>);

    expect(screen.getByText('Allgemein')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'LV-Zuordnung ändern' }));
    fireEvent.click(await screen.findByLabelText('Algorithmen'));
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));

    await waitFor(() => expect(handleUpdateCourses).toHaveBeenCalledWith(['course-a']));
  });
});
