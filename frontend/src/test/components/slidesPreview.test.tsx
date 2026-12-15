import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { SlidesPreview } from '../../components/slides';
import type { SlideDraft } from '../../types/slides';

const mockSlides: SlideDraft[] = Array.from({ length: 12 }, (_, index) => ({
  position: index + 1,
  slide_type: 'content',
  title: `Titel Folie ${index + 1}`,
  bullets: [`Bullet ${index + 1}.1`, `Bullet ${index + 1}.2`],
  examples: [],
}));

describe('SlidesPreview Component', () => {
  it('startet auf Folie 1', () => {
    render(<SlidesPreview slides={mockSlides} />);

    expect(screen.getByText(/Folie 1 von 12/i)).toBeInTheDocument();
  });

  it('navigiert mit Weiter zur nächsten Folie', () => {
    render(<SlidesPreview slides={mockSlides} />);

    const nextButton = screen.getByRole('button', { name: /Weiter/i });

    fireEvent.click(nextButton);

    expect(screen.getByText(/Folie 2 von 12/i)).toBeInTheDocument();
  });

  it('navigiert mit Zurück zur vorherigen Folie', () => {
    render(<SlidesPreview slides={mockSlides} />);

    fireEvent.click(screen.getByRole('button', { name: /Weiter/i }));
    const previousButton = screen.getByRole('button', { name: /Zurück/i });
    fireEvent.click(previousButton);

    expect(screen.getByText(/Folie 1 von 12/i)).toBeInTheDocument();
  });

  it('deaktiviert Zurück auf der ersten Folie', () => {
    render(<SlidesPreview slides={mockSlides} />);

    expect(screen.getByRole('button', { name: /Zurück/i })).toBeDisabled();
  });

  it('deaktiviert Weiter auf der letzten Folie', () => {
    render(<SlidesPreview slides={mockSlides} />);

    const nextButton = screen.getByRole('button', { name: /Weiter/i });

    for (let index = 1; index < mockSlides.length; index += 1) {
      fireEvent.click(nextButton);
    }

    expect(screen.getByText(/Folie 12 von 12/i)).toBeInTheDocument();
    expect(nextButton).toBeDisabled();
  });

  it('navigiert mit Pfeiltasten', () => {
    render(<SlidesPreview slides={mockSlides} />);

    fireEvent.keyDown(window, { key: 'ArrowRight' });
    expect(screen.getByText(/Folie 2 von 12/i)).toBeInTheDocument();

    fireEvent.keyDown(window, { key: 'ArrowLeft' });
    expect(screen.getByText(/Folie 1 von 12/i)).toBeInTheDocument();
  });

  it('zeigt Titel und Bullets getrennt an', () => {
    render(<SlidesPreview slides={mockSlides} />);
  
    expect(screen.getByRole('heading', { name: 'Titel Folie 1' })).toHaveClass('slides-preview__title');
    expect(screen.getByRole('list')).toHaveClass('slides-preview__bullets');
    expect(screen.getByText('Bullet 1.1')).toBeInTheDocument();
  });

  it('zeigt bei Bullet-Folien weder Absatz noch Freitextfeld', () => {
    render(<SlidesPreview slides={mockSlides} isEditing />);

    expect(document.querySelector('.slides-preview__body-text')).toBeNull();
    expect(screen.queryByLabelText('Freitext')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: '+ Punkt hinzufügen' })).toBeInTheDocument();
  });
});

describe('SlidesPreview Component – Freitext', () => {
  const freetextSlides: SlideDraft[] = [
    {
      position: 1,
      slide_type: 'content',
      title: 'Freitextfolie',
      bullets: [],
      body_text: 'Erster Absatz.\nZweiter Absatz.',
      examples: ['Ein Beispiel'],
    },
  ];

  it('zeigt body_text als Absatz statt der Bullet-Liste', () => {
    render(<SlidesPreview slides={freetextSlides} />);

    const paragraph = document.querySelector('.slides-preview__body-text');
    expect(paragraph?.tagName).toBe('P');
    expect(paragraph?.textContent).toBe('Erster Absatz.\nZweiter Absatz.');
    expect(document.querySelector('.slides-preview__bullets')).toBeNull();
    expect(screen.getByText('Ein Beispiel')).toBeInTheDocument();
  });

  it('zeigt im Bearbeitungsmodus ein Textfeld ohne „Punkt hinzufügen“', () => {
    render(<SlidesPreview slides={freetextSlides} isEditing />);

    expect(screen.getByLabelText('Freitext')).toHaveValue('Erster Absatz.\nZweiter Absatz.');
    expect(screen.queryByRole('button', { name: /Punkt hinzufügen/ })).not.toBeInTheDocument();
  });

  it('ruft onSlideChange mit neuem body_text auf', () => {
    const onSlideChange = vi.fn();
    render(<SlidesPreview slides={freetextSlides} isEditing onSlideChange={onSlideChange} />);

    fireEvent.change(screen.getByLabelText('Freitext'), { target: { value: 'Neuer Text' } });

    expect(onSlideChange).toHaveBeenCalledWith(0, {
      ...freetextSlides[0],
      body_text: 'Neuer Text',
    });
  });
});