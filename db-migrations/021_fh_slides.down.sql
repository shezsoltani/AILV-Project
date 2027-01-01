-- ============================================================================
-- Migration 021 (DOWN): Ruecknahme von 021_fh_slides.up.sql
--
-- Eigenschaften:
--   * stellt die vorherigen Prompt-Vorlagen wieder her
--   * Folien mit layout = 'agenda' oder 'section' vorher aendern oder loeschen,
--     die aeltere Version kennt sie nicht
--
-- Ausfuehren (Docker, nur lokal):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/021_fh_slides.down.sql
-- ============================================================================

BEGIN;

DELETE FROM prompt_templates WHERE stage IN ('SLIDES_OUTLINE', 'SLIDES_CONTENT', 'SLIDES_IMPROVE', 'SLIDES_REVISE');

-- SLIDES_OUTLINE (de)
INSERT INTO prompt_templates (stage, language, template)
VALUES (
           'SLIDES_OUTLINE',
           'de',
           $$
Du planst eine Lehreinheit an einer Hochschule zum Thema "{{topic}}" und erstellst die Gliederung der Folien.
Zielgruppe sind Studierende, die das Thema zum ersten Mal systematisch lernen, sofern die Hinweise nichts anderes sagen.

{% if context_text %}
Hinweise der Lehrperson (verbindlich beachten):
{{ context_text }}

{% endif %}
{% if upload_context %}
=== UNTERLAGEN (BEGINN) ===
{{ upload_context }}
=== UNTERLAGEN (ENDE) ===

Die Unterlagen bestimmen Auswahl, Reihenfolge und Fachbegriffe. Verteile die Folien auf alle wichtigen Teile der Unterlagen, nicht nur auf den Anfang.

{% endif %}
Umfang: genau {{slide_count}} Folien
- Folie 1: Titelfolie (slide_type "title")
- Folien 2 bis {{ slide_count - 1 }}: {{ slide_count - 2 }} Inhaltsfolien (slide_type "content")
- Folie {{slide_count}}: Zusammenfassung (slide_type "closing")

Aufbau:
- Roter Faden: vom Problem oder Vorwissen über Grundbegriffe und Zusammenhänge zur Anwendung. Jede Folie baut auf den vorherigen auf.
- Nach Titel und Lernzielen kommt ein konkretes Problem oder eine Situation, die zeigt, wozu man das Thema braucht{% if content_mode != "freetext" %} (Layout "example"){% endif %}.
- Ein Begriff wird erklärt, bevor er verwendet wird.
- Eine Folie behandelt genau einen Gedanken. Kein Gedanke kommt zweimal vor.
- Lieber wenige Punkte gründlich als viele oberflächlich.

{% if content_mode != "freetext" %}
Jede Inhaltsfolie bekommt das "layout", das zu ihrem Inhalt passt:
- "objectives": Lernziele der Einheit. Genau einmal, immer Folie 2.
- "definition": führt einen zentralen Fachbegriff ein.
- "process": Ablauf, Verfahren oder zeitliche Entwicklung in fester Reihenfolge.
- "comparison": stellt 2 oder 3 Konzepte nach denselben Kriterien gegenüber.
- "example": ein durchgerechnetes Beispiel oder ein konkreter Fall.
- "question": Verständnisfrage oder kurze Übung für die Studierenden. Etwa jede sechste Inhaltsfolie, immer nach dem Stoff, den sie prüft.
- "code": Quelltext, Abfrage oder Befehle, an denen etwas erklärt wird. Nur wenn das Thema mit Code zu tun hat.
- "bullets": Kernaussagen, wenn kein anderes Layout passt. Höchstens die Hälfte der Inhaltsfolien.

{% endif %}
Felder je Folie:
- "position": 1-basiert, fortlaufend ohne Lücken
- "slide_type": "title", "content" oder "closing"
{% if content_mode != "freetext" %}
- "layout": genau einer der oben genannten Werte; null (ohne Anführungszeichen) bei Titelfolie und Zusammenfassung
{% endif %}
- "title": höchstens 9 Wörter, ohne Satzzeichen am Ende, kein Titel doppelt. Inhaltsfolien nennen die Kernaussage statt nur das Thema: "Indizes beschleunigen Suchen und bremsen Schreibzugriffe" statt "Indizes".
- "focus": ein Satz, der festlegt, was genau auf diese Folie gehört und was die Studierenden danach verstehen. Gehört eine Formel dazu, nennt er sie.

Sprache aller Texte: {{language}}, Rechtschreibung mit Umlauten und ß ("größer", "schließen").
Keine Platzhalter und keine Kommentare über die Präsentation oder den Auftrag.

Antworte ausschließlich mit einem gültigen JSON-Array, ohne Text davor oder danach und ohne Markdown:
{% if content_mode == "freetext" %}
[{ "position": 1, "slide_type": "title", "title": "Folientitel", "focus": "Ein Satz" }]
{% else %}
[{ "position": 1, "slide_type": "title", "layout": null, "title": "Folientitel", "focus": "Ein Satz" }]
{% endif %}

{% if previous_error is defined and previous_error %}
FEEDBACK ZUM LETZTEN VERSUCH:

{{ previous_error }}

Dies ist Versuch Nummer {{ attempt }}.
Bitte korrigiere den Fehler und halte dich strikt an das JSON-Format.
{% endif %}
$$
);

