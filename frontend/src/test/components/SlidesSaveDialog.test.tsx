import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { SlidesSaveDialog } from '../../components/slides/SlidesSaveDialog';
import * as coursesApi from '../../services/coursesApi';

vi.mock('../../services/coursesApi', () => ({ listCourses: vi.fn() }));

describe('SlidesSaveDialog – LV-Auswahl', () => {
  it('lädt mehrere LVs und übergibt die Auswahl beim Speichern', async () => {
    (coursesApi.listCourses as any).mockResolvedValue([
      { id: 'course-a', name: 'Algorithmen', created_at: '', question_count: 0 },
      { id: 'course-b', name: 'Datenbanken', created_at: '', question_count: 0 },
    ]);
    const onSave = vi.fn();
    render(<SlidesSaveDialog isOpen onClose={vi.fn()} onSave={onSave} defaultTopic="Grundlagen" />);

    fireEvent.click(await screen.findByLabelText('Algorithmen'));
    fireEvent.click(screen.getByLabelText('Datenbanken'));
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));

    await waitFor(() => expect(onSave).toHaveBeenCalledWith('Grundlagen', ['course-a', 'course-b']));
  });

  it('zeigt einen verständlichen Hinweis und erlaubt Speichern ohne Zuordnung bei Ladefehler', async () => {
    (coursesApi.listCourses as any).mockRejectedValue(new Error('offline'));
    const onSave = vi.fn();
    render(<SlidesSaveDialog isOpen onClose={vi.fn()} onSave={onSave} defaultTopic="Grundlagen" />);

    expect(await screen.findByRole('alert')).toHaveTextContent('offline');
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));
    expect(onSave).toHaveBeenCalledWith('Grundlagen', []);
  });
});
