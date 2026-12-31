import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { toggleCourse } from '../coursePicker';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { SlidesDeckDetailPage } from '../../pages/slides/SlidesDeckDetailPage';
import * as slidesHook from '../../hooks/slides/useDeckDetail';
import * as coursesApi from '../../services/coursesApi';
import * as slidesApi from '../../services/slidesApi';
import type { DeckSlideItem } from '../../types/slides';

vi.mock('../../hooks/slides/useDeckDetail', () => ({ useDeckDetail: vi.fn() }));
vi.mock('../../services/coursesApi', () => ({ listCourses: vi.fn() }));
vi.mock('../../services/slidesApi', () => ({
  getDeck: vi.fn(), updateDeck: vi.fn(), deleteDeck: vi.fn(), setDeckCourses: vi.fn(),
  regenerateSlide: vi.fn(),
}));

function renderDeckPage() {
  const router = createMemoryRouter(
    [
      { path: '/slides/archive', element: <p>Folienarchiv</p> },
      { path: '/slides/archive/:deckId', element: <SlidesDeckDetailPage /> },
    ],
    { initialEntries: ['/slides/archive/deck-1'] },
  );
  return render(<RouterProvider router={router} />);
}

describe('SlidesDeckDetailPage – LV-Zuordnung', () => {
  const handleUpdateCourses = vi.fn();
  const deck = {
    id: 'deck-1', request_id: 'req-1', name: 'Grundlagen', created_at: null,
    course_ids: [], slides: [],
  };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(coursesApi.listCourses).mockResolvedValue([
      { id: 'course-a', name: 'Algorithmen', created_at: '', question_count: 0 },
    ]);
    vi.mocked(slidesHook.useDeckDetail).mockReturnValue({
      deck, isLoading: false, error: null, isDeleteDialogOpen: false, isDeleting: false,
      isUpdating: false, updateSuccess: false, setIsDeleteDialogOpen: vi.fn(),
      handleDeleteConfirm: vi.fn(), handleUpdateDeck: vi.fn(), handleUpdateCourses,
      handleRename: vi.fn(), handleBack: vi.fn(),
    });
  });

  it('bietet die Unterlage nur an, wenn das PDF gespeichert ist', () => {
    const { unmount } = renderDeckPage();
    expect(screen.queryByRole('button', { name: /^Unterlage/ })).not.toBeInTheDocument();
    unmount();

    vi.mocked(slidesHook.useDeckDetail).mockReturnValue({
      ...slidesHook.useDeckDetail('deck-1'), deck: { ...deck, document_name: 'skript.pdf' },
    });
    renderDeckPage();
    expect(screen.getByRole('button', { name: 'Unterlage skript.pdf herunterladen' })).toBeInTheDocument();
  });

  it('zeigt die Zuordnung und speichert eine geänderte Auswahl', async () => {
    renderDeckPage();

    const dialog = screen.getByRole('dialog');
    expect(within(dialog).getByText('Allgemein')).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole('button', { name: 'LV-Zuordnung ändern' }));
    await toggleCourse('Algorithmen', dialog);
    fireEvent.click(within(dialog).getByRole('button', { name: 'Speichern' }));

    await waitFor(() => expect(handleUpdateCourses).toHaveBeenCalledWith(['course-a']));
  });

  it('behält Text, Folienart und Notizen nach Abbrechen und erneutem Speichern', async () => {
    const handleUpdateDeck = vi.fn();
    const slide = {
      id: 'slide-1', position: 1, slide_type: 'content', title: 'Freitextfolie',
      bullets: [], body_text: 'Originaltext', examples: [], created_at: null,
      layout: 'question' as const, columns: [], notes: 'Lösung erklären',
    };
    vi.mocked(slidesHook.useDeckDetail).mockReturnValue({
      ...slidesHook.useDeckDetail('deck-1'),
      deck: { ...deck, slides: [slide] },
      handleUpdateDeck,
    });
    renderDeckPage();

    fireEvent.click(screen.getByRole('button', { name: /bearbeiten/i }));
    fireEvent.change(screen.getByLabelText('Text'), { target: { value: 'Verworfen' } });
    fireEvent.click(screen.getByRole('button', { name: 'Abbrechen' }));
    expect(within(screen.getByRole('group')).getByText('Originaltext')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /bearbeiten/i }));
    fireEvent.click(screen.getByRole('button', { name: 'Änderungen speichern' }));
    await waitFor(() => expect(handleUpdateDeck).toHaveBeenCalledWith([
      expect.objectContaining({ body_text: 'Originaltext', layout: 'question', notes: 'Lösung erklären' }),
    ]));
  });
});

