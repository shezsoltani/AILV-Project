# API

Felder, Typen und Antworten aller Endpunkte zeigt die Swagger UI unter http://localhost:8000/docs. Sie entsteht aus dem Code und ist deshalb immer aktuell. Hier steht, was sich daraus nicht ablesen lässt: Abläufe, Regeln und Fehler.

In Produktion ist die Swagger UI ausgeschaltet.

## Anmeldung

Ohne Anmeldung erreichbar sind nur `/health` und unter `/api/auth/` die Endpunkte `register`, `login`, `forgot-password`, `reset-password` und `verify-email`. Alle anderen erwarten das Token aus `POST /api/auth/login`:

```http
Authorization: Bearer <access_token>
```

- Das Token gilt 8 Stunden. `POST /api/auth/refresh` verlängert es, höchstens bis 7 Tage nach der Anmeldung.
- Nach einem Passwortwechsel sind alle bisherigen Token ungültig.
- Passwörter haben mindestens 8 Zeichen und höchstens 72 Bytes. Leicht zu erratende werden abgelehnt.
- `forgot-password` antwortet immer mit `200`, damit niemand herausfindet, ob eine Adresse registriert ist. Der Link gilt 15 Minuten, der zum Bestätigen der E-Mail-Adresse 24 Stunden.
- `PUT /api/auth/email` ändert nur eine noch nicht bestätigte Adresse.

## Fehler

| Status | Bedeutung |
|---|---|
| `400` | Anfrage passt nicht zum Zustand, zum Beispiel ein abgelaufener Link |
| `401` | Token abgelaufen oder ungültig, falsche Anmeldedaten |
| `403` | Token fehlt, oder der Eintrag gehört einem anderen Nutzer |
| `404` | Eintrag nicht gefunden |
| `409` | Konflikt, zum Beispiel ein vergebener Name oder ein laufender Auftrag |
| `422` | Eingabe ungültig oder KI-Antwort unbrauchbar |
| `429` | Zu viele Versuche |
| `502` | KI-Anbieter oder Mailserver nicht erreichbar |

Lehrveranstaltungen, Foliendecks, hochgeladene PDFs und die Evaluierung antworten auch bei fremden Einträgen mit `404`, damit sich fremde IDs nicht erraten lassen.

Der Rumpf einer Fehlerantwort hat eine von vier Formen:

```json
{ "detail": "Course not found" }
{ "detail": { "code": "auth_rate_limited", "message": "…" } }
{ "error": "upload_text_too_long", "detail": "…" }
{ "detail": [ { "type": "…", "loc": ["body", "name"], "msg": "…" } ] }
```

Die letzte kommt aus der Feldprüfung von FastAPI. Welche Codes das Frontend übersetzt, steht in `frontend/src/error-handling/errorCodes.ts`.

## Generieren und speichern

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    opt mit Unterlage
        C->>A: POST /api/upload/pdf
        A-->>C: extracted_text, document_id
    end
    C->>A: POST /api/generate
    A-->>C: job_id
    loop bis completed oder failed
        C->>A: GET /api/jobs/{job_id}
        A-->>C: status, progress, stage_label
    end
    Note over C: result_data mit request_id und Fragen
    C->>A: POST /api/finalize