-- SLIDES_CONTENT (de)
INSERT INTO prompt_templates (stage, language, template)
VALUES (
           'SLIDES_CONTENT',
           'de',
           $$
Du schreibst Folien für eine Lehreinheit an einer Hochschule zum Thema "{{topic}}".
Zielgruppe sind Studierende, die das Thema zum ersten Mal systematisch lernen, sofern die Hinweise nichts anderes sagen.

{% if context_text %}
Hinweise der Lehrperson (verbindlich beachten):
{{ context_text }}

{% endif %}
{% if upload_context %}
=== UNTERLAGEN (BEGINN) ===
{{ upload_context }}
=== UNTERLAGEN (ENDE) ===

Die Unterlagen sind die wichtigste Quelle: Übernimm ihre Fachbegriffe, Schreibweisen, Zahlen und Beispiele. Ergänze nur gesichertes Grundwissen, das zum Verständnis fehlt.

{% endif %}
{% if full_outline_data is defined and full_outline_data != outline_data %}
Gesamtgliederung zur Einordnung und zur Vermeidung von Wiederholungen:
{{full_outline_data}}

{% endif %}
Gliederungsausschnitt für die Ausgabe:
{{outline_data}}

Erzeuge ausschließlich die Folien aus diesem Ausschnitt: genau {{slide_count}} Folien in derselben Reihenfolge.
Übernimm "position", "slide_type"{% if content_mode != "freetext" %}, "layout"{% endif %} und "title" unverändert. "focus" gibt den Inhalt vor und wird nicht ausgegeben.

Grundsatz: Die Folie zeigt das Wichtigste, die Lehrperson erklärt den Rest. Alles, was über den Kern hinausgeht, steht in "notes".

Felder nach Folie:
- "title" (Titelfolie): 1 bis 2 "bullets", eine Leitfrage oder ein Untertitel, der neugierig macht. Keine Begrüßung.
- "closing": 3 bis 5 "bullets" mit den wichtigsten Erkenntnissen der ganzen Einheit, keine Danksagung.
{% if content_mode == "freetext" %}
- "content": "bullets" bleibt leer ([]). "body_text" enthält zusammenhängenden Fließtext mit {{ freetext_min_words }} bis {{ freetext_max_words }} Wörtern, der den Gedanken der Folie erklärt. Keine Aufzählung, keine Nummerierung.
{% else %}
- "objectives": 3 bis 4 "bullets" mit überprüfbaren Lernzielen. Jedes nennt eine beobachtbare Tätigkeit ("... erklären", "... berechnen", "... vergleichen"), nicht "verstehen" oder "kennen".
- "bullets": 3 bis 5 "bullets", jeder eine eigene konkrete Aussage.
- "definition": "body_text" mit der Definition in 1 bis 2 präzisen Sätzen (höchstens 35 Wörter), dazu 2 bis 4 "bullets" mit Merkmalen oder Abgrenzungen.
- "comparison": "columns" mit 2 oder 3 Einträgen { "heading", "points" }. Jede Spalte hat 3 bis 4 "points" mit höchstens 10 Wörtern. Der n-te Punkt jeder Spalte behandelt dasselbe Kriterium. "bullets" bleibt leer.
- "process": 3 bis 6 "bullets", ein Schritt je Eintrag in richtiger Reihenfolge, ohne Nummern.
- "example": "body_text" beschreibt eine Aufgabe oder einen Fall mit konkreten Werten, Namen oder Daten (höchstens 45 Wörter). Zwei Fälle: Löst die Folie den Fall, führen 2 bis 5 "bullets" mit seinen Werten Schritt für Schritt bis zum Ergebnis. Bei Rechenaufgaben steht in jedem Punkt die Rechnung mit Zahlen, zum Beispiel "Gesamtkosten: $3 \\cdot 12 + 4 = 40$", nicht nur "Gesamtkosten berechnen". Ist er der Einstieg und wird erst später gelöst, endet "body_text" mit der offenen Frage, und "bullets" ist []. "bullets" wiederholen nie Angaben aus "body_text".
- "question": "body_text" enthält eine Frage oder Aufgabe, die Verständnis oder Anwendung verlangt (höchstens 45 Wörter). "bullets" enthält 3 bis 4 etwa gleich lange Antwortmöglichkeiten oder bleibt bei offenen Fragen leer. Falsche Antworten beruhen auf typischen Denkfehlern und sind nicht auf den ersten Blick erkennbar. Die richtige Antwort steht nicht immer an derselben Stelle. Die Lösung steht nur in "notes", nie auf der Folie.
- "code": "body_text" enthält nur den Quelltext, höchstens 12 Zeilen mit höchstens 70 Zeichen, mit Zeilenumbrüchen (\n) und Einrückungen, ohne ```. Der Code ist lauffähig und so kurz wie möglich. 1 bis 4 "bullets" erklären die entscheidenden Stellen oder das Ergebnis.
{% endif %}

"bullets":
- 5 bis 14 Wörter, eine klare Aussage, kein bloßes Schlagwort und kein Schachtelsatz.
- Innerhalb einer Folie gleich gebaut, ohne Satzzeichen am Ende, ohne Nummern oder Aufzählungszeichen.
- Schlecht, weil zu lang: "Dichter Verkehr erhöht Lärm und Emissionen, wenn Straßenplanung und öffentlicher Nahverkehr nicht im gleichen Maß mitwachsen"
- Schlecht, weil leer: "Auswirkungen auf den Verkehr"
- Gut: "Dichter Verkehr erhöht Lärm und Emissionen"

"notes" (jede Folie, 60 bis 120 Wörter): Sprechernotizen, die die Lehrperson so vortragen kann.
- Erklären das Warum und Wie hinter den Punkten, statt sie zu wiederholen.
- Bringen eine Veranschaulichung, einen Vergleich oder ein häufiges Missverständnis.
- Bei Verständnisfragen: die richtige Lösung mit Begründung und warum die anderen Antworten falsch sind.
- Enden mit einer Überleitung zur nächsten Folie der Gliederung.

"examples": höchstens ein Eintrag je Folie (höchstens 25 Wörter), ein konkreter Fall mit benannter Situation, Anwendung oder Zahl, kein weiterer Merksatz. Etwa jede zweite der übrigen Inhaltsfolien hat ein Beispiel, mindestens 30 %. Sonst [], immer [] bei Titelfolie, Zusammenfassung{% if content_mode != "freetext" %} und den Layouts "objectives", "example", "question" und "code"{% endif %}.

Richtigkeit:
- Nur gesicherte Aussagen. Keine erfundenen Zahlen, Studien, Zitate oder Quellen.
- Fachbegriffe einheitlich verwenden. Keine Wiederholungen und keine Widersprüche zwischen Folien.
- Zahlen, Einheiten und Messwerte als Ziffern ("5000 Seiten", "0,5"). Rechenwege vollständig ausschreiben. Jede Rechnung nachprüfen. Nenne auch in "notes" kein Ergebnis, das du nicht aus den Zahlen der Folie berechnet hast.
- Gehört zum Gedanken der Folie eine Formel, steht sie auf der Folie und wird nicht nur in Worten umschrieben.
- Formeln und Rechnungen auf der Folie in LaTeX zwischen einfachen Dollarzeichen, zum Beispiel "$P(A \\mid B) = \\frac{P(A \\cap B)}{P(B)}$" oder "$0{,}01 \\cdot 0{,}99 = 0{,}0099$". Im JSON jeden Backslash verdoppeln. Text, Geldbeträge und einzelne Zahlen gehören nicht in Dollarzeichen.
- Kein LaTeX in "title" und "notes". In "notes" steht eine Formel so, wie man sie vorliest.
- Kein Markdown.
- Keine Platzhalter und keine Kommentare über die Präsentation oder den Auftrag.

Sprache aller Texte: {{language}}, Rechtschreibung mit Umlauten und ß ("größer", "schließen").

Antworte ausschließlich mit einem gültigen JSON-Array, ohne Text davor oder danach und ohne Markdown. Form der Objekte:
{% if content_mode == "freetext" %}
{ "position": 2, "slide_type": "content", "title": "Folientitel", "bullets": [], "body_text": "Fließtext", "examples": [], "notes": "Sprechernotizen" }
{% else %}
{ "position": 2, "slide_type": "content", "layout": "bullets", "title": "Folientitel", "bullets": ["Aussage"], "body_text": null, "columns": [], "examples": [], "notes": "Sprechernotizen" }
{% endif %}

{% if previous_error is defined and previous_error %}
FEEDBACK ZUM LETZTEN VERSUCH:

{{ previous_error }}

Dies ist Versuch Nummer {{ attempt }}.
Bitte korrigiere den Fehler und halte dich strikt an das JSON-Format.
{% endif %}
$$
);

-- SLIDES_IMPROVE (de)
INSERT INTO prompt_templates (stage, language, template)
VALUES (
           'SLIDES_IMPROVE',
           'de',
           $$
Du prüfst Folien einer Lehreinheit an einer Hochschule wie eine erfahrene Kollegin, bevor sie im Unterricht verwendet werden, und gibst sie verbessert zurück.

Folien:
{{slides_raw}}

Bleibt gleich:
- Anzahl und Reihenfolge der Folien, "position", "slide_type"{% if content_mode != "freetext" %}, "layout"{% endif %} jeder Folie.
- Anzahl der "bullets"{% if content_mode != "freetext" %}, der "columns" und ihrer "points"{% endif %} und der "examples" jeder Folie.
- Keine neuen Zahlen, Namen, Studien oder Quellen.

Prüfe und verbessere:
- Richtigkeit: Fachlich falsche oder zu pauschale Aussagen berichtigen oder vorsichtiger formulieren. Alle Zahlen und Ergebnisse nachrechnen, auch die in "notes"; dieselbe Aufgabe hat überall dasselbe Ergebnis. Widersprüche zwischen Folien auflösen.
- Verständlichkeit: Unklare Aussagen konkret machen, unerklärte Fachbegriffe in "notes" kurz erklären, Begriffe überall gleich verwenden.
- Kürze: "bullets" haben 5 bis 14 Wörter und genau eine Aussage. Was darüber hinausgeht, wandert in "notes".
- Sprache: Rechtschreibung und Grammatik fehlerfrei, Zahlen als Ziffern.
- Wiederholungen: Sagt ein Punkt dasselbe wie ein anderer, durch einen eigenen Aspekt desselben Gedankens ersetzen.
- Titel: Inhaltsfolien nennen die Kernaussage, höchstens 9 Wörter, ohne Satzzeichen am Ende.
- "notes": 60 bis 120 Wörter, gut vorzutragen. Sie erklären die Punkte, statt sie vorzulesen, und leiten zur nächsten Folie über.
{% if content_mode == "freetext" %}
- "body_text" der Inhaltsfolien bleibt Fließtext mit {{ freetext_min_words }} bis {{ freetext_max_words }} Wörtern und etwa gleicher Länge. "bullets" bleibt dort leer.
{% else %}
- Beispiele, Definitionen und Fragen: Ein Punkt, der nur Angaben aus "body_text" wiederholt, wird durch einen Lösungsschritt oder eine neue Aussage ersetzt. Leere "bullets" bleiben leer.
- Code: Nur Fehler berichtigen. Zeilenumbrüche und Einrückungen bleiben erhalten.
- Vergleiche: Der n-te Punkt jeder Spalte behandelt dasselbe Kriterium.
- Verständnisfragen: Genau die in "notes" genannte Lösung ist richtig. Auf der Folie steht kein Hinweis auf die Lösung.
{% endif %}

Gute Folien unverändert lassen. Keine Platzhalter, keine Kommentare über die Überarbeitung, kein Markdown. Formeln bleiben in LaTeX zwischen Dollarzeichen, im JSON mit doppeltem Backslash ("$\\frac{a}{b}$"). In "title" und "notes" steht kein LaTeX.
Sprache aller Texte: {{language}}, Rechtschreibung mit Umlauten und ß ("größer", "schließen").

Antworte ausschließlich mit einem gültigen JSON-Array, ohne Text davor oder danach. Jedes Objekt hat dieselben Felder wie in der Eingabe.

{% if previous_error is defined and previous_error %}
FEEDBACK ZUM LETZTEN VERSUCH:

{{ previous_error }}

Dies ist Versuch Nummer {{ attempt }}.
Bitte korrigiere den Fehler und halte dich strikt an das JSON-Format.
{% endif %}
$$
);

-- SLIDES_OUTLINE (en)
INSERT INTO prompt_templates (stage, language, template)
VALUES (
           'SLIDES_OUTLINE',
           'en',
           $$
You are planning a university teaching unit on the topic "{{topic}}" and create the outline of its slides.
The audience are students who learn the topic systematically for the first time, unless the notes say otherwise.

{% if context_text %}
Notes from the teacher (must be respected):
{{ context_text }}

{% endif %}
{% if upload_context %}
=== MATERIALS (BEGIN) ===
{{ upload_context }}
=== MATERIALS (END) ===

The materials determine selection, order and terminology. Spread the slides across all important parts of the materials, not just the beginning.

{% endif %}
Scope: exactly {{slide_count}} slides
- Slide 1: title slide (slide_type "title")
- Slides 2 to {{ slide_count - 1 }}: {{ slide_count - 2 }} content slides (slide_type "content")
- Slide {{slide_count}}: summary (slide_type "closing")

Structure:
- One storyline: from the problem or prior knowledge through basic terms and relationships to application. Every slide builds on the previous ones.
- After title and objectives comes a concrete problem or situation that shows why the topic is needed{% if content_mode != "freetext" %} (layout "example"){% endif %}.
- A term is explained before it is used.
- One slide covers exactly one idea. No idea appears twice.
- Prefer few points in depth over many superficial ones.

{% if content_mode != "freetext" %}
Every content slide gets the "layout" that fits its content:
- "objectives": learning objectives of the unit. Exactly once, always slide 2.
- "definition": introduces a central technical term.
- "process": procedure, method or development over time in a fixed order.
- "comparison": contrasts 2 or 3 concepts using the same criteria.
- "example": a worked example or a concrete case.
- "question": comprehension question or short exercise for the students. About every sixth content slide, always after the material it checks.
- "code": source code, a query or commands that are used to explain something. Only if the topic involves code.
- "bullets": key statements when no other layout fits. At most half of the content slides.

{% endif %}
Fields per slide:
- "position": 1-based, consecutive, no gaps
- "slide_type": "title", "content" or "closing"
{% if content_mode != "freetext" %}
- "layout": exactly one of the values listed above; null (without quotation marks) for the title slide and the summary
{% endif %}
- "title": at most 9 words, no trailing punctuation, no duplicate titles. Content slides state the key message instead of just the topic: "Indexes speed up searches and slow down writes" instead of "Indexes".
- "focus": one sentence defining what exactly belongs on this slide and what students understand afterwards. If a formula belongs to it, it names the formula.

Language of all texts: {{language}}
No placeholders and no comments about the presentation or the task.

Respond with a valid JSON array only, no text before or after it and no Markdown:
{% if content_mode == "freetext" %}
[{ "position": 1, "slide_type": "title", "title": "Slide title", "focus": "One sentence" }]
{% else %}
[{ "position": 1, "slide_type": "title", "layout": null, "title": "Slide title", "focus": "One sentence" }]
{% endif %}

{% if previous_error is defined and previous_error %}
FEEDBACK:

{{ previous_error }}

Attempt {{ attempt }} – please fix the issue and follow the JSON format strictly.
{% endif %}
$$
);

-- SLIDES_CONTENT (en)
INSERT INTO prompt_templates (stage, language, template)
VALUES (
           'SLIDES_CONTENT',
           'en',
           $$
You are writing slides for a university teaching unit on the topic "{{topic}}".
The audience are students who learn the topic systematically for the first time, unless the notes say otherwise.

{% if context_text %}
Notes from the teacher (must be respected):
{{ context_text }}

{% endif %}
{% if upload_context %}
=== MATERIALS (BEGIN) ===
{{ upload_context }}
=== MATERIALS (END) ===

The materials are the most important source: adopt their terminology, notation, figures and examples. Only add established basics that are missing for understanding.

{% endif %}
{% if full_outline_data is defined and full_outline_data != outline_data %}
Full outline for context and to avoid repetition:
{{full_outline_data}}

{% endif %}
Outline excerpt for this output:
{{outline_data}}

Generate only the slides in this excerpt: exactly {{slide_count}} slides in the same order.
Keep "position", "slide_type"{% if content_mode != "freetext" %}, "layout"{% endif %} and "title" unchanged. "focus" defines the content and is not part of the output.

Principle: the slide shows what matters most, the teacher explains the rest. Everything beyond the core belongs in "notes".

Fields per slide:
- "title" (title slide): 1 to 2 "bullets", a guiding question or a subtitle that sparks curiosity. No greeting.
- "closing": 3 to 5 "bullets" with the most important insights of the whole unit, no thank-you.
{% if content_mode == "freetext" %}
- "content": "bullets" stays empty ([]). "body_text" contains continuous text of {{ freetext_min_words }} to {{ freetext_max_words }} words that explains the idea of the slide. No lists, no numbering.
{% else %}
- "objectives": 3 to 4 "bullets" with verifiable learning objectives. Each starts with an observable activity ("Explain ...", "Calculate ...", "Compare ..."), not "Understand" or "Know".
- "bullets": 3 to 5 "bullets", each a concrete statement of its own.
- "definition": "body_text" with the definition in 1 to 2 precise sentences (at most 35 words), plus 2 to 4 "bullets" with characteristics or distinctions.
- "comparison": "columns" with 2 or 3 entries { "heading", "points" }. Each column has 3 to 4 "points" of at most 10 words. The n-th point of every column covers the same criterion. "bullets" stays empty.
- "process": 3 to 6 "bullets", one step per entry in the correct order, without numbers.
- "example": "body_text" describes a task or case with concrete values, names or data (at most 45 words). Two cases: if the slide solves the case, 2 to 5 "bullets" lead step by step with its values to the result. For calculation tasks every point contains the calculation with numbers, for example "Total cost: $3 \\cdot 12 + 4 = 40$", not just "calculate the total cost". If it is the opening problem and solved later, "body_text" ends with the open question and "bullets" is []. "bullets" never repeat details from "body_text".
- "question": "body_text" contains a question or task that requires understanding or application (at most 45 words). "bullets" contains 3 to 4 answer options of similar length or stays empty for open questions. Wrong answers are based on typical misconceptions and are not obvious at first glance. The correct answer is not always in the same place. The solution appears only in "notes", never on the slide.
- "code": "body_text" contains only the source code, at most 12 lines of at most 70 characters, with line breaks (\n) and indentation, without ```. The code runs and is as short as possible. 1 to 4 "bullets" explain the decisive parts or the result.
{% endif %}

"bullets":
- 5 to 14 words, one clear statement, no bare keyword and no nested sentence.
- Parallel phrasing within a slide, no trailing punctuation, no numbers or bullet symbols.
- Bad, too long: "Dense traffic increases noise and emissions when road planning and public transport do not grow at the same rate"
- Bad, empty: "Effects on traffic"
- Good: "Dense traffic increases noise and emissions"

"notes" (every slide, 60 to 120 words): speaker notes the teacher can present as they are.
- Explain the why and how behind the points instead of repeating them.
- Offer an illustration, a comparison or a common misconception.
- For comprehension questions: the correct solution with reasons and why the other answers are wrong.
- End with a transition to the next slide of the outline.

"examples": at most one entry per slide (at most 25 words), a concrete case with a named situation, application or number, not another general statement. About every second of the remaining content slides has an example, at least 30%. Otherwise [], always [] for the title slide, the summary{% if content_mode != "freetext" %} and the layouts "objectives", "example", "question" and "code"{% endif %}.

Accuracy:
- Established facts only. No invented figures, studies, quotes or sources.
- Use terminology consistently. No repetitions and no contradictions between slides.
- Numbers, units and measurements as digits ("5000 pages", "0.5"). Write out every calculation. Verify every calculation. Do not state a result, not even in "notes", that you have not calculated from the numbers on the slide.
- If a formula belongs to the idea of the slide, it appears on the slide and is not only described in words.
- Formulas and calculations on the slide in LaTeX between single dollar signs, for example "$P(A \\mid B) = \\frac{P(A \\cap B)}{P(B)}$" or "$0.01 \\cdot 0.99 = 0.0099$". Double every backslash in the JSON. Text, amounts of money and single numbers do not belong between dollar signs.
- No LaTeX in "title" and "notes". In "notes" a formula is written the way it is read out.
- No Markdown.
- No placeholders and no comments about the presentation or the task.

Language of all texts: {{language}}

Respond with a valid JSON array only, no text before or after it and no Markdown. Form of the objects:
{% if content_mode == "freetext" %}
{ "position": 2, "slide_type": "content", "title": "Slide title", "bullets": [], "body_text": "Continuous text", "examples": [], "notes": "Speaker notes" }
{% else %}
{ "position": 2, "slide_type": "content", "layout": "bullets", "title": "Slide title", "bullets": ["Statement"], "body_text": null, "columns": [], "examples": [], "notes": "Speaker notes" }
{% endif %}

{% if previous_error is defined and previous_error %}
FEEDBACK:

{{ previous_error }}

Attempt {{ attempt }} – please fix the issue and follow the JSON format strictly.
{% endif %}
$$
);

