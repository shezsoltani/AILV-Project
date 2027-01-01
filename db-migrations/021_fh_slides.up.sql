-- ============================================================================
-- Migration 021 (UP): Folien nach dem Muster der FH-Folien
--
-- Eigenschaften:
--   * Prompt-Vorlagen der Folien (de, en): kurze Titel, Unterpunkte, Agenda, Kapitelfolien,
--     ein Fallbeispiel mit seiner Lösung als Einstieg und eine Teamdiskussion
--   * wiederholbar, setzt 018 voraus
--   * Text identisch mit db-init/03_slides_templates.sql
--
-- Ausfuehren (Docker, nur lokal):
--   docker-compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 \
--       < db-migrations/021_fh_slides.up.sql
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
- Roter Faden: Die ganze Einheit beantwortet eine einzige Frage: Wie löst das Thema das Problem aus dem Fallbeispiel? Nach der Lösung erklärt jede Folie den nächsten Teil der Antwort, in dieser Reihenfolge: welche Begriffe man braucht, wie es funktioniert, wie man es einsetzt, wo es an Grenzen stößt. Jede Folie greift die Frage auf, die die vorherige offenlässt. Was nichts zur Antwort beiträgt, kommt nicht vor.
{% set case = 4 if content_mode != "freetext" and slide_count >= 12 else 3 %}{% set has_discussion = content_mode != "freetext" and slide_count >= 10 %}
{% if slide_count >= 8 %}
- Feste Plätze: Folie 2 Lernziele{% if case == 4 %}, Folie 3 Agenda{% endif %}, Folie {{ case }} Fallbeispiel, Folie {{ case + 1 }} Lösung, Folien {{ case + 2 }} bis {{ slide_count - (2 if has_discussion else 1) }} Stoff{% if has_discussion %}, Folie {{ slide_count - 1 }} Teamdiskussion{% endif %}, Folie {{ slide_count }} Zusammenfassung mit dem Titel "Zusammenfassung".
{% else %}
- Anfang, genau in dieser Reihenfolge: Titel, Lernziele, Fallbeispiel, Lösung. Danach folgt der Stoff.
{% endif %}
- Jede Stofffolie vermittelt etwas Neues. Zusammenfassungen, "Wichtige Erkenntnisse", Ausblicke und Wiederholungen sind kein Stoff. Bleiben Folien übrig, erkläre ein Teilthema genauer.
- Fallbeispiel: genau 1 Folie{% if content_mode != "freetext" %} mit Layout "example"{% endif %}. Eine erfundene Person oder kleine Firma steht vor einem konkreten Problem, das man genau mit dem Thema dieser Einheit löst. Keine echten Firmen oder bekannten Personen. Wähle eine Situation, die Studierende aus Alltag oder Beruf kennen. Geben Hinweise oder Unterlagen einen Fall vor, nimm diesen. Danach kommt die Person nur noch in der Zusammenfassung vor.
- Lösung: Die Folie direkt danach{% if content_mode != "freetext" %} mit Layout "definition"{% endif %} löst dieses Problem und stellt damit das Thema der Einheit vor: was es ist und warum es genau hier hilft. Ihr Titel beginnt mit "Die Lösung: ", dann folgt das Thema.
{% if content_mode != "freetext" and slide_count >= 10 %}
- Teamdiskussion: genau 1 Folie mit Layout "discussion", direkt vor der Zusammenfassung.
{% endif %}
- Ein Begriff wird erklärt, bevor er verwendet wird.
- Eine Folie behandelt genau einen Gedanken. Kein Gedanke kommt zweimal vor.
- Lieber wenige Punkte gründlich als viele oberflächlich.

