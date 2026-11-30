// src/types/collectionExtension.ts
// Typen für "Weitere Fragen generieren" (spiegelt GenerateMoreParameters im Backend).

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

