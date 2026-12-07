// src/types/evaluation.ts
// Typen für die Evaluierung mit Test-Sets (SCRUM-20, Epic SCRUM-72).
// Spiegeln backend/app/models/evaluation_models.py.

import type { GenerationProvider } from '../services/generationModelsApi';

export type TestSetLanguage = 'de' | 'en';

// Status eines Testlaufs, wie ihn das Backend speichert.
export type EvaluationRunStatus = 'pending' | 'running' | 'completed' | 'failed';

// ---------------------------------------------------------------------------
// Testfragen
// ---------------------------------------------------------------------------

export interface EvaluationItem {
  id: string;
  test_set_id: string;
  position: number;
  question: string;
  expected_answer: string;
  context: string | null;
  created_at: string;
}

// Eingabe beim Anlegen und Ändern einer Testfrage.
export interface EvaluationItemInput {
  question: string;
  expected_answer: string;
  context?: string | null;
}

export interface EvaluationItemDeleteResponse {
  success: boolean;
  item_id: string;
  test_set_id: string;
}

// ---------------------------------------------------------------------------
// Test-Sets
// ---------------------------------------------------------------------------

export interface EvaluationTestSet {
  id: string;
  name: string;
  language: TestSetLanguage;
  description: string | null;
  item_count: number;
  created_at: string;
  updated_at: string | null;
}

export interface EvaluationTestSetDetail extends EvaluationTestSet {
  items: EvaluationItem[];
}

// Anlegen und Bearbeiten: Name, Sprache und optionale Beschreibung.
export interface EvaluationTestSetInput {
  name: string;
  language: TestSetLanguage;
  description?: string | null;
}

// Import-Format aus SCRUM-74 (JSON-Datei).
export interface EvaluationTestSetImport extends EvaluationTestSetInput {
  items: EvaluationItemInput[];
}

export interface EvaluationTestSetDeleteResponse {
  success: boolean;
  test_set_id: string;
  removed_items: number;
  removed_runs: number;
}

// ---------------------------------------------------------------------------
// Testläufe und Ergebnisse (SCRUM-73)
// ---------------------------------------------------------------------------

export interface EvaluationRunCreate {
  provider: GenerationProvider;
  model: string;
}

export interface EvaluationRunCreateResponse {
  run_id: string;
  job_id: string;
  status: EvaluationRunStatus;
  provider: string;
  model: string;
  item_count: number;
}

export interface EvaluationRun {
  id: string;
  test_set_id: string;
  provider: string;
  model: string;
  status: EvaluationRunStatus;
  job_id: string | null;
  created_at: string;
  finished_at: string | null;
  // Fragen im Test-Set beim Laden der Liste.
  item_count: number;
  // Ergebnisse mit Antwort des Modells.
  answered_count: number;
  // Fragen, bei denen das Modell keine Antwort geliefert hat.
  error_count: number;
  // Ergebnisse mit Score.
  scored_count: number;
  // Antworten mit Score >= Schwellwert.
  matched_count: number;
  average_score: number | null;
  average_duration_ms: number | null;
}

export interface EvaluationResult {
  id: string;
  item_id: string;
  position: number;
  question: string;
  expected_answer: string;
  answer: string | null;
  score: number | null;
  matched: boolean;
  duration_ms: number | null;
  error: string | null;
}

export interface EvaluationRunDetail extends EvaluationRun {
  test_set_name: string;
  match_threshold: number;
  embedding_model: string;
  results: EvaluationResult[];
}
