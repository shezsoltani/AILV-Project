// src/components/archive/ExtendCollectionDialog.tsx
// Dialog "Weitere Fragen generieren": Anzahl wählen, übernommene Parameter ansehen, Job starten.

import { useEffect, useState } from 'react';
import { Modal } from '../shared/Modal';
import {
  DEFAULT_EXTENSION_COUNT,
  useCollectionExtension,
  validateExtensionCount,
} from '../../hooks/questions/useCollectionExtension';
import {
  EXTENSION_COUNT_MAX,
  EXTENSION_COUNT_MIN,
} from '../../types/collectionExtension';

interface ExtendCollectionDialogProps {
  isOpen: boolean;
  requestId: string;
  onClose: () => void;
}

export function ExtendCollectionDialog({ isOpen, requestId, onClose }: ExtendCollectionDialogProps) {
  const {
    parameters,
    isLoadingParameters,
    isStarting,
    error,
    loadParameters,
    start,
    resetError,
  } = useCollectionExtension(requestId);
  const [countInput, setCountInput] = useState(String(DEFAULT_EXTENSION_COUNT));

  useEffect(() => {
    if (!isOpen) return;
    setCountInput(String(DEFAULT_EXTENSION_COUNT));
    resetError();
    void loadParameters();
  }, [isOpen, loadParameters, resetError]);

  const validationError = validateExtensionCount(countInput);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (validationError || isStarting) return;
    if (await start(Number(countInput))) {
      onClose();
    }
  }

  return (
    <Modal
      isOpen={isOpen}
      title="Weitere Fragen generieren"
      onClose={onClose}
      closeOnOverlayClick={!isStarting}
      closeOnEscape={!isStarting}
    >
      <form onSubmit={handleSubmit} className="extend-collection-form">
        <div className="form-group">
          <label htmlFor="extend-count" className="form-label">
            Anzahl neuer Fragen ({EXTENSION_COUNT_MIN}–{EXTENSION_COUNT_MAX})
          </label>
          <input
            id="extend-count"
            type="number"
            className={`form-input${validationError ? ' form-input--error' : ''}`}
            min={EXTENSION_COUNT_MIN}
            max={EXTENSION_COUNT_MAX}
            step={1}
            value={countInput}
            onChange={(event) => {
              setCountInput(event.target.value);
              resetError();
            }}
            disabled={isStarting}
            autoFocus
          />
          {validationError && <span className="form-error-message">{validationError}</span>}
        </div>

        <section aria-label="Übernommene Parameter" className="extend-collection-parameters">
          <h3>Übernommene Parameter</h3>
          {isLoadingParameters && <p>Parameter werden geladen…</p>}
          {parameters && (
            <ul>
              <li>Thema: {parameters.topic}</li>
              <li>Sprache: {parameters.language}</li>
              <li>Fragetypen: {parameters.types.join(', ')}</li>
              <li>
                Schwierigkeit:{' '}
                {Object.entries(parameters.difficulty_distribution)
                  .map(([level, share]) => `${level} ${share}`)
                  .join(', ')}
              </li>
              <li>Kontext: {parameters.has_context || parameters.has_upload_context ? 'vorhanden' : 'keiner'}</li>
            </ul>
          )}
        </section>

        <p className="form-helper" role="note">
          Hinweis: Noch offene Entwürfe dieser Sammlung werden beim Start verworfen.
        </p>

        {error && <div className="error-banner" role="alert">{error}</div>}

        <div className="questions-modal-actions">
          <button type="button" className="secondary-button" onClick={onClose} disabled={isStarting}>
            Abbrechen
          </button>
          <button
            type="submit"
            className="primary-button"
            disabled={Boolean(validationError) || isStarting || isLoadingParameters}
          >
            {isStarting ? 'Wird gestartet…' : 'Generieren'}
          </button>
        </div>
      </form>
    </Modal>
  );
}

