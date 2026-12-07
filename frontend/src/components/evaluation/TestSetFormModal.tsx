// src/components/evaluation/TestSetFormModal.tsx
// Dialog zum Bearbeiten eines Test-Sets: Name, Sprache und optionale Beschreibung (SCRUM-20).

import React, { useEffect, useState } from 'react';
import { Modal } from '../shared';
import type { EvaluationTestSetInput, TestSetLanguage } from '../../types/evaluation';
import {
  LANGUAGE_LABELS,
  TEST_SET_NAME_MAX_LENGTH,
  isTestSetLanguage,
  validateTestSetName,
} from '../../validators/evaluationValidator';

interface TestSetFormModalProps {
  isOpen: boolean;
  initial: EvaluationTestSetInput;
  // Gibt eine Fehlermeldung zurück oder null, wenn das Speichern geklappt hat.
  onSubmit: (input: EvaluationTestSetInput) => Promise<string | null>;
  onClose: () => void;
}

export const TestSetFormModal: React.FC<TestSetFormModalProps> = ({
  isOpen,
  initial,
  onSubmit,
  onClose,
}) => {
  const [name, setName] = useState(initial.name);
  const [language, setLanguage] = useState<TestSetLanguage>(initial.language);
  const [description, setDescription] = useState(initial.description ?? '');
  const [nameError, setNameError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  // Beim Öffnen immer mit den aktuellen Werten starten.
  useEffect(() => {
    if (!isOpen) return;
    setName(initial.name);
    setLanguage(initial.language);
    setDescription(initial.description ?? '');
    setNameError(null);
    setSubmitError(null);
  }, [isOpen, initial.name, initial.language, initial.description]);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (isSaving) return;

    const error = validateTestSetName(name);
    if (error) {
      setNameError(error);
      return;
    }

    setIsSaving(true);
    setSubmitError(null);
    const result = await onSubmit({
      name: name.trim(),
      language,
      description: description.trim() || null,
    });
    setIsSaving(false);
    if (result) setSubmitError(result);
  }

  function handleClose() {
    if (!isSaving) onClose();
  }

  return (
    <Modal
      isOpen={isOpen}
      title="Test-Set bearbeiten"
      onClose={handleClose}
      closeOnOverlayClick={!isSaving}
      closeOnEscape={!isSaving}
      labelledById="evaluation-test-set-modal-title"
    >
      <form className="form evaluation-modal-form" onSubmit={handleSubmit} noValidate>
        <div className="form-group">
          <label className="form-label" htmlFor="evaluation-edit-name">
            Name
          </label>
          <input
            id="evaluation-edit-name"
            type="text"
            className={'form-input' + (nameError ? ' form-input--error' : '')}
            value={name}
            maxLength={TEST_SET_NAME_MAX_LENGTH}
            autoFocus
            autoComplete="off"
            readOnly={isSaving}
            aria-invalid={nameError ? true : undefined}
            aria-describedby={nameError ? 'evaluation-edit-name-error' : undefined}
            onChange={(event) => {
              setName(event.target.value);
              if (nameError) setNameError(null);
            }}
          />
          {nameError && (
            <p id="evaluation-edit-name-error" className="form-error-message" role="alert">
              {nameError}
            </p>
          )}
        </div>

        <div className="form-group">
          <label className="form-label" htmlFor="evaluation-edit-language">
            Sprache der Fragen
          </label>
          <select
            id="evaluation-edit-language"
            className="form-input"
            value={language}
            disabled={isSaving}
            onChange={(event) => {
              if (isTestSetLanguage(event.target.value)) setLanguage(event.target.value);
            }}
          >
            <option value="de">{LANGUAGE_LABELS.de}</option>
            <option value="en">{LANGUAGE_LABELS.en}</option>
          </select>
          <p className="form-helper">
            In dieser Sprache wird das Modell beim Testlauf gefragt.
          </p>
        </div>

        <div className="form-group">
          <label className="form-label" htmlFor="evaluation-edit-description">
            Beschreibung (optional)
          </label>
          <textarea
            id="evaluation-edit-description"
            className="form-textarea"
            rows={3}
            value={description}
            readOnly={isSaving}
            onChange={(event) => setDescription(event.target.value)}
          />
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
            {isSaving ? 'Wird gespeichert…' : 'Speichern'}
          </button>
        </div>
      </form>
    </Modal>
  );
};