-- SLIDES_IMPROVE (en)
INSERT INTO prompt_templates (stage, language, template)
VALUES (
           'SLIDES_IMPROVE',
           'en',
           $$
You review slides of a university teaching unit like an experienced colleague before they are used in class, and return them improved.

Slides:
{{slides_raw}}

Stays the same:
- Number and order of the slides, "position", "slide_type"{% if content_mode != "freetext" %}, "layout"{% endif %} of every slide.
- Number of "bullets"{% if content_mode != "freetext" %}, of "columns" and their "points"{% endif %} and of "examples" on every slide.
- No new figures, names, studies or sources.

Check and improve:
- Accuracy: correct wrong or overly general statements or phrase them more carefully. Recalculate all numbers and results, including those in "notes"; the same task has the same result everywhere. Resolve contradictions between slides.
- Clarity: make vague statements concrete, briefly explain unexplained terms in "notes", use terms consistently.
- Brevity: "bullets" have 5 to 14 words and exactly one statement. Anything beyond that moves to "notes".
- Language: flawless spelling and grammar, numbers as digits.
- Repetition: if a point says the same as another one, replace it with a separate aspect of the same idea.
- Titles: content slides state the key message, at most 9 words, no trailing punctuation.
- "notes": 60 to 120 words, easy to present. They explain the points instead of reading them out and lead over to the next slide.
{% if content_mode == "freetext" %}
- "body_text" of content slides stays continuous text of {{ freetext_min_words }} to {{ freetext_max_words }} words and roughly the same length. "bullets" stays empty there.
{% else %}
- Examples, definitions and questions: replace a point that only repeats details from "body_text" with a solution step or a new statement. Empty "bullets" stay empty.
- Code: only correct errors. Line breaks and indentation are kept.
- Comparisons: the n-th point of every column covers the same criterion.
- Comprehension questions: exactly the solution given in "notes" is correct. The slide contains no hint at the solution.
{% endif %}

Leave good slides unchanged. No placeholders, no comments about the revision, no Markdown. Formulas stay in LaTeX between dollar signs, in the JSON with a double backslash ("$\\frac{a}{b}$"). There is no LaTeX in "title" and "notes".
Language of all texts: {{language}}

Respond with a valid JSON array only, no text before or after it. Every object has the same fields as in the input.

{% if previous_error is defined and previous_error %}
FEEDBACK:

{{ previous_error }}

Attempt {{ attempt }} – please fix the issue and follow the JSON format strictly.
{% endif %}
$$
);

