// src/validators/evaluationValidator.ts
// Prüft Eingaben der Evaluierungsseite (SCRUM-20), bevor sie ans Backend gehen.
// Die Grenzen entsprechen backend/app/models/evaluation_models.py.

import { formatInteger } from '../utils/evaluationFormat';
import type {
  EvaluationItemInput,
  EvaluationTestSetImport,
  TestSetLanguage,
} from '../types/evaluation';

export const TEST_SET_NAME_MAX_LENGTH = 255;
export const ITEM_CONTEXT_MAX_LENGTH = 5000;
export const MAX_ITEMS_PER_TEST_SET = 100;
// Eine Datei mit 100 Fragen und vollem Kontext ist deutlich kleiner als 2 MB.
export const IMPORT_FILE_MAX_BYTES = 2 * 1024 * 1024;

export const LANGUAGE_LABELS: Record<TestSetLanguage, string> = {
  de: 'Deutsch',
  en: 'Englisch',
};

export function isTestSetLanguage(value: unknown): value is TestSetLanguage {
  return value === 'de' || value === 'en';
}

// Gibt eine Fehlermeldung zurück oder null, wenn der Name gültig ist.
export function validateTestSetName(name: string): string | null {
  const trimmed = name.trim();
  if (!trimmed) {
    return 'Bitte geben Sie einen Namen ein.';
  }
  if (trimmed.length > TEST_SET_NAME_MAX_LENGTH) {
    return `Der Name darf höchstens ${TEST_SET_NAME_MAX_LENGTH} Zeichen lang sein.`;
  }
  return null;
}

export interface ItemValidationErrors {
  question?: string;
  expected_answer?: string;
  context?: string;
}

// Leere Pflichtfelder und zu langen Kontext abfangen.
export function validateItemInput(input: EvaluationItemInput): ItemValidationErrors {
  const errors: ItemValidationErrors = {};

  if (!input.question.trim()) {
    errors.question = 'Bitte geben Sie eine Frage ein.';
  }
  if (!input.expected_answer.trim()) {
    errors.expected_answer = 'Bitte geben Sie die erwartete Antwort ein.';
  }
  const context = (input.context ?? '').trim();
  if (context.length > ITEM_CONTEXT_MAX_LENGTH) {
    errors.context =
      `Der Kontext darf höchstens ${formatInteger(ITEM_CONTEXT_MAX_LENGTH)} Zeichen ` +
      `lang sein (aktuell ${formatInteger(context.length)}).`;
  }

  return errors;
}

export function hasItemErrors(errors: ItemValidationErrors): boolean {
  return Boolean(errors.question || errors.expected_answer || errors.context);
}

// Leerzeichen am Rand entfernen; leerer Kontext wird zu null (wie im Backend).
export function normalizeItemInput(input: EvaluationItemInput): EvaluationItemInput {
  const context = (input.context ?? '').trim();
  return {
    question: input.question.trim(),
    expected_answer: input.expected_answer.trim(),
    context: context || null,
  };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function optionalText(value: unknown): string | null | undefined {
  if (value === undefined || value === null) return null;
  if (typeof value !== 'string') return undefined; // ungültig
  return value.trim() || null;
}

export class ImportFileError extends Error {}

// Liest den Inhalt einer Import-Datei (Format SCRUM-74) und prüft ihn vollständig.
// Wirft ImportFileError mit einer verständlichen Meldung, wenn etwas nicht passt.
export function parseImportFile(text: string): EvaluationTestSetImport {
  let raw: unknown;
  try {
    // Ein BOM am Anfang (z. B. aus Windows-Editoren) stört JSON.parse.
    raw = JSON.parse(text.replace(/^\uFEFF/, ''));
  } catch {
    throw new ImportFileError('Die Datei ist kein gültiges JSON.');
  }

  if (!isRecord(raw)) {
    throw new ImportFileError(
      'Die Datei hat nicht das erwartete Format. Erwartet wird ein Objekt mit name, language und items.'
    );
  }

  const name = typeof raw.name === 'string' ? raw.name : '';
  const nameError = validateTestSetName(name);
  if (nameError) {
    throw new ImportFileError(
      name.trim() ? nameError : 'In der Datei fehlt der Name des Test-Sets („name“).'
    );
  }

  const language = raw.language === undefined ? 'de' : raw.language;
  if (!isTestSetLanguage(language)) {
    throw new ImportFileError('Die Sprache („language“) muss „de“ oder „en“ sein.');
  }

  const description = optionalText(raw.description);
  if (description === undefined) {
    throw new ImportFileError('Die Beschreibung („description“) muss ein Text sein.');
  }

  if (!Array.isArray(raw.items) || raw.items.length === 0) {
    throw new ImportFileError('Die Datei enthält keine Fragen („items“).');
  }
  if (raw.items.length > MAX_ITEMS_PER_TEST_SET) {
    throw new ImportFileError(
      `Ein Test-Set darf höchstens ${MAX_ITEMS_PER_TEST_SET} Fragen enthalten ` +
        `(die Datei enthält ${raw.items.length}).`
    );
  }

  const items: EvaluationItemInput[] = raw.items.map((entry, index) => {
    const number = index + 1;
    if (!isRecord(entry)) {
      throw new ImportFileError(`Frage ${number} hat nicht das erwartete Format.`);
    }
    const question = typeof entry.question === 'string' ? entry.question : '';
    const expected = typeof entry.expected_answer === 'string' ? entry.expected_answer : '';
    const context = optionalText(entry.context);
    if (context === undefined) {
      throw new ImportFileError(`Frage ${number}: Der Kontext muss ein Text sein.`);
    }

    const input = { question, expected_answer: expected, context };
    const errors = validateItemInput(input);
    const firstError = errors.question ?? errors.expected_answer ?? errors.context;
    if (firstError) {
      const message = errors.question
        ? 'Die Frage fehlt.'
        : errors.expected_answer
          ? 'Die erwartete Antwort fehlt.'
          : firstError;
      throw new ImportFileError(`Frage ${number}: ${message}`);
    }
    return normalizeItemInput(input);
  });

  return { name: name.trim(), language, description, items };
}
