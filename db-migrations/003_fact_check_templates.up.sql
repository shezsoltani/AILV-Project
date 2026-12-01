-- ============================================================================
-- Migration 003 (UP): Prompt-Vorlagen fuer die Quellenprüfung (Fact-Check)
-- Ticket:   SCRUM-14
--
-- Eigenschaften:
--   * fuegt die Vorlage FACT_CHECK (de und en) in prompt_templates ein
--   * wiederholbar: eine bereits vorhandene FACT_CHECK-Vorlage wird vorher
--     entfernt und durch die aktuelle Fassung ersetzt (so bekommen auch lokale
--     Datenbanken mit einer frueheren Fassung den neuen Text)
--   * alle anderen Vorlagen bleiben unveraendert
--   * eine Transaktion: bei einem Fehler wird nichts uebernommen
--   * Text identisch mit db-init/02_questions_templates.sql
--
-- Ausfuehren (Docker, nur lokal; FH-Umgebung macht InnoLab 3):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 --       < db-migrations/003_fact_check_templates.up.sql
-- ============================================================================

BEGIN;

DELETE FROM prompt_templates WHERE stage = 'FACT_CHECK';

-- FACT_CHECK (de)
INSERT INTO prompt_templates (stage, language, template)
VALUES ('FACT_CHECK', 'de', $$
Du prüfst Prüfungsfragen gegen Unterlagen. Für jede Frage entscheidest du, ob die richtige Antwort in den Unterlagen steht, und belegst das mit einem wörtlichen Zitat.

Fragen (JSON):
{{questions_raw}}

=== UNTERLAGEN (BEGINN) ===
{% if context_text %}
{{ context_text }}

{% endif %}
{% if upload_context %}
{{ upload_context }}
{% endif %}
=== UNTERLAGEN (ENDE) ===

Vorgehen für jede Frage:
1. Bestimme die richtige Antwort der Frage (bei SCQ/TRUE_FALSE "choices[correct_index]", bei MCQ alle "choices[correct_indices]", bei SHORT_ANSWER "answer").
2. Suche zwischen "UNTERLAGEN (BEGINN)" und "UNTERLAGEN (ENDE)" den Satz, in dem diese Antwort steht.
3. Kopiere diesen ganzen Satz Zeichen für Zeichen, vom Satzanfang bis zum Satzende, in "evidence".
4. Wähle den Status:
   - "supported": Die Unterlagen belegen die richtige Antwort vollständig.
   - "partially_supported": Die Unterlagen belegen nur einen Teil der Antwort. In "note" steht, was fehlt.
   - "not_supported": Kein Satz der UNTERLAGEN enthält die Antwort. Dann ist "evidence" eine leere Liste [].

Regeln für Zitate (sehr wichtig, sonst wird die Antwort abgelehnt):
- Ein Zitat ist ein Satz oder Satzteil, der GENAU SO in den UNTERLAGEN steht. Kein Wort ändern, kein Wort ergänzen, nichts kürzen in der Mitte.
- Niemals zwei Sätze zu einem Zitat zusammenfügen. Für mehrere Belege mehrere Einträge in "evidence" verwenden.
- Niemals eigene Sätze oder Zusammenfassungen als Zitat schreiben.
- Niemals aus den Fragen zitieren ("stem", "choices", "answer", "rationale"). Zitate kommen nur aus den UNTERLAGEN.
- Einen Satz nicht vorzeitig mit einem Punkt beenden: Geht der Satz in den UNTERLAGEN weiter, kopiere ihn bis zu seinem Ende.
- Sätze wie "Der Text erwähnt nicht ..." sind KEIN Zitat. Sie gehören in "note", und der Status ist dann "not_supported".
- Verwende nur die UNTERLAGEN, kein eigenes Wissen.

Beispiel: Steht in den Unterlagen "Ein Index beschleunigt den Zugriff auf bestimmte Spalten einer Tabelle.", dann ist
  richtig: "Ein Index beschleunigt den Zugriff auf bestimmte Spalten einer Tabelle."
  falsch:  "Ein Index macht den Zugriff auf Spalten schneller."

Weitere Regeln:
- Für jede Frage genau ein Ergebnis mit derselben "id" wie in den Fragen.
- Die Fragen selbst nicht verändern.

Antworte NUR mit einer JSON-Liste, ohne zusätzlichen Text:
[{"id": <id der Frage>, "status": "supported|partially_supported|not_supported", "evidence": ["wörtliches Zitat"], "note": "kurze Begründung in einem Satz"}]
{% if previous_error is defined and previous_error %}

FEEDBACK ZUM LETZTEN VERSUCH:
{{ previous_error }}

Dies ist Versuch Nummer {{ attempt }}. Korrigiere genau diesen Fehler. Ist ein ähnlichster Satz genannt und belegt er die Antwort, kopiere ihn genau so. Sonst setze den Status auf "not_supported" mit leerer "evidence".
{% endif %}
$$);

-- FACT_CHECK (en)
INSERT INTO prompt_templates (stage, language, template)
VALUES ('FACT_CHECK', 'en', $$
You check exam questions against reference materials. For each question, decide whether the correct answer appears in the materials and support it with a verbatim quote.

Questions (JSON):
{{questions_raw}}

=== MATERIALS (BEGIN) ===
{% if context_text %}
{{ context_text }}

{% endif %}
{% if upload_context %}
{{ upload_context }}
{% endif %}
=== MATERIALS (END) ===

Procedure for each question:
1. Determine the correct answer of the question (SCQ/TRUE_FALSE: "choices[correct_index]", MCQ: all "choices[correct_indices]", SHORT_ANSWER: "answer").
2. Between "MATERIALS (BEGIN)" and "MATERIALS (END)", find the sentence that contains this answer.
3. Copy this whole sentence character by character, from its start to its end, into "evidence".
4. Choose the status:
   - "supported": The materials fully support the correct answer.
   - "partially_supported": The materials support only part of the answer. "note" says what is missing.
   - "not_supported": No sentence in the MATERIALS contains the answer. Then "evidence" is an empty list [].

Rules for quotes (very important, otherwise the answer is rejected):
- A quote is a sentence or part of a sentence that appears EXACTLY like this in the MATERIALS. Do not change, add or remove any word in the middle.
- Never join two sentences into one quote. Use several entries in "evidence" for several pieces of evidence.
- Never write your own sentences or summaries as a quote.
- Never quote from the questions ("stem", "choices", "answer", "rationale"). Quotes come only from the MATERIALS.
- Do not end a sentence early with a period: if the sentence continues in the MATERIALS, copy it to its end.
- Sentences like "The text does not mention ..." are NOT quotes. They belong in "note", and the status is then "not_supported".
- Use only the MATERIALS, not your own knowledge.

Example: If the materials say "An index speeds up access to specific columns of a table.", then
  correct: "An index speeds up access to specific columns of a table."
  wrong:   "An index makes column access faster."

Further rules:
- Exactly one result per question, with the same "id" as in the questions.
- Do not modify the questions themselves.

Respond ONLY with a JSON list, no additional text:
[{"id": <id of the question>, "status": "supported|partially_supported|not_supported", "evidence": ["verbatim quote"], "note": "short reason in one sentence"}]
{% if previous_error is defined and previous_error %}

FEEDBACK ON THE LAST ATTEMPT:
{{ previous_error }}

This is attempt number {{ attempt }}. Fix exactly this error. If a most similar sentence is given and it supports the answer, copy it exactly. Otherwise set the status to "not_supported" with empty "evidence".
{% endif %}
$$);

COMMIT;
