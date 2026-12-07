-- ============================================================================
-- Migration 005 (UP): Prompt-Vorlage fuer Testlaeufe der Evaluierung
-- Ticket:   SCRUM-73 (Epic SCRUM-72)
--
-- Eigenschaften:
--   * fuegt die Vorlage EVAL_ANSWER (de und en) in prompt_templates ein
--   * wiederholbar: eine vorhandene EVAL_ANSWER-Vorlage wird vorher entfernt
--     und durch die aktuelle Fassung ersetzt
--   * alle anderen Vorlagen bleiben unveraendert
--   * eine Transaktion: bei einem Fehler wird nichts uebernommen
--   * Text identisch mit db-init/02_questions_templates.sql
--
-- Ausfuehren (Docker, nur lokal; FH-Umgebung macht InnoLab 3):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/005_eval_answer_template.up.sql
-- ============================================================================

BEGIN;

DELETE FROM prompt_templates WHERE stage = 'EVAL_ANSWER';

-- EVAL_ANSWER (de)
INSERT INTO prompt_templates (stage, language, template)
VALUES (
           'EVAL_ANSWER',
           'de',
           $$
Beantworte die folgende Frage kurz und sachlich in einem bis drei Sätzen auf Deutsch.
{% if context %}
Verwende nur den folgenden Kontext. Steht die Antwort nicht im Kontext, schreibe genau: "Die Antwort steht nicht im Kontext."

=== KONTEXT (BEGINN) ===
{{ context }}
=== KONTEXT (ENDE) ===
{% endif %}

Frage: {{ question }}

Gib nur die Antwort als Fließtext zurück, ohne Überschrift, ohne Aufzählung, ohne JSON und ohne Wiederholung der Frage.
$$
);

-- EVAL_ANSWER (en)
INSERT INTO prompt_templates (stage, language, template)
VALUES (
           'EVAL_ANSWER',
           'en',
           $$
Answer the following question briefly and factually in one to three sentences in English.
{% if context %}
Use only the following context. If the answer is not in the context, write exactly: "The answer is not in the context."

=== CONTEXT (BEGIN) ===
{{ context }}
=== CONTEXT (END) ===
{% endif %}

Question: {{ question }}

Return only the answer as plain text, without a heading, without a list, without JSON and without repeating the question.
$$
);

COMMIT;
