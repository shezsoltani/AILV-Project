import { describe, it, expect } from 'vitest';
import {
  ImportFileError,
  hasItemErrors,
  normalizeItemInput,
  parseImportFile,
  validateItemInput,
  validateTestSetName,
} from '../../validators/evaluationValidator';
import {
  formatDuration,
  formatMatchShare,
  formatModel,
  formatScore,
  runStatusLabel,
} from '../../utils/evaluationFormat';
// Die echten Test-Sets aus SCRUM-74 liegen im Backend. Im Frontend-Container (nur ./frontend
// eingebunden) findet der Glob nichts; dann wird dieser eine Test übersprungen.
const fixtures = import.meta.glob('../../../../backend/tests/fixtures/evaluation/testset_*.json', {
  eager: true,
  query: '?raw',
  import: 'default',
}) as Record<string, string>;
const fixtureDe = Object.entries(fixtures).find(([path]) => path.endsWith('grundlagen.json'))?.[1];
const fixtureEn = Object.entries(fixtures).find(([path]) => path.endsWith('grundlagen_en.json'))?.[1];
const hasFixtures = Boolean(fixtureDe && fixtureEn);

function importError(text: string): string {
  try {
    parseImportFile(text);
  } catch (error) {
    expect(error).toBeInstanceOf(ImportFileError);
    return (error as Error).message;
  }
  throw new Error('Kein Fehler geworfen');
}

describe('validateTestSetName', () => {
  it('verlangt einen Namen und begrenzt die Länge', () => {
    expect(validateTestSetName('   ')).toBe('Bitte geben Sie einen Namen ein.');
    expect(validateTestSetName('a'.repeat(256))).toContain('255');
    expect(validateTestSetName('  Datenbanken ')).toBeNull();
  });
});

describe('validateItemInput', () => {
  it('fängt leere Pflichtfelder und zu langen Kontext ab', () => {
    const errors = validateItemInput({ question: ' ', expected_answer: '', context: 'x'.repeat(5001) });
    expect(errors.question).toBe('Bitte geben Sie eine Frage ein.');
    expect(errors.expected_answer).toBe('Bitte geben Sie die erwartete Antwort ein.');
    expect(errors.context).toContain('5.000');
    expect(hasItemErrors(errors)).toBe(true);
  });

  it('akzeptiert gültige Eingaben und genau 5.000 Zeichen Kontext', () => {
    const errors = validateItemInput({ question: 'F', expected_answer: 'A', context: 'x'.repeat(5000) });
    expect(hasItemErrors(errors)).toBe(false);
  });

  it('normalisiert Leerzeichen und leeren Kontext', () => {
    expect(normalizeItemInput({ question: ' F ', expected_answer: ' A ', context: '   ' })).toEqual({
      question: 'F',
      expected_answer: 'A',
      context: null,
    });
  });
});

describe('parseImportFile', () => {
  it.skipIf(!hasFixtures)('liest die beiden Test-Sets aus SCRUM-74 ohne Fehler', () => {
    const de = parseImportFile(fixtureDe as string);
    expect(de.language).toBe('de');
    expect(de.items).toHaveLength(16);
    expect(de.items[0].question).toBeTruthy();

    const en = parseImportFile(fixtureEn as string);
    expect(en.language).toBe('en');
    expect(en.items).toHaveLength(8);
  });

  it('verträgt ein BOM am Dateianfang und setzt Deutsch als Standardsprache', () => {
    const data = parseImportFile(
      '﻿' + JSON.stringify({ name: 'X', items: [{ question: 'F', expected_answer: 'A' }] })
    );
    expect(data.language).toBe('de');
    expect(data.items[0].context).toBeNull();
  });

  it('meldet verständlich, was an der Datei nicht passt', () => {
    expect(importError('kein json')).toBe('Die Datei ist kein gültiges JSON.');
    expect(importError('[]')).toContain('erwartete Format');
    expect(importError(JSON.stringify({ items: [] }))).toContain('fehlt der Name');
    expect(importError(JSON.stringify({ name: 'X', language: 'fr', items: [] }))).toContain(
      '„de“ oder „en“'
    );
    expect(importError(JSON.stringify({ name: 'X', items: [] }))).toContain('keine Fragen');
    expect(
      importError(
        JSON.stringify({
          name: 'X',
          items: Array.from({ length: 101 }, () => ({ question: 'F', expected_answer: 'A' })),
        })
      )
    ).toContain('höchstens 100');
    expect(
      importError(
        JSON.stringify({
          name: 'X',
          items: [
            { question: 'F', expected_answer: 'A' },
            { question: 'F', expected_answer: ' ' },
          ],
        })
      )
    ).toBe('Frage 2: Die erwartete Antwort fehlt.');
    expect(
      importError(JSON.stringify({ name: 'X', items: [{ question: 'F', expected_answer: 'A', context: 5 }] }))
    ).toBe('Frage 1: Der Kontext muss ein Text sein.');
  });
});

describe('evaluationFormat', () => {
  it('formatiert Score, Dauer, Anteil und Modell lesbar', () => {
    expect(formatScore(0.9313)).toBe('0,93');
    expect(formatScore(null)).toBe('–');
    expect(formatDuration(850)).toBe('850 ms');
    expect(formatDuration(1071)).toBe('1,1 s');
    expect(formatDuration(null)).toBe('–');
    expect(formatMatchShare(12, 16)).toBe('12 von 16 (75 %)');
    expect(formatMatchShare(0, 0)).toBe('–');
    expect(formatModel('ollama', 'qwen3:8b')).toBe('Ollama · qwen3:8b');
    expect(runStatusLabel('failed')).toBe('Abgebrochen');
  });
});
