// src/types/collectionExtension.ts
// Typen für "Weitere Fragen generieren" und die Entwurfsvorschau (Backend: routes_archive_extend / archive_models).

import type { FinalQuestion } from './api';
import type { GeneratedQuestion } from './generatedQuestion';

export const EXTENSION_COUNT_MIN = 1;
export const EXTENSION_COUNT_MAX = 50;

export interface CollectionExtensionParameters {
  request_id: string;
  topic: string;
  language: string;
  count: number;
  types: string[];
  difficulty_distribution: Record<string, number>;
  has_context: boolean;
  has_upload_context: boolean;
  course_ids: string[];
}

export interface DuplicateOf {
  kind: 'existing' | 'draft' | 'original';
  id: string;
}

export interface ArchiveDraft extends GeneratedQuestion {
  duplicate_of?: DuplicateOf | null;
}

export interface ArchiveDraftsResponse {
  request_id: string;
  drafts: ArchiveDraft[];
  target_question_id?: string | null;
}

export interface AcceptArchiveDraftsRequest {
  generated_question_ids: string[];
  changes?: FinalQuestion[];
  course_ids?: string[];
}

export interface AcceptArchiveDraftsResponse {
  request_id: string;
  accepted_count: number;
}

export interface DiscardArchiveDraftsResponse {
  request_id: string;
  discarded_count: number;
}

export interface ReplaceArchiveQuestionResponse {
  request_id: string;
  question_id: string;
  question: GeneratedQuestion;
}


