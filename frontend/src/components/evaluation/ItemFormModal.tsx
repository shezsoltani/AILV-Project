// src/components/evaluation/ItemFormModal.tsx
// Dialog zum Hinzufügen und Bearbeiten einer Testfrage (SCRUM-20).
// Frage und erwartete Antwort sind Pflicht, der Kontext ist optional (höchstens 5.000 Zeichen).

import React, { useEffect, useState } from 'react';
import { Modal } from '../shared';
import type { EvaluationItemInput } from '../../types/evaluation';
import { formatInteger } from '../../utils/evaluationFormat';
import {
  ITEM_CONTEXT_MAX_LENGTH,
  hasItemErrors,
  normalizeItemInput,
  validateItemInput,
  type ItemValidationErrors,
} from '../../validators/evaluationValidator';

interface ItemFormModalProps {
  isOpen: boolean;
  // null = neue Frage anlegen
  initial: EvaluationItemInput | null;
  // Nummer der Frage im Titel beim Bearbeiten
  position?: number;
  // Gibt eine Fehlermeldung zurück oder null, wenn das Speichern geklappt hat.
  onSubmit: (input: EvaluationItemInput) => Promise<string | null>;
  onClose: () => void;
}

const EMPTY: EvaluationItemInput = { question: '', expected_answer: '', context: '' };

export const ItemFormModal: React.FC<ItemFormModalProps> = ({
  isOpen,
  initial,
  position,
  onSubmit,
  onClose,
}) => {
  const [values, setValues] = useState<EvaluationItemInput>(EMPTY);
  const [errors, setErrors] = useState<ItemValidationErrors>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  const isEdit = initial !== null;

  useEffect(() => {
    if (!isOpen) return;
    setValues(initial ? { ...initial, context: initial.context ?? '' } : EMPTY);
    setErrors({});
    setSubmitError(null);
  }, [isOpen, initial]);

  function setField(field: keyof EvaluationItemInput, value: string) {
    setValues((previous) => ({ ...previous, [field]: value }));
    if (errors[field]) {
      setErrors((previous) => ({ ...previous, [field]: undefined }));
    }
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (isSaving) return;

    const validation = validateItemInput(values);
    if (hasItemErrors(validation)) {
      setErrors(validation);
      // Fokus auf das erste fehlerhafte Feld
      const firstField = validation.question
        ? 'evaluation-item-question'
        : validation.expected_answer
          ? 'evaluation-item-expected'
          : 'evaluation-item-context';
      document.getElementById(firstField)?.focus();
      return;
    }

    setIsSaving(true);
    setSubmitError(null);
    const result = await onSubmit(normalizeItemInput(values));
    setIsSaving(false);
    if (result) setSubmitError(result);
  }

  function handleClose() {
    if (!isSaving) onClose();
  }

  const contextLength = (values.context ?? '').trim().length;
  const contextTooLong = contextLength > ITEM_CONTEXT_MAX_LENGTH;

  return (
    <Modal
      isOpen={isOpen}
      title={
        isEdit
          ? position !== undefined
            ? `Frage ${position} bearbeiten`
            : 'Frage bearbeiten'
          : 'Neue Testfrage'
      }
      onClose={handleClose}
      closeOnOverlayClick={false}
      closeOnEscape={!isSaving}
      labelledById="evaluation-item-modal-title"
    >
      <form className="form evaluation-modal-form" onSubmit={handleSubmit} noValidate>
        <div className="form-group">
          <label className="form-label" htmlFor="evaluation-item-question">
            Frage *
          </label>
          <textarea
            id="evaluation-item-question"
            className={'form-textarea' + (errors.question ? ' form-input--error' : '')}
            rows={3}
            value={values.question}
            autoFocus
            readOnly={isSaving}
            aria-invalid={errors.question ? true : undefined}
            aria-describedby={errors.question ? 'evaluation-item-question-error' : undefined}
            onChange={(event) => setField('question', event.target.value)}
          />
          {errors.question && (
            <p id="evaluation-item-question-error" className="form-error-message" role="alert">
              {errors.question}
            </p>
          )}
        </div>

        <div className="form-group">
          <label className="form-label" htmlFor="evaluation-item-expected">
            Erwartete Antwort *
          </label>
          <textarea
            id="evaluation-item-expected"
            className={'form-textarea' + (errors.expected_answer ? ' form-input--error' : '')}
            rows={4}
            value={values.expected_answer}
            readOnly={isSaving}
            aria-invalid={errors.expected_answer ? true : undefined}
            aria-describedby={
              errors.expected_answer ? 'evaluation-item-expected-error' : 'evaluation-item-expected-help'
            }
            onChange={(event) => setField('expected_answer', event.target.value)}
          />
          {errors.expected_answer ? (
            <p id="evaluation-item-expected-error" className="form-error-message" role="alert">
              {errors.expected_answer}
            </p>
          ) : (
            <p id="evaluation-item-expected-help" className="form-helper">
              Mit dieser Antwort wird die Antwort des Modells verglichen. Ein bis drei Sätze
              reichen.
            </p>
          )}
        </div>

        <div className="form-group">
          <label className="form-label" htmlFor="evaluation-item-context">
            Kontext (optional)
          </label>
          <textarea
            id="evaluation-item-context"
            className={'form-textarea' + (errors.context || contextTooLong ? ' form-input--error' : '')}
            rows={5}
            value={values.context ?? ''}
            readOnly={isSaving}
            aria-invalid={errors.context ? true : undefined}
            aria-describedby="evaluation-item-context-help"
            onChange={(event) => setField('context', event.target.value)}
          />
          <div className="evaluation-field-footer" id="evaluation-item-context-help">
            {errors.context ? (
              <p className="form-error-message" role="alert">
                {errors.context}
              </p>
            ) : (
              <p className="form-helper">
                Text, aus dem das Modell antworten soll, zum Beispiel ein Abschnitt aus den
                Unterlagen. Ohne Kontext antwortet das Modell aus seinem Wissen.
              </p>
            )}
            <span
              className={
                'evaluation-char-counter' + (contextTooLong ? ' evaluation-char-counter--error' : '')
              }
            >
              {formatInteger(contextLength)} / {formatInteger(ITEM_CONTEXT_MAX_LENGTH)}
            </span>
          </div>
        </div>

        {submitError && (
          <p className="form-error-message" role="alert">
            {submitError}
          </p>
        )}

        <div className="questions-modal-actions evaluation-modal-actions">
          <button
            type="button"
            className="secondary-button"
            onClick={handleClose}
            disabled={isSaving}
          >
            Abbrechen
          </button>
          <button type="submit" className="primary-button" disabled={isSaving}>
            {isSaving ? 'Wird gespeichert…' : isEdit ? 'Speichern' : 'Frage hinzufügen'}
          </button>
        </div>
      </form>
    </Modal>
  );
};