{% if content_mode != "freetext" %}
Jede Inhaltsfolie bekommt das "layout", das zu ihrem Inhalt passt:
- "objectives": Lernziele der Einheit. Genau einmal, immer Folie 2.
- "agenda": Übersicht der Kapitel. {% if slide_count >= 12 %}Genau einmal, immer Folie 3. "title" ist "Agenda", "focus" nennt {% if slide_count < 25 %}genau 3{% else %}3 bis 5{% endif %} Kapitel, denen die Folien nach der Lösung in dieser Reihenfolge folgen. Ein Kapitel fasst mehrere Folien zusammen und hat einen fachlichen Namen aus dem Thema, zum Beispiel "Images und Container" statt "Grundbegriffe" und "Container im Betrieb" statt "Anwendung". Auch Folientitel beginnen nie mit "Grundbegriffe: " oder "Anwendung: ".{% else %}Bei diesem Umfang nicht verwenden.{% endif %}
- "section": Kapitelfolie, die nur den Namen des Kapitels zeigt. {% if slide_count >= 17 %}Steht nach der Lösung vor jedem Kapitel der Agenda und heißt genau wie dort. Danach folgen je Kapitel mindestens {{ [4, (slide_count - 10) // 3] | min }} Inhaltsfolien. Nie 2 Kapitelfolien hintereinander.{% else %}Bei diesem Umfang nicht verwenden.{% endif %}
- "definition": führt einen zentralen Fachbegriff ein.
- "process": Ablauf, Verfahren, Rechenweg oder zeitliche Entwicklung in fester Reihenfolge.
- "comparison": stellt 2 oder 3 Konzepte nach denselben Kriterien gegenüber.
- "example": das Fallbeispiel. Genau einmal, direkt vor der Lösung.
- "discussion": Teamdiskussion, in der Kleingruppen offene Fragen zum bisherigen Stoff besprechen. Höchstens einmal.
- "code": Quelltext, Abfrage oder Befehle, an denen etwas erklärt wird. Nur wenn das Thema mit Code zu tun hat.
- "bullets": Hauptpunkte mit Unterpunkten, die übliche Vorlesungsfolie für Eigenschaften, Gründe, Aufgaben, Arten oder Vor- und Nachteile. Mindestens {{ slide_count // 4 }} Folien, höchstens die Hälfte der Inhaltsfolien.

{% endif %}
Felder je Folie:
- "position": 1-basiert, fortlaufend ohne Lücken
- "slide_type": "title", "content" oder "closing"
{% if content_mode != "freetext" %}
- "layout": genau einer der oben genannten Werte; null (ohne Anführungszeichen) bei Titelfolie und Zusammenfassung
{% endif %}
- "title": kurzes Thema der Folie mit 1 bis 6 Wörtern, kein ganzer Satz, ohne Satzzeichen am Ende, kein Titel doppelt: "Vor- und Nachteile von Indizes" statt "Indizes beschleunigen Suchen und bremsen Schreibzugriffe". Die Aussage gehört in die Punkte. Nicht "Definition von Firewall", sondern "Firewall". Die Titelfolie nennt das Thema der Einheit. {% if content_mode != "freetext" %}Jeder Titel mit Layout "example" beginnt mit "Fallbeispiel: ", jeder mit Layout "discussion" mit "Teamdiskussion: "{% else %}Der Titel der Folie, die den Fall vorstellt, beginnt mit "Fallbeispiel: "{% endif %}, danach folgen 1 bis 5 Wörter.
- "focus": ein Satz, der festlegt, was genau auf diese Folie gehört und was die Studierenden danach verstehen. Gehört eine Formel dazu, nennt er sie.
- "example": fast immer null, im Zweifel null. Nur wenn der Inhalt so abstrakt oder kompliziert ist, dass man ihn ohne Beispiel kaum versteht, ein Satz mit einem kurzen Beispiel, das genau die schwierige Stelle klärt. Höchstens {{ [1, slide_count // 7] | max }} Folien der ganzen Einheit haben eines{% if content_mode != "freetext" %}, nur bei Layout "definition", "bullets", "process" oder "comparison" und nie auf der Folie mit der Lösung{% endif %}. Nie mit der Person aus dem Fallbeispiel.
- "link": ein Satz, welche Frage nach der vorherigen Folie offen ist und wie diese Folie sie beantwortet; null bei der Titelfolie.

Sprache aller Texte: {{language}}, Rechtschreibung mit Umlauten und ß ("größer", "schließen").
Keine Platzhalter und keine Kommentare über die Präsentation oder den Auftrag.

Antworte ausschließlich mit einem gültigen JSON-Array, ohne Text davor oder danach und ohne Markdown:
{% if content_mode == "freetext" %}
[{ "position": 1, "slide_type": "title", "title": "Folientitel", "focus": "Ein Satz", "example": null, "link": null }]
{% else %}
[{ "position": 1, "slide_type": "title", "layout": null, "title": "Folientitel", "focus": "Ein Satz", "example": null, "link": null }]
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
Übernimm "position", "slide_type"{% if content_mode != "freetext" %}, "layout"{% endif %} und "title" unverändert. "focus", "example" und "link" geben den Inhalt vor und werden nicht ausgegeben.

Grundsatz: Die Folie zeigt das Wichtigste, die Lehrperson erklärt den Rest. Alles, was über den Kern hinausgeht, steht in "notes".

Felder nach Folie:
- "title" (Titelfolie): 1 bis 2 "bullets", eine Leitfrage oder ein Untertitel, der neugierig macht. Keine Begrüßung.
- "closing": 3 bis 5 "bullets" mit den wichtigsten Erkenntnissen der ganzen Einheit, keine Danksagung und kein Ausblick auf weitere Einheiten. Der erste beantwortet die Frage aus dem Fallbeispiel.
{% if content_mode == "freetext" %}
- "content": "bullets" bleibt leer ([]). "body_text" enthält zusammenhängenden Fließtext mit {{ freetext_min_words }} bis {{ freetext_max_words }} Wörtern, der den Gedanken der Folie erklärt. Keine Aufzählung, keine Nummerierung.
{% else %}
- "objectives": 3 bis 4 "bullets" mit überprüfbaren Lernzielen. Jedes nennt eine beobachtbare Tätigkeit ("... erklären", "... berechnen", "... vergleichen"), nicht "verstehen" oder "kennen".
- "agenda": 3 bis 5 "bullets" mit den Kapiteln aus "focus", in derselben Reihenfolge. Nie die einzelnen Folien auflisten. Gibt es Kapitelfolien, heißen die Einträge genau wie diese. Ohne Unterpunkte.
- "section": "bullets" ist []. Die Folie zeigt nur den Titel, "notes" leitet mit 30 bis 60 Wörtern in das Kapitel ein.
- "bullets": 2 bis 5 Hauptpunkte in "bullets". Mindestens 2 davon haben 1 bis 3 Unterpunkte, die direkt dahinter stehen und Gründe, Eigenschaften, Folgen oder Beispiele nennen. Insgesamt 6 bis 9 Einträge.
- "definition": "body_text" mit der Definition in 1 bis 2 präzisen Sätzen (höchstens 35 Wörter), dazu 2 bis 4 "bullets" mit Merkmalen oder Abgrenzungen. Auf der Folie mit der Lösung sagt "body_text", was das Thema ist und wie es das Problem aus dem Fallbeispiel löst, und die "bullets" nennen die Eigenschaften, die das möglich machen.
- "comparison": "columns" mit 2 oder 3 Einträgen { "heading", "points" }. Jede Spalte hat 3 bis 4 "points" mit höchstens 10 Wörtern. Der n-te Punkt jeder Spalte behandelt dasselbe Kriterium. "bullets" bleibt leer.
- "process": 3 bis 6 "bullets", ein Schritt je Eintrag in richtiger Reihenfolge, ohne Nummern.
- "example": Fallbeispiel. "body_text" erzählt in 2 bis 3 kurzen Sätzen (zusammen 25 bis 40 Wörter), was die Person vorhat, was dabei schiefgeht und welche Folge das hat. Keine Nebensächlichkeiten und nichts doppelt. Danach steht in einer eigenen Zeile (\n) immer eine offene Frage mit Fragezeichen, wie die Person sie selbst stellen würde. Die Lösung wird nicht verraten. "bullets" ist []. Muster: "Mara will ihr erstes Brot verkaufen und backt es bei 300 statt 220 Grad. Nach 15 Minuten ist die Kruste schwarz, innen ist der Teig noch roh.\nWie gelingt Mara ein Brot, das innen gar und außen knusprig ist?"
- "discussion": "body_text" leitet eine Diskussion in Kleingruppen an, "bullets" ist []. Vier Teile, getrennt durch eine Leerzeile (\n\n): Zeit, Auftrag mit 2 Fragen in je einer eigenen Zeile (\n), Sammeln, Vorstellen. Zum Beispiel: "Zeit: 10 Minuten\n\nDiskutieren Sie in Gruppen zu 4 bis 5 Personen:\nWelche Vorteile haben häufige kleine Releases?\nWelche Risiken erwarten Sie dabei?\n\nSammeln Sie Ihre Antworten in Stichworten.\n\nStellen Sie Ihre Ergebnisse im Plenum vor." Die Fragen sind offen, haben mehrere vertretbare Antworten und lassen sich mit dem bisherigen Stoff begründen, zum Beispiel Abwägungen, Entscheidungen im durchgehenden Fall oder eigene Erfahrungen. Keine Wissensfragen, keine Ja-Nein-Fragen, keine Antwortmöglichkeiten. Höchstens 20 Wörter je Frage. Mögliche Antworten stehen nur in "notes".
- "code": "body_text" enthält nur den Quelltext, höchstens 12 Zeilen mit höchstens 70 Zeichen, mit Zeilenumbrüchen (\n) und Einrückungen, ohne ```. Der Code ist lauffähig und so kurz wie möglich. 1 bis 4 "bullets" erklären die entscheidenden Stellen oder das Ergebnis.
{% endif %}

"bullets":
- 5 bis 14 Wörter, eine klare Aussage, kein bloßes Schlagwort und kein Schachtelsatz.
- Innerhalb einer Folie gleich gebaut, ohne Satzzeichen am Ende, ohne Nummern oder Aufzählungszeichen.
{% if content_mode != "freetext" %}
- Unterpunkte sind eigene Einträge, die mit "- " beginnen, und haben 2 bis 12 Wörter. Nur ein Punkt mit Unterpunkten darf ein kurzer Oberbegriff sein: ["Vorteile", "- Findet einzelne Werte ohne vollständigen Durchlauf", "- Liefert sortierte Ausgaben", "Lohnt sich vor allem bei häufigen Suchen"]. Der erste Eintrag ist immer ein Hauptpunkt. Nur in den Layouts "bullets", "definition" und "code".
{% endif %}
- Schlecht, weil zu lang: "Dichter Verkehr erhöht Lärm und Emissionen, wenn Straßenplanung und öffentlicher Nahverkehr nicht im gleichen Maß mitwachsen"
- Schlecht, weil leer: "Auswirkungen auf den Verkehr"
- Gut: "Dichter Verkehr erhöht Lärm und Emissionen"

"notes" (jede Folie, 60 bis 120 Wörter): Sprechernotizen, die die Lehrperson so vortragen kann.
- Erklären das Warum und Wie hinter den Punkten, statt sie zu wiederholen.
- Bringen eine Veranschaulichung, einen Vergleich oder ein häufiges Missverständnis.
- Bei Teamdiskussionen: 2 bis 3 Antworten, die die Gruppen nennen könnten, und worauf die Lehrperson beim Besprechen achtet.
- Knüpfen am Anfang mit dem Gedanken aus "link" an die vorherige Folie an.

"examples": [] bei jeder Folie, die in der Gliederung kein "example" hat. Sonst genau ein Eintrag aus 1 bis 3 kurzen Sätzen mit höchstens 40 Wörtern, der das "example" der Gliederung ausführt.
- Macht genau die schwierige Stelle verständlich und sagt etwas, das die Punkte der Folie nicht sagen. Ohne die Person aus dem Fallbeispiel.
- Befehle und Werte ohne Anführungszeichen aus Markdown schreiben. Was passiert, muss fachlich stimmen.

Richtigkeit:
- Nur gesicherte Aussagen. Keine erfundenen Zahlen, Studien, Zitate oder Quellen. Ausgedacht sein dürfen nur Namen und einfache Werte des Falls, nie Messwerte oder Vergleichszahlen.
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
{ "position": 2, "slide_type": "content", "layout": "bullets", "title": "Folientitel", "bullets": ["Hauptpunkt", "- Unterpunkt", "- Unterpunkt", "Hauptpunkt", "- Unterpunkt"], "body_text": null, "columns": [], "examples": [], "notes": "Sprechernotizen" }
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
- Anzahl der "bullets"{% if content_mode != "freetext" %}, der "columns" und ihrer "points"{% endif %} jeder Folie.
- Keine neuen Zahlen, Namen, Studien oder Quellen.

Prüfe und verbessere:
- Richtigkeit: Fachlich falsche oder zu pauschale Aussagen berichtigen oder vorsichtiger formulieren. Alle Zahlen und Ergebnisse nachrechnen, auch die in "notes"; dieselbe Aufgabe hat überall dasselbe Ergebnis. Widersprüche zwischen Folien auflösen.
- Verständlichkeit: Unklare Aussagen konkret machen, unerklärte Fachbegriffe in "notes" kurz erklären, Begriffe überall gleich verwenden.
- Kürze: "bullets" haben 5 bis 14 Wörter und genau eine Aussage. Was darüber hinausgeht, wandert in "notes".{% if content_mode != "freetext" %} Einträge mit "- " am Anfang sind Unterpunkte (2 bis 12 Wörter) und behalten das Zeichen und ihre Stelle. Ein Punkt mit Unterpunkten darf ein kurzer Oberbegriff sein.{% endif %}
- Sprache: Rechtschreibung und Grammatik fehlerfrei, Zahlen als Ziffern.
- "examples": Nur vorhandene Beispiele berichtigen, höchstens 40 Wörter. Leere bleiben leer. Wiederholt ein Beispiel nur einen Punkt der Folie, setze [].
- Roter Faden: Jede Folie schließt an die vorherige an und führt zur Antwort auf die Frage aus dem Fallbeispiel. Die Folie mit der Lösung löst genau dieses Problem. Stellt "notes" den Anschluss nicht her, ergänze ihn am Anfang.
- Wiederholungen: Sagt ein Punkt dasselbe wie ein anderer, durch einen eigenen Aspekt desselben Gedankens ersetzen.
- Titel: kurzes Thema der Folie mit 1 bis 6 Wörtern, kein ganzer Satz, ohne Satzzeichen am Ende. Der Anfang "Fallbeispiel: ", "Die Lösung: " oder "Teamdiskussion: " bleibt stehen.{% if content_mode != "freetext" %} Titel von Kapitelfolien ("section") und die Punkte der Agenda bleiben unverändert.{% endif %}
- "notes": 60 bis 120 Wörter, gut vorzutragen. Sie erklären die Punkte, statt sie vorzulesen, und leiten zur nächsten Folie über.
{% if content_mode == "freetext" %}
- "body_text" der Inhaltsfolien bleibt Fließtext mit {{ freetext_min_words }} bis {{ freetext_max_words }} Wörtern und etwa gleicher Länge. "bullets" bleibt dort leer.
{% else %}
- Fallbeispiele und Definitionen: Ein Punkt, der nur Angaben aus "body_text" wiederholt, wird durch einen Lösungsschritt oder eine neue Aussage ersetzt. Leere "bullets" bleiben leer.
- Code: Nur Fehler berichtigen. Zeilenumbrüche und Einrückungen bleiben erhalten.
- Vergleiche: Der n-te Punkt jeder Spalte behandelt dasselbe Kriterium.
- Fallbeispiele: "body_text" hat höchstens 50 Wörter, wird nie länger und nennt nie das Ergebnis.
- Teamdiskussionen: Die Fragen bleiben offen, Zeilenumbrüche und Leerzeilen in "body_text" bleiben erhalten. Auf der Folie steht kein Hinweis auf mögliche Antworten.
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
- One storyline: the whole unit answers a single question: how does the topic solve the problem from the case study? After the solution every slide explains the next part of the answer, in this order: which terms you need, how it works, how to use it, where it reaches its limits. Every slide takes up the question the previous one leaves open. Anything that does not contribute to the answer is left out.
{% set case = 4 if content_mode != "freetext" and slide_count >= 12 else 3 %}{% set has_discussion = content_mode != "freetext" and slide_count >= 10 %}
{% if slide_count >= 8 %}
- Fixed places: slide 2 objectives{% if case == 4 %}, slide 3 agenda{% endif %}, slide {{ case }} case study, slide {{ case + 1 }} solution, slides {{ case + 2 }} to {{ slide_count - (2 if has_discussion else 1) }} material{% if has_discussion %}, slide {{ slide_count - 1 }} team discussion{% endif %}, slide {{ slide_count }} summary with the title "Summary".
{% else %}
- Beginning, exactly in this order: title, objectives, case study, solution. The material follows after that.
{% endif %}
- Every material slide teaches something new. Summaries, "key takeaways", outlooks and repetitions are not material. If slides are left over, explain a subtopic in more detail.
- Case study: exactly 1 slide{% if content_mode != "freetext" %} with the layout "example"{% endif %}. An invented person or small company faces a concrete problem that is solved by exactly the topic of this unit. No real companies or well-known people. Pick a situation that students know from everyday life or work. If notes or materials provide a case, use that one. After that the person only appears again in the summary.
- Solution: the slide directly after it{% if content_mode != "freetext" %} with the layout "definition"{% endif %} solves this problem and thereby introduces the topic of the unit: what it is and why it helps exactly here. Its title starts with "The Solution: ", followed by the topic.
{% if content_mode != "freetext" and slide_count >= 10 %}
- Team discussion: exactly 1 slide with the layout "discussion", directly before the summary.
{% endif %}
- A term is explained before it is used.
- One slide covers exactly one idea. No idea appears twice.
- Prefer few points in depth over many superficial ones.

{% if content_mode != "freetext" %}
Every content slide gets the "layout" that fits its content:
- "objectives": learning objectives of the unit. Exactly once, always slide 2.
- "agenda": overview of the chapters. {% if slide_count >= 12 %}Exactly once, always slide 3. "title" is "Agenda", "focus" names {% if slide_count < 25 %}exactly 3{% else %}3 to 5{% endif %} chapters that the slides after the solution follow in this order. One chapter covers several slides and has a specific name from the topic, for example "Images and Containers" instead of "Basics" and "Running Containers" instead of "Application". Slide titles never start with "Basics: " or "Application: " either.{% else %}Do not use for this number of slides.{% endif %}
- "section": chapter slide that only shows the name of the chapter. {% if slide_count >= 17 %}Comes after the solution before every chapter of the agenda and has exactly the same name. At least {{ [4, (slide_count - 10) // 3] | min }} content slides follow in each chapter. Never 2 chapter slides in a row.{% else %}Do not use for this number of slides.{% endif %}
- "definition": introduces a central technical term.
- "process": procedure, method, calculation or development over time in a fixed order.
- "comparison": contrasts 2 or 3 concepts using the same criteria.
- "example": the case study. Exactly once, directly before the solution.
- "discussion": team discussion in which small groups talk about open questions on the material covered so far. At most once.
- "code": source code, a query or commands that are used to explain something. Only if the topic involves code.
- "bullets": main points with sub-points, the usual lecture slide for characteristics, reasons, tasks, types or pros and cons. At least {{ slide_count // 4 }} slides, at most half of the content slides.

{% endif %}
Fields per slide:
- "position": 1-based, consecutive, no gaps
- "slide_type": "title", "content" or "closing"
{% if content_mode != "freetext" %}
- "layout": exactly one of the values listed above; null (without quotation marks) for the title slide and the summary
{% endif %}
- "title": short topic of the slide with 1 to 6 words, not a full sentence, no trailing punctuation, no duplicate titles: "Pros and Cons of Indexes" instead of "Indexes speed up searches and slow down writes". The statement belongs in the points. Not "Definition of Firewall" but "Firewall". The title slide names the topic of the unit. {% if content_mode != "freetext" %}Every title with the layout "example" starts with "Case Study: ", every title with the layout "discussion" with "Team Discussion: "{% else %}The title of the slide that introduces the case starts with "Case Study: "{% endif %}, followed by 1 to 5 words.
- "focus": one sentence defining what exactly belongs on this slide and what students understand afterwards. If a formula belongs to it, it names the formula.
- "example": almost always null, null when in doubt. Only if the content is so abstract or complicated that it is hard to understand without an example, one sentence with a short example that clarifies exactly the difficult part. At most {{ [1, slide_count // 7] | max }} slides of the whole unit have one{% if content_mode != "freetext" %}, only with the layout "definition", "bullets", "process" or "comparison" and never on the slide with the solution{% endif %}. Never with the person from the case study.
- "link": one sentence on which question is open after the previous slide and how this slide answers it; null for the title slide.

Language of all texts: {{language}}
No placeholders and no comments about the presentation or the task.

Respond with a valid JSON array only, no text before or after it and no Markdown:
{% if content_mode == "freetext" %}
[{ "position": 1, "slide_type": "title", "title": "Slide title", "focus": "One sentence", "example": null, "link": null }]
{% else %}
[{ "position": 1, "slide_type": "title", "layout": null, "title": "Slide title", "focus": "One sentence", "example": null, "link": null }]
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
Keep "position", "slide_type"{% if content_mode != "freetext" %}, "layout"{% endif %} and "title" unchanged. "focus", "example" and "link" define the content and are not part of the output.

Principle: the slide shows what matters most, the teacher explains the rest. Everything beyond the core belongs in "notes".

Fields per slide:
- "title" (title slide): 1 to 2 "bullets", a guiding question or a subtitle that sparks curiosity. No greeting.
- "closing": 3 to 5 "bullets" with the most important insights of the whole unit, no thank-you note and no outlook on further units. The first one answers the question from the case study.
{% if content_mode == "freetext" %}
- "content": "bullets" stays empty ([]). "body_text" contains continuous text of {{ freetext_min_words }} to {{ freetext_max_words }} words that explains the idea of the slide. No lists, no numbering.
{% else %}
- "objectives": 3 to 4 "bullets" with verifiable learning objectives. Each starts with an observable activity ("Explain ...", "Calculate ...", "Compare ..."), not "Understand" or "Know".
- "agenda": 3 to 5 "bullets" with the chapters from "focus", in the same order. Never list the individual slides. If there are chapter slides, the entries have exactly the same names. No sub-points.
- "section": "bullets" is []. The slide only shows the title, "notes" introduces the chapter in 30 to 60 words.
- "bullets": 2 to 5 main points in "bullets". At least 2 of them have 1 to 3 sub-points that follow directly and give reasons, characteristics, consequences or examples. 6 to 9 entries in total.
- "definition": "body_text" with the definition in 1 to 2 precise sentences (at most 35 words), plus 2 to 4 "bullets" with characteristics or distinctions. On the slide with the solution "body_text" says what the topic is and how it solves the problem from the case study, and the "bullets" name the characteristics that make this possible.
- "comparison": "columns" with 2 or 3 entries { "heading", "points" }. Each column has 3 to 4 "points" of at most 10 words. The n-th point of every column covers the same criterion. "bullets" stays empty.
- "process": 3 to 6 "bullets", one step per entry in the correct order, without numbers.
- "example": case study. "body_text" tells in 2 to 3 short sentences (25 to 40 words in total) what the person plans, what goes wrong and what the consequence is. No side details and nothing twice. An open question with a question mark always follows on a separate line (\n), the way the person would ask it. The solution is not revealed. "bullets" is []. Pattern: "Mara wants to sell her first bread and bakes it at 300 instead of 220 degrees. After 15 minutes the crust is black and the dough inside is still raw.\nHow can Mara bake bread that is done inside and crisp outside?"
- "discussion": "body_text" guides a discussion in small groups, "bullets" is []. Four parts separated by an empty line (\n\n): time, task with 2 questions on a separate line each (\n), collecting, presenting. For example: "Timebox: 10 minutes\n\nDiscuss in groups of 4 to 5 people:\nWhat are the advantages of frequent small releases?\nWhich risks do you expect?\n\nCollect your answers in keywords.\n\nShare your findings with the audience." The questions are open, have several defensible answers and can be argued with the material covered so far, for example trade-offs, decisions in the running case or personal experience. No knowledge questions, no yes-no questions, no answer options. At most 20 words per question. Possible answers appear only in "notes".
- "code": "body_text" contains only the source code, at most 12 lines of at most 70 characters, with line breaks (\n) and indentation, without ```. The code runs and is as short as possible. 1 to 4 "bullets" explain the decisive parts or the result.
{% endif %}

"bullets":
- 5 to 14 words, one clear statement, no bare keyword and no nested sentence.
- Parallel phrasing within a slide, no trailing punctuation, no numbers or bullet symbols.
{% if content_mode != "freetext" %}
- Sub-points are separate entries that start with "- " and have 2 to 12 words. Only a point with sub-points may be a short generic term: ["Advantages", "- Finds single values without a full scan", "- Returns sorted output", "Pays off mainly for frequent searches"]. The first entry is always a main point. Only in the layouts "bullets", "definition" and "code".
{% endif %}
- Bad, too long: "Dense traffic increases noise and emissions when road planning and public transport do not grow at the same rate"
- Bad, empty: "Effects on traffic"
- Good: "Dense traffic increases noise and emissions"

"notes" (every slide, 60 to 120 words): speaker notes the teacher can present as they are.
- Explain the why and how behind the points instead of repeating them.
- Offer an illustration, a comparison or a common misconception.
- For team discussions: 2 to 3 answers the groups might give and what the teacher pays attention to when reviewing them.
- Start by picking up the thought from "link" to connect to the previous slide.

"examples": [] for every slide without an "example" in the outline. Otherwise exactly one entry of 1 to 3 short sentences with at most 40 words that spells out the "example" of the outline.
- Clarifies exactly the difficult part and says something the points of the slide do not say. Without the person from the case study.
- Write commands and values without Markdown backticks. What happens must be technically correct.

Accuracy:
- Established facts only. No invented figures, studies, quotes or sources. Only names and simple values of the case may be made up, never measurements or comparative figures.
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
{ "position": 2, "slide_type": "content", "layout": "bullets", "title": "Slide title", "bullets": ["Main point", "- Sub-point", "- Sub-point", "Main point", "- Sub-point"], "body_text": null, "columns": [], "examples": [], "notes": "Speaker notes" }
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
- Number of "bullets"{% if content_mode != "freetext" %}, of "columns" and their "points"{% endif %} on every slide.
- No new figures, names, studies or sources.

Check and improve:
- Accuracy: correct wrong or overly general statements or phrase them more carefully. Recalculate all numbers and results, including those in "notes"; the same task has the same result everywhere. Resolve contradictions between slides.
- Clarity: make vague statements concrete, briefly explain unexplained terms in "notes", use terms consistently.
- Brevity: "bullets" have 5 to 14 words and exactly one statement. Anything beyond that moves to "notes".{% if content_mode != "freetext" %} Entries starting with "- " are sub-points (2 to 12 words) and keep the symbol and their place. A point with sub-points may be a short generic term.{% endif %}
- Language: flawless spelling and grammar, numbers as digits.
- "examples": only correct existing examples, at most 40 words. Empty ones stay empty. If an example only repeats a point of the slide, set [].
- Storyline: every slide connects to the previous one and leads to the answer to the question from the case study. The slide with the solution solves exactly this problem. If "notes" do not make the connection, add it at the beginning.
- Repetition: if a point says the same as another one, replace it with a separate aspect of the same idea.
- Titles: short topic of the slide with 1 to 6 words, not a full sentence, no trailing punctuation. The beginning "Case Study: ", "The Solution: " or "Team Discussion: " is kept.{% if content_mode != "freetext" %} Titles of chapter slides ("section") and the points of the agenda stay unchanged.{% endif %}
- "notes": 60 to 120 words, easy to present. They explain the points instead of reading them out and lead over to the next slide.
{% if content_mode == "freetext" %}
- "body_text" of content slides stays continuous text of {{ freetext_min_words }} to {{ freetext_max_words }} words and roughly the same length. "bullets" stays empty there.
{% else %}
- Case studies and definitions: replace a point that only repeats details from "body_text" with a solution step or a new statement. Empty "bullets" stay empty.
- Code: only correct errors. Line breaks and indentation are kept.
- Comparisons: the n-th point of every column covers the same criterion.
- Case studies: "body_text" has at most 50 words, never gets longer and never gives the result.
- Team discussions: the questions stay open, line breaks and empty lines in "body_text" are kept. The slide contains no hint at possible answers.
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
- "title": kurzes Thema der Folie mit 1 bis 6 Wörtern, kein ganzer Satz, ohne Satzzeichen am Ende.{% if content_mode != "freetext" %} Mit Layout "example" beginnt er mit "Fallbeispiel: ", mit Layout "discussion" mit "Teamdiskussion: ".{% endif %}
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
- "agenda": ein Eintrag in "bullets" je Kapitel, in der Reihenfolge der Gliederung und mit genau denselben Namen wie die Kapitelfolien. Ohne Unterpunkte.
- "section": "bullets" ist []. Die Folie zeigt nur den Titel, "notes" leitet mit 30 bis 60 Wörtern in das Kapitel ein.
- "bullets": 2 bis 5 Hauptpunkte in "bullets". Mindestens 2 davon haben 1 bis 3 Unterpunkte, die direkt dahinter stehen und Gründe, Eigenschaften, Folgen oder Beispiele nennen. Insgesamt 6 bis 9 Einträge.
- "definition": "body_text" mit der Definition in 1 bis 2 präzisen Sätzen (höchstens 35 Wörter), dazu 2 bis 4 "bullets" mit Merkmalen oder Abgrenzungen.
- "comparison": "columns" mit 2 oder 3 Einträgen { "heading", "points" }. Jede Spalte hat 3 bis 4 "points" mit höchstens 10 Wörtern. Der n-te Punkt jeder Spalte behandelt dasselbe Kriterium. "bullets" bleibt leer.
- "process": 3 bis 6 "bullets", ein Schritt je Eintrag in richtiger Reihenfolge, ohne Nummern.
- "example": Fallbeispiel. "body_text" erzählt in 2 bis 3 kurzen Sätzen (zusammen 25 bis 40 Wörter), was die Person vorhat, was dabei schiefgeht und welche Folge das hat. Keine Nebensächlichkeiten und nichts doppelt. Danach steht in einer eigenen Zeile (\n) immer eine offene Frage mit Fragezeichen, wie die Person sie selbst stellen würde. Die Lösung wird nicht verraten. "bullets" ist []. Muster: "Mara will ihr erstes Brot verkaufen und backt es bei 300 statt 220 Grad. Nach 15 Minuten ist die Kruste schwarz, innen ist der Teig noch roh.\nWie gelingt Mara ein Brot, das innen gar und außen knusprig ist?"
{% if layout == "question" %}
- "question": "body_text" enthält eine Frage oder Aufgabe, die Verständnis oder Anwendung verlangt (höchstens 45 Wörter). "bullets" enthält genau 4 etwa gleich lange Antwortmöglichkeiten, von denen eine richtig ist. Falsche Antworten beruhen auf typischen Denkfehlern und sind nicht auf den ersten Blick erkennbar. Die richtige Antwort steht nicht immer an derselben Stelle. Die Lösung steht nur in "notes", nie auf der Folie.
{% endif %}
- "discussion": "body_text" leitet eine Diskussion in Kleingruppen an, "bullets" ist []. Vier Teile, getrennt durch eine Leerzeile (\n\n): Zeit, Auftrag mit 2 Fragen in je einer eigenen Zeile (\n), Sammeln, Vorstellen. Zum Beispiel: "Zeit: 10 Minuten\n\nDiskutieren Sie in Gruppen zu 4 bis 5 Personen:\nWelche Vorteile haben häufige kleine Releases?\nWelche Risiken erwarten Sie dabei?\n\nSammeln Sie Ihre Antworten in Stichworten.\n\nStellen Sie Ihre Ergebnisse im Plenum vor." Die Fragen sind offen, haben mehrere vertretbare Antworten und lassen sich mit dem bisherigen Stoff begründen, zum Beispiel Abwägungen, Entscheidungen im durchgehenden Fall oder eigene Erfahrungen. Keine Wissensfragen, keine Ja-Nein-Fragen, keine Antwortmöglichkeiten. Höchstens 20 Wörter je Frage. Mögliche Antworten stehen nur in "notes".
- "code": "body_text" enthält nur den Quelltext, höchstens 12 Zeilen mit höchstens 70 Zeichen, mit Zeilenumbrüchen (\n) und Einrückungen, ohne ```. Der Code ist lauffähig und so kurz wie möglich. 1 bis 4 "bullets" erklären die entscheidenden Stellen oder das Ergebnis.
{% endif %}

"bullets":
- 5 bis 14 Wörter, eine klare Aussage, kein bloßes Schlagwort und kein Schachtelsatz.
- Innerhalb einer Folie gleich gebaut, ohne Satzzeichen am Ende, ohne Nummern oder Aufzählungszeichen.
{% if content_mode != "freetext" %}
- Unterpunkte sind eigene Einträge, die mit "- " beginnen, und haben 2 bis 12 Wörter. Nur ein Punkt mit Unterpunkten darf ein kurzer Oberbegriff sein: ["Vorteile", "- Findet einzelne Werte ohne vollständigen Durchlauf", "- Liefert sortierte Ausgaben", "Lohnt sich vor allem bei häufigen Suchen"]. Der erste Eintrag ist immer ein Hauptpunkt. Nur in den Layouts "bullets", "definition" und "code".
{% endif %}
- Schlecht, weil zu lang: "Dichter Verkehr erhöht Lärm und Emissionen, wenn Straßenplanung und öffentlicher Nahverkehr nicht im gleichen Maß mitwachsen"
- Schlecht, weil leer: "Auswirkungen auf den Verkehr"
- Gut: "Dichter Verkehr erhöht Lärm und Emissionen"

"notes" (jede Folie, 60 bis 120 Wörter): Sprechernotizen, die die Lehrperson so vortragen kann.
- Erklären das Warum und Wie hinter den Punkten, statt sie zu wiederholen.
- Bringen eine Veranschaulichung, einen Vergleich oder ein häufiges Missverständnis.
- Bei Teamdiskussionen: 2 bis 3 Antworten, die die Gruppen nennen könnten, und worauf die Lehrperson beim Besprechen achtet.
- Enden mit einer Überleitung zur nächsten Folie der Gliederung.

"examples": [], außer der Inhalt ist ohne Beispiel kaum zu verstehen oder die ANMERKUNG verlangt eines. Dann genau ein Eintrag aus 1 bis 3 kurzen Sätzen mit höchstens 40 Wörtern.
- Macht genau die schwierige Stelle verständlich und sagt etwas, das die Punkte der Folie nicht sagen. Ohne die Person aus dem Fallbeispiel.
- Befehle und Werte ohne Anführungszeichen aus Markdown schreiben. Was passiert, muss fachlich stimmen.

Richtigkeit:
- Nur gesicherte Aussagen. Keine erfundenen Zahlen, Studien, Zitate oder Quellen. Ausgedacht sein dürfen nur Namen und einfache Werte des Falls, nie Messwerte oder Vergleichszahlen.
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
{ "layout": "bullets", "title": "Folientitel", "bullets": ["Hauptpunkt", "- Unterpunkt", "- Unterpunkt", "Hauptpunkt", "- Unterpunkt"], "body_text": null, "columns": [], "examples": [], "notes": "Sprechernotizen" }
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
- "title": short topic of the slide with 1 to 6 words, not a full sentence, no trailing punctuation.{% if content_mode != "freetext" %} With the layout "example" it starts with "Case Study: ", with the layout "discussion" with "Team Discussion: ".{% endif %}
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
- "agenda": one entry in "bullets" per chapter, in the order of the outline and with exactly the same names as the chapter slides. No sub-points.
- "section": "bullets" is []. The slide only shows the title, "notes" introduces the chapter in 30 to 60 words.
- "bullets": 2 to 5 main points in "bullets". At least 2 of them have 1 to 3 sub-points that follow directly and give reasons, characteristics, consequences or examples. 6 to 9 entries in total.
- "definition": "body_text" with the definition in 1 to 2 precise sentences (at most 35 words), plus 2 to 4 "bullets" with characteristics or distinctions.
- "comparison": "columns" with 2 or 3 entries { "heading", "points" }. Each column has 3 to 4 "points" of at most 10 words. The n-th point of every column covers the same criterion. "bullets" stays empty.
- "process": 3 to 6 "bullets", one step per entry in the correct order, without numbers.
- "example": case study. "body_text" tells in 2 to 3 short sentences (25 to 40 words in total) what the person plans, what goes wrong and what the consequence is. No side details and nothing twice. An open question with a question mark always follows on a separate line (\n), the way the person would ask it. The solution is not revealed. "bullets" is []. Pattern: "Mara wants to sell her first bread and bakes it at 300 instead of 220 degrees. After 15 minutes the crust is black and the dough inside is still raw.\nHow can Mara bake bread that is done inside and crisp outside?"
{% if layout == "question" %}
- "question": "body_text" contains a question or task that requires understanding or application (at most 45 words). "bullets" contains exactly 4 answer options of similar length, one of which is correct. Wrong answers are based on typical misconceptions and are not obvious at first glance. The correct answer is not always in the same place. The solution appears only in "notes", never on the slide.
{% endif %}
- "discussion": "body_text" guides a discussion in small groups, "bullets" is []. Four parts separated by an empty line (\n\n): time, task with 2 questions on a separate line each (\n), collecting, presenting. For example: "Timebox: 10 minutes\n\nDiscuss in groups of 4 to 5 people:\nWhat are the advantages of frequent small releases?\nWhich risks do you expect?\n\nCollect your answers in keywords.\n\nShare your findings with the audience." The questions are open, have several defensible answers and can be argued with the material covered so far, for example trade-offs, decisions in the running case or personal experience. No knowledge questions, no yes-no questions, no answer options. At most 20 words per question. Possible answers appear only in "notes".
- "code": "body_text" contains only the source code, at most 12 lines of at most 70 characters, with line breaks (\n) and indentation, without ```. The code runs and is as short as possible. 1 to 4 "bullets" explain the decisive parts or the result.
{% endif %}

"bullets":
- 5 to 14 words, one clear statement, no bare keyword and no nested sentence.
- Parallel phrasing within a slide, no trailing punctuation, no numbers or bullet symbols.
{% if content_mode != "freetext" %}
- Sub-points are separate entries that start with "- " and have 2 to 12 words. Only a point with sub-points may be a short generic term: ["Advantages", "- Finds single values without a full scan", "- Returns sorted output", "Pays off mainly for frequent searches"]. The first entry is always a main point. Only in the layouts "bullets", "definition" and "code".
{% endif %}
- Bad, too long: "Dense traffic increases noise and emissions when road planning and public transport do not grow at the same rate"
- Bad, empty: "Effects on traffic"
- Good: "Dense traffic increases noise and emissions"

"notes" (every slide, 60 to 120 words): speaker notes the teacher can present as they are.
- Explain the why and how behind the points instead of repeating them.
- Offer an illustration, a comparison or a common misconception.
- For team discussions: 2 to 3 answers the groups might give and what the teacher pays attention to when reviewing them.
- End with a transition to the next slide of the outline.

"examples": [], unless the content is hard to understand without an example or the COMMENT asks for one. Then exactly one entry of 1 to 3 short sentences with at most 40 words.
- Clarifies exactly the difficult part and says something the points of the slide do not say. Without the person from the case study.
- Write commands and values without Markdown backticks. What happens must be technically correct.

Accuracy:
- Established facts only. No invented figures, studies, quotes or sources. Only names and simple values of the case may be made up, never measurements or comparative figures.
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
{ "layout": "bullets", "title": "Slide title", "bullets": ["Main point", "- Sub-point", "- Sub-point", "Main point", "- Sub-point"], "body_text": null, "columns": [], "examples": [], "notes": "Speaker notes" }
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