describe('SlidesDeckDetailPage – ungespeicherte Änderungen', () => {
  const slide: DeckSlideItem = {
    id: 'slide-1', position: 1, slide_type: 'content', title: 'Einführung',
    bullets: [], body_text: 'Originaltext', examples: [], created_at: null,
  };
  const deck = {
    id: 'deck-1', request_id: 'req-1', name: 'Grundlagen', created_at: null, course_ids: [], slides: [slide],
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    const { useDeckDetail } = await vi.importActual<typeof slidesHook>('../../hooks/slides/useDeckDetail');
    vi.mocked(slidesHook.useDeckDetail).mockImplementation(useDeckDetail);
    vi.mocked(coursesApi.listCourses).mockResolvedValue([]);
    vi.mocked(slidesApi.getDeck).mockResolvedValue(deck);
    vi.mocked(slidesApi.updateDeck).mockResolvedValue({ ...deck, slides: [{ ...slide, body_text: 'Neuer Text' }] });
  });

  it('speichert eine neu generierte Folie erst mit dem Deck', async () => {
    vi.mocked(slidesApi.regenerateSlide).mockResolvedValue({
      position: 1, slide_type: 'content', title: 'Neue Fassung', bullets: [], body_text: 'Neuer Text', examples: [],
    });
    renderDeckPage();
    expect(await screen.findByRole('button', { name: 'Folien bearbeiten' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Folie neu generieren' })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Folien bearbeiten' }));
    fireEvent.click(screen.getByRole('button', { name: 'Folie neu generieren' }));
    fireEvent.click(screen.getByRole('button', { name: 'Neu generieren' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Übernehmen' }));

    expect(screen.getByLabelText('Folientitel')).toHaveValue('Neue Fassung');
    expect(slidesApi.updateDeck).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Änderungen speichern' }));
    await waitFor(() => expect(slidesApi.updateDeck).toHaveBeenCalledWith(
      'deck-1', [expect.objectContaining({ title: 'Neue Fassung' })],
    ));
  });

  async function openEditedDeck() {
    renderDeckPage();
    fireEvent.click(await screen.findByRole('button', { name: 'Folien bearbeiten' }));
    fireEvent.change(screen.getByLabelText('Freitext'), { target: { value: 'Neuer Text' } });
  }

  const closeActions: [string, () => void][] = [
    ['„Schließen“', () => fireEvent.click(screen.getByRole('button', { name: 'Schließen' }))],
    ['Escape', () => fireEvent.keyDown(document.body, { key: 'Escape' })],
    ['Klick neben das Modal', () => fireEvent.click(screen.getByRole('dialog', { name: 'Grundlagen' }))],
  ];

  it.each(closeActions)('schließt ohne Änderungen direkt: %s', async (_name, close) => {
    renderDeckPage();
    fireEvent.click(await screen.findByRole('button', { name: 'Folien bearbeiten' }));
    close();

    expect(await screen.findByText('Folienarchiv')).toBeInTheDocument();
  });

  it.each(closeActions)('fragt nach und behält Änderungen mit „Weiter bearbeiten“: %s', async (_name, close) => {
    await openEditedDeck();
    close();

    fireEvent.click(await screen.findByRole('button', { name: 'Weiter bearbeiten' }));
    expect(screen.queryByText('Änderungen verwerfen?')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Freitext')).toHaveValue('Neuer Text');
  });

  it('verlässt die Seite nach „Verwerfen“', async () => {
    await openEditedDeck();
    fireEvent.click(screen.getByRole('button', { name: 'Schließen' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Verwerfen' }));

    expect(await screen.findByText('Folienarchiv')).toBeInTheDocument();
  });

  it('warnt beim Schließen des Tabs nur bei Änderungen', async () => {
    const closeTab = () => fireEvent(window, new Event('beforeunload', { cancelable: true }));
    renderDeckPage();
    fireEvent.click(await screen.findByRole('button', { name: 'Folien bearbeiten' }));
    expect(closeTab()).toBe(true);

    fireEvent.change(screen.getByLabelText('Freitext'), { target: { value: 'Neuer Text' } });
    expect(closeTab()).toBe(false);
  });

  it('fragt nach dem Speichern nicht mehr nach', async () => {
    await openEditedDeck();
    fireEvent.click(screen.getByRole('button', { name: 'Änderungen speichern' }));
    await screen.findByRole('button', { name: 'Folien bearbeiten' });
    fireEvent.click(screen.getByRole('button', { name: 'Schließen' }));

    expect(await screen.findByText('Folienarchiv')).toBeInTheDocument();
  });
});
