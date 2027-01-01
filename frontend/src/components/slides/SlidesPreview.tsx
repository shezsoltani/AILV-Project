import React, { useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Maximize, Minimize, RefreshCw } from 'lucide-react';
import logo from '../../assets/fh_logo.png';
import type { SlideDraft } from '../../types/slides';
import { useFullscreen } from '../../hooks/slides/useFullscreen';
import { useSlideFit } from '../../hooks/slides/useSlideFit';
import { FormattedText } from '../shared/FormattedText';
import { SlideContent } from './SlideContent';
import { getFrameClassName } from './slideFrame';
import { SlideThumbnail } from './SlideThumbnail';

// Presenter schicken Bild auf und Bild ab statt der Pfeiltasten.
const PREVIOUS_KEYS = ['ArrowLeft', 'PageUp'];
const NEXT_KEYS = ['ArrowRight', 'PageDown'];

interface SlidesPreviewProps {
  slides: SlideDraft[];
  deckTitle: string;
  isEditing?: boolean;
  onSlideChange?: (index: number, updatedSlide: SlideDraft) => void;
  onRegenerate?: (index: number) => void;
}

export const SlidesPreview: React.FC<SlidesPreviewProps> = ({
  slides, deckTitle, isEditing, onSlideChange, onRegenerate,
}) => {
  const [currentIndex, setCurrentIndex] = useState(0);
  const activeThumbRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const { isSupported: canPresent, isFullscreen, toggleFullscreen } = useFullscreen(stageRef);

  useEffect(
    function keepActiveThumbVisible() {
      const thumb = activeThumbRef.current;
      const filmstrip = thumb?.parentElement;
      if (!thumb || !filmstrip) return;
      // Kein scrollIntoView: das würde am Handy auch den Dialog verschieben.
      filmstrip.scrollTop = thumb.offsetTop - (filmstrip.clientHeight - thumb.offsetHeight) / 2;
      filmstrip.scrollLeft = thumb.offsetLeft - (filmstrip.clientWidth - thumb.offsetWidth) / 2;
    },
    [currentIndex]
  );

  useEffect(() => {
    if (slides.length === 0) {
      return;
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      // Deaktivieren der Tastatur-Navigation, wenn man tippt
      if (document.activeElement?.tagName === 'INPUT' || document.activeElement?.tagName === 'TEXTAREA') {
        return;
      }

      if (PREVIOUS_KEYS.includes(event.key)) {
        event.preventDefault();
        setCurrentIndex((index) => Math.max(index - 1, 0));
      }

      if (NEXT_KEYS.includes(event.key)) {
        event.preventDefault();
        setCurrentIndex((index) => Math.min(index + 1, slides.length - 1));
      }
    };

    window.addEventListener('keydown', handleKeyDown);

    return () => {
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [slides.length]);

  const currentSlide = slides[currentIndex];
  const frameRef = useSlideFit<HTMLDivElement>(currentSlide, isEditing);

  if (slides.length === 0) {
    return null;
  }

  const isFirstSlide = currentIndex === 0;
  const isLastSlide = currentIndex === slides.length - 1;
  const showNotes = isEditing || slides.some((slide) => slide.notes);
  const changeSlide = (slide: SlideDraft) => onSlideChange?.(currentIndex, slide);

  return (
    <section className={`slides-preview${showNotes ? ' slides-preview--with-notes' : ''}`} aria-label="Folien-Vorschau">
      <div ref={stageRef} className="slides-preview__stage" tabIndex={-1}>
      {onRegenerate && (
        <button
          className="secondary-button slides-preview__regenerate"
          type="button"
          onClick={() => onRegenerate(currentIndex)}
        >
          <RefreshCw aria-hidden="true" />
          Folie neu generieren
        </button>
      )}
      <div
        key={currentIndex}
        ref={frameRef}
        className={`slides-preview__frame ${getFrameClassName(currentSlide)} ${isEditing ? 'slides-preview__frame--editable' : ''}`}
        role="group"
        aria-roledescription="Folie"
        aria-label={`Folie ${currentIndex + 1} von ${slides.length}: ${currentSlide.title}`}
      >
        <SlideContent slide={currentSlide} onChange={isEditing ? changeSlide : undefined} />

        {currentSlide.slide_type !== 'title' && (
          <div className="slides-preview__footer" aria-hidden="true">
            {currentSlide.layout !== 'section' && (
              <>
                <img className="slides-preview__footer-logo" src={logo} alt="" />
                <span className="slides-preview__footer-title">{deckTitle}</span>
              </>
            )}
            <span className="slides-preview__footer-number">{currentIndex + 1}</span>
          </div>
        )}
      </div>

      <div className="slides-preview__nav">
        <button
          className="secondary-button"
          type="button"
          disabled={isFirstSlide}
          onClick={() => setCurrentIndex(currentIndex - 1)}
        >
          <ChevronLeft aria-hidden="true" />
          Zurück
        </button>
        <p className="slides-preview__counter">
          Folie {currentIndex + 1} von {slides.length}
        </p>
        <button
          className="secondary-button"
          type="button"
          disabled={isLastSlide}
          onClick={() => setCurrentIndex(currentIndex + 1)}
        >
          Weiter
          <ChevronRight aria-hidden="true" />
        </button>
        {canPresent && !isEditing && (
          <button
            className="secondary-button"
            type="button"
            onClick={toggleFullscreen}
            aria-label={isFullscreen ? 'Vollbild beenden' : 'Vollbild'}
          >
            {isFullscreen ? <Minimize aria-hidden="true" /> : <Maximize aria-hidden="true" />}
            <span className="slides-preview__fullscreen-label">{isFullscreen ? 'Vollbild beenden' : 'Vollbild'}</span>
          </button>
        )}
      </div>
      </div>

      <nav className="slides-preview__filmstrip" aria-label="Folienübersicht">
        {slides.map((slide, index) => (
          <div
            key={slide.position}
            ref={index === currentIndex ? activeThumbRef : undefined}
            className="slides-preview__thumb-item"
          >
            <button
              type="button"
              className="slides-preview__thumb-button"
              onClick={() => setCurrentIndex(index)}
              aria-label={`Zu Folie ${index + 1} springen`}
              aria-current={index === currentIndex ? 'true' : undefined}
            />
            <span className="slides-preview__thumb-number" aria-hidden="true">{index + 1}</span>
            <SlideThumbnail slide={slide} frameClassName={getFrameClassName(slide)} />
          </div>
        ))}
      </nav>

      {showNotes && (
        <aside className="slides-preview__notes" aria-label="Sprechernotizen">
          <h3 className="slides-preview__notes-title">Sprechernotizen</h3>
          {isEditing ? (
            <textarea
              className="slides-preview__input slides-preview__input--notes"
              aria-label="Notizen zu dieser Folie"
              value={currentSlide.notes ?? ''}
              onChange={(event) => changeSlide({ ...currentSlide, notes: event.target.value })}
            />
          ) : (
            <p><FormattedText text={currentSlide.notes || 'Zu dieser Folie gibt es keine Notizen.'} /></p>
          )}
        </aside>
      )}
    </section>
  );
};