```

Folien laufen genauso über `POST /api/slides/generate` und `POST /api/slides/finalize`.

### Job

| Feld | Bedeutung |
|---|---|
| `job_type` | `questions`, `slides`, `extend_questions` oder `evaluation` |
| `status` | `pending`, `running`, `completed` oder `failed` |
| `progress` | Fortschritt des aktuellen Batches in Prozent. Bei gleichzeitigen Batches wird der Fortschritt aller zusammengezählt: 150 % ergeben Batch 2 mit 50. |
| `batch_current`, `batch_total` | Aktueller Batch und Anzahl, bei der Evaluierung die Frage |
| `stage_label` | Aktueller Schritt als Text für die Oberfläche |
| `result_data` | Ergebnis. Ist erst bei `completed` vollständig. |
| `error_message` | Deutsche Meldung bei `failed` |

`DELETE /api/jobs/{job_id}` bricht einen laufenden Job ab. Bei einem beendeten Job liefert der Aufruf den vorhandenen Stand.

### Grenzen

| Eingabe | Grenze |
|---|---|
| Fragen pro Auftrag | 1 bis 300 |
| Folien pro Auftrag | 5 bis 50 |
| Thema | mindestens 3 Zeichen, bei Folien höchstens 200 |
| `context_text` und Text eines PDFs | je 50.000 Zeichen |
| PDF-Datei | 20 MB, nicht verschlüsselt |
| Anmerkung beim Neugenerieren | 2.000 Zeichen |

### Regeln

- **Schwierigkeit:** Die Anteile in `difficulty_distribution` ergeben zusammen 100.
- **KI-Auswahl:** `GET /api/generation/models` nennt die freigegebenen Modelle und ob sie verfügbar sind. Ohne `provider` und `model` gilt OpenAI mit dem Modell des Servers. Eine nicht freigegebene Auswahl ergibt `422`, und es startet kein Job.
- **Eigene Prompts:** `POST /api/prompts/preview` liefert die Prompts der drei Stufen. Geänderte Fassungen gehen als `custom_prompts` in den Auftrag.
- **PDF:** `document_id` aus dem Upload kommt als `upload_document_id` in den Auftrag. Nur so lässt sich die Datei später über `GET /api/archive/{request_id}/document` herunterladen. Ohne lesbaren Text ist `document_id` leer.
- **Speichern:** `POST /api/finalize` übernimmt nur die aufgeführten Fragen. Die `id` aus `result_data` heißt dort `generated_question_id`, der Fragetext `stem` statt `question`. Felder, die fehlen, behalten den generierten Wert. `POST /api/slides/finalize` verlangt einen `name` und speichert die mitgeschickten Folien oder ohne `slides` die Entwürfe.
- **Lehrveranstaltungen:** `course_ids` beim Generieren prüft das Backend schon vor dem Start. Zugeordnet wird erst, was beim Speichern in `course_ids` steht. Ist eine LV unbekannt oder fremd, wird nichts gespeichert, und die Entwürfe bleiben erhalten.

### Fragen

| `type` | Felder für die Lösung |
|---|---|
| `SCQ`, `TRUE_FALSE` | `choices`, `correct_index` |
| `MCQ` | `choices`, `correct_indices` |
| `SHORT_ANSWER` | `answer` |

Indizes beginnen bei 0. `fact_check` enthält die [Belege aus der Unterlage](features/fact-checking.md) oder `null`. Formeln stehen in LaTeX zwischen Dollarzeichen.

### Folien

`slide_type` ist `title`, `content` oder `closing`. Inhaltsfolien haben im Stichpunkt-Modus ein `layout`:

| `layout` | Besonderheit |
|---|---|
| `objectives`, `agenda`, `bullets`, `process` | Punkte, Kapitel oder Schritte in `bullets` |
| `section` | Kapitelfolie, nur Titel |
| `definition`, `example` | zusätzlich Text in `body_text` |
| `discussion` | Teamdiskussion, Ablauf und Fragen zeilenweise in `body_text` |
| `question` | Auswahlfrage in `body_text`, Antworten in `bullets`. Nur noch in älteren Decks. |
| `code` | Quelltext in `body_text`, Erklärung in `bullets` |
| `comparison` | Spalten in `columns` mit `heading` und `points` |
| `null` | Titel, Abschluss, Fließtext und ältere Decks |

Ein Eintrag in `bullets`, der mit `"- "` beginnt, ist ein Unterpunkt des vorherigen. `notes` enthält die Sprechernotizen.

## Fragenarchiv

Eine Sammlung wird über die `request_id` ihres Auftrags angesprochen.

- `GET /api/archive/topics` kennt die Filter `q` (Suchbegriff), `course_id` (mehrfach, eine davon genügt) und `unassigned=true` (nur ohne LV). `question_count` zählt dann nur passende Fragen. `course_id` zusammen mit `unassigned` ergibt `422`.
- `PUT …/title` ändert nur den angezeigten Titel. Die KI bekommt weiterhin das ursprüngliche Thema.
- `PUT …/questions` setzt bei inhaltlichen Änderungen `fact_check` auf `not_checked`.
- `POST …/questions/delete` löscht mit der letzten Frage auch die Sammlung und meldet das in `collection_deleted`.

### Erweitern und neu generieren

| Aufruf unter `/api/archive/{request_id}` | Wirkung |
|---|---|
| `GET /generate-more/parameters` | Vorschlag für Anzahl, Typen, Schwierigkeit und LVs |
| `POST /generate-more` | Weitere Fragen im Stil der Sammlung generieren |
| `POST /questions/regenerate` | Neue Fassungen ausgewählter Fragen, auf Wunsch mit `instruction` |
| `GET /drafts` | Offene Entwürfe |
| `POST /drafts/accept` | Entwürfe als zusätzliche Fragen übernehmen |
| `POST /drafts/replace` | Bisherige Fragen durch ihre neuen Fassungen ersetzen; ID und LVs bleiben |
| `POST /drafts/discard` | Entwürfe verwerfen |

- Beide Starts antworten mit `202` und einer `job_id`. Offene Entwürfe der Sammlung werden dabei verworfen.
- Pro Sammlung läuft höchstens ein Job. Ein weiterer Start ergibt `409` mit dem Code `job_active` und der `job_id` des laufenden.
- In `/drafts` nennt `target_question` die bisherige Frage und `unrevised_count` die Anzahl der Fragen ohne brauchbare neue Fassung. `duplicate_of` weist auf einen gleichen Fragetext hin, verhindert die Übernahme aber nicht.
- Eine Auswahl gilt ganz oder gar nicht. Ist ein Entwurf nicht mehr vorhanden, kommt `409`, und nichts ändert sich.

## Folienarchiv

- `GET /api/slides/archive` kennt die Filter `course_id` und `unassigned` wie das Fragenarchiv.
- `POST /api/slides/archive/{deck_id}/slides/regenerate` wartet auf die KI und liefert die neue Fassung direkt, ohne sie zu speichern. `slide` ist der aktuelle Stand im Browser. Nur mit `instruction` darf sich das Layout ändern.
- Gespeichert wird mit `PUT /api/slides/archive/{deck_id}`. Die LV-Zuordnung bleibt dabei erhalten.

## Lehrveranstaltungen

- Namen sind pro Nutzer eindeutig, Groß- und Kleinschreibung spielt keine Rolle.
- `DELETE /api/courses/{course_id}` entfernt nur die Zuordnungen. Fragen und Decks bleiben.
- `PUT /api/archive/questions/{question_id}/courses` und `PUT /api/slides/archive/{deck_id}/courses` ersetzen alle Zuordnungen. Eine leere Liste entfernt sie.
- `PUT /api/archive/{request_id}/courses` ergänzt oder entfernt LVs bei allen Fragen einer Sammlung (`add_course_ids`, `remove_course_ids`). Andere Zuordnungen bleiben.

## Export

| Format | Fragen im Archiv | Folien im Archiv |
|---|---|---|
| PDF mit Lösungen | `GET /api/archive/{request_id}/export/pdf` | – |
| PDF ohne Lösungen | `GET /api/archive/{request_id}/export/pdf/exam` | – |
| Moodle-XML | `GET /api/archive/{request_id}/export/moodle` | – |
| PowerPoint | – | `GET /api/archive/{request_id}/export/pptx` |

Dieselben Formate gibt es vor dem Speichern unter `/api/jobs/{job_id}/export/…`. `POST /api/jobs/{job_id}/export` exportiert Fragen mit noch nicht gespeicherten Änderungen.

## Evaluierung

Regeln, Bewertung und Importformat stehen unter [Evaluierung](features/evaluation.md).
