// src/utils/evaluationFormat.ts
// Anzeigeformate für die Evaluierung (SCRUM-20): Score, Dauer, Status und Anteile.

import type { EvaluationRunStatus } from '../types/evaluation';

const NUMBER_LOCALE = 'de-AT';

export const RUN_STATUS_LABELS: Record<EvaluationRunStatus, string> = {
  pending: 'Wartet',
  running: 'Läuft',
  completed: 'Abgeschlossen',
  failed: 'Abgebrochen',
};

const PROVIDER_NAMES: Record<string, string> = {
  openai: 'OpenAI',
  ollama: 'Ollama',
};

export function isRunActive(status: string): boolean {
  return status === 'pending' || status === 'running';
}

export function runStatusLabel(status: string): string {
  return RUN_STATUS_LABELS[status as EvaluationRunStatus] ?? status;
}

// "OpenAI · gpt-4o-mini"
export function formatModel(provider: string, model: string): string {
  const name = PROVIDER_NAMES[provider] ?? provider;
  return model ? `${name} · ${model}` : name;
}

// Score 0–1 mit zwei Nachkommastellen, z. B. "0,93". Ohne Score: "–".
export function formatScore(score: number | null | undefined): string {
  if (score === null || score === undefined || Number.isNaN(score)) return '–';
  return score.toLocaleString(NUMBER_LOCALE, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

// Unter einer Sekunde in ms, sonst in Sekunden mit einer Nachkommastelle.
export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || Number.isNaN(ms)) return '–';
  if (ms < 1000) return `${Math.round(ms)} ms`;
  const seconds = ms / 1000;
  return `${seconds.toLocaleString(NUMBER_LOCALE, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })} s`;
}

export function formatPercent(part: number, total: number): string {
  if (total <= 0) return '–';
  return `${Math.round((part / total) * 100)} %`;
}

// "12 von 16 (75 %)"
export function formatMatchShare(matched: number, total: number): string {
  if (total <= 0) return '–';
  return `${matched} von ${total} (${formatPercent(matched, total)})`;
}

// Ganze Zahlen mit Punkt als Tausendertrennzeichen ("5.000"), wie im übrigen Frontend.
export function formatInteger(value: number): string {
  return value.toLocaleString('de-DE');
}

export function formatCount(count: number, singular: string, plural: string): string {
  return `${count} ${count === 1 ? singular : plural}`;
}
