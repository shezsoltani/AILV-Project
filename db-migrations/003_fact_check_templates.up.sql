-- ============================================================================
-- Migration 003 (UP): Prompt-Vorlagen fuer die Quellenprüfung (Fact-Check)
-- Ticket:   SCRUM-14
--
-- Eigenschaften:
--   * additiv: fuegt 2 neue Zeilen in prompt_templates ein (FACT_CHECK de/en)
--   * idempotent: prueft vorher, ob die Vorlage schon existiert (NOT EXISTS)
--   * eine Transaktion: bei einem Fehler wird nichts uebernommen
--
-- Ausfuehren (Docker):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/003_fact_check_templates.up.sql
-- ============================================================================

BEGIN;

-- FACT_CHECK (de)
INSERT INTO prompt_templates (stage, language, template)
SELECT 'FACT_CHECK', 'de', $$
Du erhältst Prüfungsfragen und Unterlagen (Kontext). Prüfe für jede Frage, ob sie durch die Unterlagen belegt ist.

Fragen:
{{questions_raw}}

{% if context_text %}
Kontext vom Nutzer:
{{ context_text }}

{% endif %}
{% if upload_context %}
Inhalt aus hochgeladenem Dokument:
{{ upload_context }}

{% endif %}

Regeln:
- Verwende ausschließlich die Unterlagen als Grundlage. Verwende KEIN eigenes Wissen.
- Verändere die Fragen selbst NICHT. Du prüfst nur, ob die Unterlagen sie belegen.
- Für jede Frage gibt es genau ein Ergebnis mit derselben id.
- Zitate müssen wörtlich aus den Unterlagen kopiert werden, nicht umformuliert. Halte Zitate kurz (ein bis zwei Sätze).

Status-Erklärung:
- "supported": Die Frage und ihre Antwort sind vollständig durch die Unterlagen belegt.
  → mindestens ein wörtliches Zitat in "evidence" angeben.
- "partially_supported": Die Frage ist nur teilweise durch die Unterlagen belegt.
  → mindestens ein wörtliches Zitat in "evidence" angeben. In "note" erklären, was fehlt.
- "not_supported": In den Unterlagen steht nichts zu dieser Frage.
  → "evidence" ist eine leere Liste [].

Antwortformat: Antworte NUR mit einer JSON-Liste, ohne zusätzlichen Text:
[{"id": ..., "status": "supported|partially_supported|not_supported", "evidence": ["wörtliches Zitat..."], "note": "Erklärung..."}]

{% if previous_error is defined and previous_error %}
FEEDBACK ZUM LETZTEN VERSUCH:

{{ previous_error }}

Dies ist Versuch Nummer {{ attempt }}.
Bitte korrigiere den Fehler und halte dich strikt an das JSON-Format.
{% endif %}
$$
WHERE NOT EXISTS (
    SELECT 1 FROM prompt_templates WHERE stage = 'FACT_CHECK' AND language = 'de'
);

-- FACT_CHECK (en)
INSERT INTO prompt_templates (stage, language, template)
SELECT 'FACT_CHECK', 'en', $$
You receive exam questions and reference materials (context). For each question, check whether it is supported by the reference materials.

Questions:
{{questions_raw}}

{% if context_text %}
Additional context from user:
{{ context_text }}

{% endif %}
{% if upload_context %}
Input from uploaded document:
{{ upload_context }}

{% endif %}

Rules:
- Use ONLY the reference materials as your basis. Do NOT use your own knowledge.
- Do NOT modify the questions themselves. You are only checking whether the materials support them.
- Provide exactly one result per question, using the same id.
- Quotes must be copied verbatim from the reference materials, not paraphrased. Keep quotes short (one to two sentences).

Status explanation:
- "supported": The question and its answer are fully supported by the reference materials.
  → Provide at least one verbatim quote in "evidence".
- "partially_supported": The question is only partially supported by the reference materials.
  → Provide at least one verbatim quote in "evidence". Explain in "note" what is missing.
- "not_supported": The reference materials contain nothing about this question.
  → "evidence" must be an empty list [].

Response format: Respond ONLY with a JSON list, no additional text:
[{"id": ..., "status": "supported|partially_supported|not_supported", "evidence": ["verbatim quote..."], "note": "Explanation..."}]

{% if previous_error is defined and previous_error %}
FEEDBACK:
{{ previous_error }}

Attempt {{ attempt }} – please fix the issue.
{% endif %}
$$
WHERE NOT EXISTS (
    SELECT 1 FROM prompt_templates WHERE stage = 'FACT_CHECK' AND language = 'en'
);

COMMIT;
