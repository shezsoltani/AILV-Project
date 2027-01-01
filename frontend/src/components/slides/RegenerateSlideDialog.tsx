import React, { useState } from 'react';
import { useSlideFit } from '../../hooks/slides/useSlideFit';
import { useSlideRegeneration } from '../../hooks/slides/useSlideRegeneration';
import { INSTRUCTION_MAX_LENGTH } from '../../types/collectionExtension';
import type { SlideDraft } from '../../types/slides';
import { ErrorBanner, Modal } from '../shared';
import { FormattedText } from '../shared/FormattedText';
import { SlideContent } from './SlideContent';
import { getFrameClassName } from './slideFrame';

interface SlideVersionProps {
  heading: string;
  slide: SlideDraft;
}

function SlideVersion({ heading, slide }: SlideVersionProps) {
  const frameRef = useSlideFit<HTMLDivElement>(slide);

  return (
    <section className="slide-comparison__version" aria-label={heading}>
      <h3 className="slide-comparison__heading">{heading}</h3>
      <div ref={frameRef} className={`slides-preview__frame ${getFrameClassName(slide)}`}>
        <SlideContent slide={slide} />
      </div>
      {slide.notes && (
        <div className="slide-comparison__notes">
          <h4 className="slides-preview__notes-title">Sprechernotizen</h4>
          <p><FormattedText text={slide.notes} /></p>
        </div>
      )}
    </section>
  );
}

interface RegenerateSlideDialogProps {
  deckId: string;
  slide: SlideDraft;
  onAccept: (slide: SlideDraft) => void;
  onClose: () => void;
}

export const RegenerateSlideDialog: React.FC<RegenerateSlideDialogProps> = ({ deckId, slide, onAccept, onClose }) => {
  const [instruction, setInstruction] = useState('');
  const { proposal, isGenerating, error, generate, discardProposal } = useSlideRegeneration(deckId, slide);

  if (proposal) {
    return (
      <Modal
        isOpen
        title="Bisherige und neue Folie vergleichen"
        onClose={onClose}
        closeOnOverlayClick={false}
        size="large"
        variant="result"
        labelledById="slide-comparison-title"
      >
        <div className="slide-comparison">
          <SlideVersion heading="Bisherige Folie" slide={slide} />
          <SlideVersion heading="Neue Fassung" slide={proposal} />
        </div>
        <div className="questions-modal-actions">
          <button type="button" className="secondary-button questions-modal-actions-start" onClick={onClose}>
            Verwerfen
          </button>
          <button type="button" className="secondary-button" onClick={discardProposal}>
            Anmerkung ändern
          </button>
          <button type="button" className="primary-button" onClick={() => onAccept(proposal)}>
            Übernehmen
          </button>
        </div>
      </Modal>
    );
  }

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    generate(instruction);
  };

  return (
    <Modal isOpen title="Folie neu generieren" onClose={onClose} closeOnOverlayClick={false}>
      <form onSubmit={handleSubmit} className="extend-collection-form">
        <div className="form-group">
          <label htmlFor="regenerate-slide-instruction" className="form-label">
            Was hat nicht gepasst? (optional)
          </label>
          <textarea
            id="regenerate-slide-instruction"
            className="form-textarea"
            rows={5}
            maxLength={INSTRUCTION_MAX_LENGTH}
            value={instruction}
            onChange={(event) => setInstruction(event.target.value)}
            placeholder="z. B. Zu abstrakt. Bitte als Vergleich in einer Tabelle."
            disabled={isGenerating}
            autoFocus
          />
          <span className="form-helper">
            Ohne Anmerkung behandelt die KI denselben Gedanken auf andere Weise. Die bisherige Folie bleibt, bis Sie die
            neue Fassung übernehmen.
          </span>
        </div>

        <ErrorBanner message={error} />

        <div className="questions-modal-actions">
          <button type="button" className="secondary-button" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" className="primary-button" disabled={isGenerating}>
            {isGenerating ? 'Wird generiert …' : 'Neu generieren'}
          </button>
        </div>
      </form>
    </Modal>
  );
};
