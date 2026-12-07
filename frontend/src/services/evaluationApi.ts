// src/services/evaluationApi.ts
// API-Calls für die Evaluierung (SCRUM-20): Test-Sets, Testfragen und Testläufe.
// Fortschritt und Abbruch eines Testlaufs laufen über jobsApi (GET/DELETE /api/jobs/{job_id}).

import type {
  EvaluationItem,
  EvaluationItemDeleteResponse,
  EvaluationItemInput,
  EvaluationRun,
  EvaluationRunCreate,
  EvaluationRunCreateResponse,
  EvaluationRunDetail,
  EvaluationTestSet,
  EvaluationTestSetDeleteResponse,
  EvaluationTestSetDetail,
  EvaluationTestSetImport,
  EvaluationTestSetInput,
} from '../types/evaluation';
import { apiCall, API_BASE_URL } from './apiClient';

const JSON_HEADERS = { 'Content-Type': 'application/json' };
const BASE = `${API_BASE_URL}/api/evaluation`;

// ---------------------------------------------------------------------------
// Test-Sets
// ---------------------------------------------------------------------------

// Eigene Test-Sets mit Anzahl der Fragen, neueste zuerst.
export async function listTestSets(): Promise<EvaluationTestSet[]> {
  const testSets = await apiCall<EvaluationTestSet[]>(`${BASE}/test-sets`, { method: 'GET' });
  return testSets ?? [];
}

// Ein Test-Set mit allen Fragen.
export async function getTestSet(testSetId: string): Promise<EvaluationTestSetDetail> {
  return await apiCall<EvaluationTestSetDetail>(`${BASE}/test-sets/${testSetId}`, {
    method: 'GET',
  });
}

// Legt ein leeres Test-Set an.
export async function createTestSet(input: EvaluationTestSetInput): Promise<EvaluationTestSetDetail> {
  return await apiCall<EvaluationTestSetDetail>(`${BASE}/test-sets`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify(input),
  });
}

// Legt ein Test-Set samt Fragen aus einer JSON-Datei an (Format aus SCRUM-74).
export async function importTestSet(
  data: EvaluationTestSetImport
): Promise<EvaluationTestSetDetail> {
  return await apiCall<EvaluationTestSetDetail>(`${BASE}/test-sets/import`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify(data),
  });
}

// Ändert Name, Sprache und Beschreibung. PUT statt PATCH, weil CORS kein PATCH erlaubt.
export async function updateTestSet(
  testSetId: string,
  input: EvaluationTestSetInput
): Promise<EvaluationTestSetDetail> {
  return await apiCall<EvaluationTestSetDetail>(`${BASE}/test-sets/${testSetId}`, {
    method: 'PUT',
    headers: JSON_HEADERS,
    body: JSON.stringify(input),
  });
}

// Löscht ein Test-Set samt Fragen, Testläufen und Ergebnissen.
export async function deleteTestSet(testSetId: string): Promise<EvaluationTestSetDeleteResponse> {
  return await apiCall<EvaluationTestSetDeleteResponse>(`${BASE}/test-sets/${testSetId}`, {
    method: 'DELETE',
  });
}

// ---------------------------------------------------------------------------
// Testfragen
// ---------------------------------------------------------------------------

// Hängt eine Testfrage am Ende an.
export async function addItem(
  testSetId: string,
  input: EvaluationItemInput
): Promise<EvaluationItem> {
  return await apiCall<EvaluationItem>(`${BASE}/test-sets/${testSetId}/items`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify(input),
  });
}

export async function updateItem(
  itemId: string,
  input: EvaluationItemInput
): Promise<EvaluationItem> {
  return await apiCall<EvaluationItem>(`${BASE}/items/${itemId}`, {
    method: 'PUT',
    headers: JSON_HEADERS,
    body: JSON.stringify(input),
  });
}

// Löscht eine Testfrage; die übrigen rücken in der Reihenfolge nach.
export async function deleteItem(itemId: string): Promise<EvaluationItemDeleteResponse> {
  return await apiCall<EvaluationItemDeleteResponse>(`${BASE}/items/${itemId}`, {
    method: 'DELETE',
  });
}

// ---------------------------------------------------------------------------
// Testläufe
// ---------------------------------------------------------------------------

// Startet einen Testlauf im Hintergrund. Die Antwort enthält die job_id für den Fortschritt.
export async function startRun(
  testSetId: string,
  selection: EvaluationRunCreate
): Promise<EvaluationRunCreateResponse> {
  return await apiCall<EvaluationRunCreateResponse>(`${BASE}/test-sets/${testSetId}/runs`, {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify(selection),
  });
}

// Testläufe eines Test-Sets mit Kennzahlen, neueste zuerst.
export async function listRuns(testSetId: string): Promise<EvaluationRun[]> {
  const runs = await apiCall<EvaluationRun[]>(`${BASE}/test-sets/${testSetId}/runs`, {
    method: 'GET',
  });
  return runs ?? [];
}

// Ein Testlauf mit allen Ergebnissen.
export async function getRun(runId: string): Promise<EvaluationRunDetail> {
  return await apiCall<EvaluationRunDetail>(`${BASE}/runs/${runId}`, { method: 'GET' });
}