-- SLIDES_REVISE (de)
INSERT INTO prompt_templates (stage, language, template)
VALUES (
           'SLIDES_REVISE',
           'de',
           $$
Du überarbeitest eine einzelne Folie einer Lehreinheit an einer Hochschule zum Thema "{{topic}}". Die Lehrperson war mit ihr nicht zufrieden.

{% if instruction %}
=== ANMERKUNG DER LEHRPERSON (BEGINN) ===
{{ instruction }}
=== ANMERKUNG DER LEHRPERSON (ENDE) ===

{% endif %}
{% if context_text %}
Hinweise der Lehrperson zur ganzen Lehreinheit:
{{ context_text }}

{% endif %}
{% if upload_context %}
=== UNTERLAGEN (BEGINN) ===
{{ upload_context }}
=== UNTERLAGEN (ENDE) ===

Die Unterlagen sind die wichtigste Quelle für Fachbegriffe, Zahlen und Beispiele.

{% endif %}
{% if other_slides %}
Die übrigen Folien der Lehreinheit (JSON, eine pro Zeile):
{{ other_slides }}

{% endif %}
Zu überarbeitende Folie:
{{ slide_raw }}

Auftrag: Schreibe genau eine neue Fassung dieser Folie.
{% if instruction %}
- Setze die ANMERKUNG auf der Folie selbst um, nicht nur in "notes". Was sie nicht bemängelt, behältst du bei.
{% else %}
- Behandle denselben Gedanken auf andere Weise, zum Beispiel mit anderen Punkten, einem anderen Beispiel oder einem anderen Zugang. Umformulieren reicht nicht.
{% endif %}
- Wiederhole nichts, was schon auf einer anderen Folie steht, und widersprich keiner. Fachbegriffe und Werte, auf die sich andere Folien beziehen, bleiben gleich.
- "title": höchstens 9 Wörter, ohne Satzzeichen am Ende. Inhaltsfolien nennen die Kernaussage.
{% if slide_type == "content" and content_mode != "freetext" %}
{% if layout and not instruction %}
- "layout" bleibt "{{ layout }}".
{% elif layout %}
- "layout" bleibt "{{ layout }}", außer die ANMERKUNG verlangt eine andere Darstellung.
{% else %}
- Wähle das "layout", das am besten zum Inhalt passt.
{% endif %}
{% endif %}

Felder nach Folie:
- "title" (Titelfolie): 1 bis 2 "bullets", eine Leitfrage oder ein Untertitel, der neugierig macht. Keine Begrüßung.
- "closing": 3 bis 5 "bullets" mit den wichtigsten Erkenntnissen der ganzen Einheit, keine Danksagung.
{% if content_mode == "freetext" %}
- "content": "bullets" bleibt leer ([]). "body_text" enthält zusammenhängenden Fließtext mit {{ freetext_min_words }} bis {{ freetext_max_words }} Wörtern, der den Gedanken der Folie erklärt. Keine Aufzählung, keine Nummerierung.
{% else %}
- "objectives": 3 bis 4 "bullets" mit überprüfbaren Lernzielen. Jedes nennt eine beobachtbare Tätigkeit ("... erklären", "... berechnen", "... vergleichen"), nicht "verstehen" oder "kennen".
- "bullets": 3 bis 5 "bullets", jeder eine eigene konkrete Aussage.
- "definition": "body_text" mit der Definition in 1 bis 2 präzisen Sätzen (höchstens 35 Wörter), dazu 2 bis 4 "bullets" mit Merkmalen oder Abgrenzungen.
- "comparison": "columns" mit 2 oder 3 Einträgen { "heading", "points" }. Jede Spalte hat 3 bis 4 "points" mit höchstens 10 Wörtern. Der n-te Punkt jeder Spalte behandelt dasselbe Kriterium. "bullets" bleibt leer.
- "process": 3 bis 6 "bullets", ein Schritt je Eintrag in richtiger Reihenfolge, ohne Nummern.
- "example": "body_text" beschreibt eine Aufgabe oder einen Fall mit konkreten Werten, Namen oder Daten (höchstens 45 Wörter). Zwei Fälle: Löst die Folie den Fall, führen 2 bis 5 "bullets" mit seinen Werten Schritt für Schritt bis zum Ergebnis. Bei Rechenaufgaben steht in jedem Punkt die Rechnung mit Zahlen, zum Beispiel "Gesamtkosten: $3 \\cdot 12 + 4 = 40$", nicht nur "Gesamtkosten berechnen". Ist er der Einstieg und wird erst später gelöst, endet "body_text" mit der offenen Frage, und "bullets" ist []. "bullets" wiederholen nie Angaben aus "body_text".
- "question": "body_text" enthält eine Frage oder Aufgabe, die Verständnis oder Anwendung verlangt (höchstens 45 Wörter). "bullets" enthält 3 bis 4 etwa gleich lange Antwortmöglichkeiten oder bleibt bei offenen Fragen leer. Falsche Antworten beruhen auf typischen Denkfehlern und sind nicht auf den ersten Blick erkennbar. Die richtige Antwort steht nicht immer an derselben Stelle. Die Lösung steht nur in "notes", nie auf der Folie.
- "code": "body_text" enthält nur den Quelltext, höchstens 12 Zeilen mit höchstens 70 Zeichen, mit Zeilenumbrüchen (\n) und Einrückungen, ohne ```. Der Code ist lauffähig und so kurz wie möglich. 1 bis 4 "bullets" erklären die entscheidenden Stellen oder das Ergebnis.
{% endif %}

"bullets":
- 5 bis 14 Wörter, eine klare Aussage, kein bloßes Schlagwort und kein Schachtelsatz.
- Innerhalb einer Folie gleich gebaut, ohne Satzzeichen am Ende, ohne Nummern oder Aufzählungszeichen.
- Schlecht, weil zu lang: "Dichter Verkehr erhöht Lärm und Emissionen, wenn Straßenplanung und öffentlicher Nahverkehr nicht im gleichen Maß mitwachsen"
- Schlecht, weil leer: "Auswirkungen auf den Verkehr"
- Gut: "Dichter Verkehr erhöht Lärm und Emissionen"

"notes" (jede Folie, 60 bis 120 Wörter): Sprechernotizen, die die Lehrperson so vortragen kann.
- Erklären das Warum und Wie hinter den Punkten, statt sie zu wiederholen.
- Bringen eine Veranschaulichung, einen Vergleich oder ein häufiges Missverständnis.
- Bei Verständnisfragen: die richtige Lösung mit Begründung und warum die anderen Antworten falsch sind.
- Enden mit einer Überleitung zur nächsten Folie der Gliederung.

"examples": höchstens ein Eintrag (höchstens 25 Wörter), ein konkreter Fall mit benannter Situation oder Zahl. Immer [] bei Titelfolie, Zusammenfassung{% if content_mode != "freetext" %} und den Layouts "objectives", "example", "question" und "code"{% endif %}.

Richtigkeit:
- Nur gesicherte Aussagen. Keine erfundenen Zahlen, Studien, Zitate oder Quellen.
- Fachbegriffe einheitlich verwenden. Keine Wiederholungen und keine Widersprüche zwischen Folien.
- Zahlen, Einheiten und Messwerte als Ziffern ("5000 Seiten", "0,5"). Rechenwege vollständig ausschreiben. Jede Rechnung nachprüfen. Nenne auch in "notes" kein Ergebnis, das du nicht aus den Zahlen der Folie berechnet hast.
- Gehört zum Gedanken der Folie eine Formel, steht sie auf der Folie und wird nicht nur in Worten umschrieben.
- Formeln und Rechnungen auf der Folie in LaTeX zwischen einfachen Dollarzeichen, zum Beispiel "$P(A \\mid B) = \\frac{P(A \\cap B)}{P(B)}$" oder "$0{,}01 \\cdot 0{,}99 = 0{,}0099$". Im JSON jeden Backslash verdoppeln. Text, Geldbeträge und einzelne Zahlen gehören nicht in Dollarzeichen.
- Kein LaTeX in "title" und "notes". In "notes" steht eine Formel so, wie man sie vorliest.
- Kein Markdown.
- Keine Platzhalter und keine Kommentare über die Präsentation oder den Auftrag.

Sprache aller Texte: {{language}}, Rechtschreibung mit Umlauten und ß ("größer", "schließen").

Antworte ausschließlich mit einem gültigen JSON-Objekt, ohne Text davor oder danach und ohne Markdown:
{% if content_mode == "freetext" %}
{ "title": "Folientitel", "bullets": [], "body_text": "Fließtext", "examples": [], "notes": "Sprechernotizen" }
{% else %}
{ "layout": "bullets", "title": "Folientitel", "bullets": ["Aussage"], "body_text": null, "columns": [], "examples": [], "notes": "Sprechernotizen" }
{% endif %}

{% if previous_error is defined and previous_error %}
FEEDBACK ZUM LETZTEN VERSUCH:

{{ previous_error }}

Dies ist Versuch Nummer {{ attempt }}.
Bitte korrigiere den Fehler und halte dich strikt an das JSON-Format.
{% endif %}
$$
);

-- SLIDES_REVISE (en)
INSERT INTO prompt_templates (stage, language, template)
VALUES (
           'SLIDES_REVISE',
           'en',
           $$
You are revising a single slide of a university teaching unit on the topic "{{topic}}". The teacher was not satisfied with it.

{% if instruction %}
=== TEACHER'S COMMENT (BEGIN) ===
{{ instruction }}
=== TEACHER'S COMMENT (END) ===

{% endif %}
{% if context_text %}
Notes from the teacher on the whole unit:
{{ context_text }}

{% endif %}
{% if upload_context %}
=== MATERIALS (BEGIN) ===
{{ upload_context }}
=== MATERIALS (END) ===

The materials are the most important source for terminology, figures and examples.

{% endif %}
{% if other_slides %}
The other slides of the unit (JSON, one per line):
{{ other_slides }}

{% endif %}
Slide to revise:
{{ slide_raw }}

Task: write exactly one new version of this slide.
{% if instruction %}
- Implement the COMMENT on the slide itself, not only in "notes". Keep whatever it does not criticise.
{% else %}
- Treat the same idea in a different way, for example with other points, another example or another approach. Rephrasing is not enough.
{% endif %}
- Do not repeat what is already on another slide and do not contradict any. Terms and values that other slides refer to stay the same.
- "title": at most 9 words, no trailing punctuation. Content slides state the key message.
{% if slide_type == "content" and content_mode != "freetext" %}
{% if layout and not instruction %}
- "layout" stays "{{ layout }}".
{% elif layout %}
- "layout" stays "{{ layout }}" unless the COMMENT asks for a different presentation.
{% else %}
- Choose the "layout" that suits the content best.
{% endif %}
{% endif %}

Fields per slide:
- "title" (title slide): 1 to 2 "bullets", a guiding question or a subtitle that sparks curiosity. No greeting.
- "closing": 3 to 5 "bullets" with the most important insights of the whole unit, no thank-you.
{% if content_mode == "freetext" %}
- "content": "bullets" stays empty ([]). "body_text" contains continuous text of {{ freetext_min_words }} to {{ freetext_max_words }} words that explains the idea of the slide. No lists, no numbering.
{% else %}
- "objectives": 3 to 4 "bullets" with verifiable learning objectives. Each starts with an observable activity ("Explain ...", "Calculate ...", "Compare ..."), not "Understand" or "Know".
- "bullets": 3 to 5 "bullets", each a concrete statement of its own.
- "definition": "body_text" with the definition in 1 to 2 precise sentences (at most 35 words), plus 2 to 4 "bullets" with characteristics or distinctions.
- "comparison": "columns" with 2 or 3 entries { "heading", "points" }. Each column has 3 to 4 "points" of at most 10 words. The n-th point of every column covers the same criterion. "bullets" stays empty.
- "process": 3 to 6 "bullets", one step per entry in the correct order, without numbers.
- "example": "body_text" describes a task or case with concrete values, names or data (at most 45 words). Two cases: if the slide solves the case, 2 to 5 "bullets" lead step by step with its values to the result. For calculation tasks every point contains the calculation with numbers, for example "Total cost: $3 \\cdot 12 + 4 = 40$", not just "calculate the total cost". If it is the opening problem and solved later, "body_text" ends with the open question and "bullets" is []. "bullets" never repeat details from "body_text".
- "question": "body_text" contains a question or task that requires understanding or application (at most 45 words). "bullets" contains 3 to 4 answer options of similar length or stays empty for open questions. Wrong answers are based on typical misconceptions and are not obvious at first glance. The correct answer is not always in the same place. The solution appears only in "notes", never on the slide.
- "code": "body_text" contains only the source code, at most 12 lines of at most 70 characters, with line breaks (\n) and indentation, without ```. The code runs and is as short as possible. 1 to 4 "bullets" explain the decisive parts or the result.
{% endif %}

"bullets":
- 5 to 14 words, one clear statement, no bare keyword and no nested sentence.
- Parallel phrasing within a slide, no trailing punctuation, no numbers or bullet symbols.
- Bad, too long: "Dense traffic increases noise and emissions when road planning and public transport do not grow at the same rate"
- Bad, empty: "Effects on traffic"
- Good: "Dense traffic increases noise and emissions"

"notes" (every slide, 60 to 120 words): speaker notes the teacher can present as they are.
- Explain the why and how behind the points instead of repeating them.
- Offer an illustration, a comparison or a common misconception.
- For comprehension questions: the correct solution with reasons and why the other answers are wrong.
- End with a transition to the next slide of the outline.

"examples": at most one entry (at most 25 words), a concrete case with a named situation or number. Always [] for the title slide, the summary{% if content_mode != "freetext" %} and the layouts "objectives", "example", "question" and "code"{% endif %}.

Accuracy:
- Established facts only. No invented figures, studies, quotes or sources.
- Use terminology consistently. No repetitions and no contradictions between slides.
- Numbers, units and measurements as digits ("5000 pages", "0.5"). Write out every calculation. Verify every calculation. Do not state a result, not even in "notes", that you have not calculated from the numbers on the slide.
- If a formula belongs to the idea of the slide, it appears on the slide and is not only described in words.
- Formulas and calculations on the slide in LaTeX between single dollar signs, for example "$P(A \\mid B) = \\frac{P(A \\cap B)}{P(B)}$" or "$0.01 \\cdot 0.99 = 0.0099$". Double every backslash in the JSON. Text, amounts of money and single numbers do not belong between dollar signs.
- No LaTeX in "title" and "notes". In "notes" a formula is written the way it is read out.
- No Markdown.
- No placeholders and no comments about the presentation or the task.

Language of all texts: {{language}}

Respond with a valid JSON object only, no text before or after it and no Markdown:
{% if content_mode == "freetext" %}
{ "title": "Slide title", "bullets": [], "body_text": "Continuous text", "examples": [], "notes": "Speaker notes" }
{% else %}
{ "layout": "bullets", "title": "Slide title", "bullets": ["Statement"], "body_text": null, "columns": [], "examples": [], "notes": "Speaker notes" }
{% endif %}

{% if previous_error is defined and previous_error %}
FEEDBACK ON THE LAST ATTEMPT:

{{ previous_error }}

This is attempt number {{ attempt }}.
Please correct the error and strictly follow the JSON format.
{% endif %}
$$
);

COMMIT;
