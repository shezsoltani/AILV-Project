import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { toggleCourse } from '../coursePicker';
import { describe, expect, it, vi } from 'vitest';
import { SlidesSaveDialog } from '../../components/slides/SlidesSaveDialog';
import * as coursesApi from '../../services/coursesApi';

vi.mock('../../services/coursesApi', () => ({ listCourses: vi.fn() }));

const NO_COURSES: string[] = [];

describe('SlidesSaveDialog – LV-Auswahl', () => {
  it('lädt mehrere LVs und übergibt die Auswahl beim Speichern', async () => {
    vi.mocked(coursesApi.listCourses).mockResolvedValue([
      { id: 'course-a', name: 'Algorithmen', created_at: '', question_count: 0 },
      { id: 'course-b', name: 'Datenbanken', created_at: '', question_count: 0 },
    ]);
    const onSave = vi.fn();
    render(<SlidesSaveDialog isOpen onClose={vi.fn()} onSave={onSave} defaultTopic="Grundlagen" defaultCourseIds={NO_COURSES} />);

    await toggleCourse('Algorithmen');
    await toggleCourse('Datenbanken');
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));

    await waitFor(() => expect(onSave).toHaveBeenCalledWith('Grundlagen', ['course-a', 'course-b']));
  });

  it('zeigt einen verständlichen Hinweis und erlaubt Speichern ohne Zuordnung bei Ladefehler', async () => {
    vi.mocked(coursesApi.listCourses).mockRejectedValue(new Error('offline'));
    const onSave = vi.fn();
    render(<SlidesSaveDialog isOpen onClose={vi.fn()} onSave={onSave} defaultTopic="Grundlagen" defaultCourseIds={NO_COURSES} />);

    expect(await screen.findByRole('alert')).toHaveTextContent('offline');
    fireEvent.click(screen.getByRole('button', { name: 'Speichern' }));
    expect(onSave).toHaveBeenCalledWith('Grundlagen', []);
  });
});
