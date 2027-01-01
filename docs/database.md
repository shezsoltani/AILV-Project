# Datenbank

PostgreSQL 15. Die Tabellen stehen in `db-init/01_tables.sql` und als SQLAlchemy-Modelle in `backend/app/models/sql_models.py`. Alle Spalten mit Typen und Regeln finden sich dort, hier geht es um Zusammenhänge.

## Schema

```mermaid
erDiagram
    users ||--o{ generation_requests : startet
    users ||--o{ uploaded_documents : "lädt hoch"
    users ||--o{ jobs : startet
    users ||--o{ courses : besitzt
    users ||--o{ slide_decks : besitzt
    users ||--o{ password_reset_tokens : fordert
    users ||--o{ evaluation_test_sets : besitzt

    uploaded_documents |o--o{ generation_requests : "ist Grundlage"
    generation_requests ||--o{ prompts : protokolliert
    generation_requests ||--o{ generated_questions : "Entwürfe"
    generation_requests ||--o{ questions : "gespeichert"
    generation_requests ||--o{ generated_slides : "Entwürfe"
    generation_requests |o--o| slide_decks : "gespeichert"
    slide_decks ||--o{ slides : "enthält"

    questions ||--o{ question_courses : ""
    courses ||--o{ question_courses : ""
    slide_decks ||--o{ slide_deck_courses : ""
    courses ||--o{ slide_deck_courses : ""

    evaluation_test_sets ||--o{ evaluation_items : "enthält"
    evaluation_test_sets ||--o{ evaluation_runs : "geprüft in"
    evaluation_runs ||--o{ evaluation_results : liefert
    evaluation_items ||--o{ evaluation_results : "bewertet in"
    jobs |o--o{ evaluation_runs : "führt aus"
```

Zwei Tabellen stehen für sich: `prompt_templates` und `rate_limit_attempts`.

## Tabellen

### Konten

| Tabelle | Inhalt |
|---|---|
| `users` | Konten. `email_verified_at` ist leer, solange die Adresse nicht bestätigt ist. Benutzernamen sind ohne Rücksicht auf Groß- und Kleinschreibung eindeutig. |
| `password_reset_tokens` | Hash des Links zum Zurücksetzen, Ablaufzeit und ob er benutzt wurde |
| `rate_limit_attempts` | Versuche bei Anmeldung, Registrierung und E-Mails. `key` ist ein Hash und enthält keine IP- oder E-Mail-Adresse. |

### Generierung

| Tabelle | Inhalt |
|---|---|
| `generation_requests` | Ein Auftrag mit Thema, Sprache, Umfang und Unterlagen. `request_type` ist `questions` oder `slides`. `title` ist der eigene Titel im Archiv; ist er leer, gilt `topic`. |
| `jobs` | Fortschritt, Ergebnis und Fehlermeldung eines Hintergrundauftrags |
| `prompts` | Jeder Prompt mit der rohen KI-Antwort. Wiederholungen ergeben eigene Zeilen. |
| `generated_questions`, `generated_slides` | Entwürfe, bis sie gespeichert oder verworfen werden |
| `uploaded_documents` | Hochgeladene PDFs. Führt eines nach 7 Tagen zu keinem gespeicherten Inhalt, löscht es der nächste Upload. |
| `prompt_templates` | Prompt-Vorlagen je `stage` und `language` |

### Archiv

| Tabelle | Inhalt |
|---|---|
| `questions` | Gespeicherte Fragen. Der Besitzer ergibt sich über `request_id`. Sortiert wird nach `sequence_number`, weil gemeinsam gespeicherte Fragen dasselbe `created_at` haben. |
| `slide_decks`, `slides` | Gespeicherte Decks und ihre Folien, sortiert nach `position` |
| `courses` | Lehrveranstaltungen eines Nutzers |
| `question_courses`, `slide_deck_courses` | Zuordnung zu Lehrveranstaltungen: keine, eine oder mehrere |

### Evaluierung

| Tabelle | Inhalt |
|---|---|
| `evaluation_test_sets`, `evaluation_items` | Test-Sets mit Fragen und erwarteten Antworten |
| `evaluation_runs`, `evaluation_results` | Testläufe und das Ergebnis je Frage. `score` ist leer, wenn nicht bewertet werden konnte. |

### JSON-Spalten

| Spalte | Aufbau |
|---|---|
| `choices` | `["Antwort A", "Antwort B"]` |
| `correct_index`, `correct_indices` | Zahl (SCQ, TRUE_FALSE) oder Liste (MCQ), beginnend bei 0 |
| `fact_check` | `{"status": "…", "evidence": ["…"], "note": "…"}`, siehe [Fact-Checking](features/fact-checking.md) |
| `bullets`, `examples` | `["Punkt 1", "Punkt 2"]`; auf Folien beginnen Unterpunkte mit `"- "` |
| `columns` | `[{"heading": "…", "points": ["…"]}]`, nur beim Layout `comparison` |

## Löschverhalten

| Gelöscht wird | Folge |
|---|---|
| Nutzer | Alle Inhalte werden mitgelöscht. Jobs bleiben ohne Nutzer erhalten. |
| Auftrag oder Fragensammlung | Prompts, Entwürfe und Fragen werden mitgelöscht. Ein Foliendeck bleibt. |
| Lehrveranstaltung | Nur die Zuordnungen verschwinden, Fragen und Decks bleiben. |
| Hochgeladenes PDF | Der Auftrag bleibt, der Verweis wird leer. |
| Test-Set | Fragen, Läufe und Ergebnisse werden mitgelöscht. |

## Migrationen

`db-init/` läuft nur bei einer leeren Datenbank. Bestehende Datenbanken bekommen Änderungen über die Dateien in `db-migrations/`. Jede läuft in einer Transaktion: Bei einem Fehler wird nichts übernommen.

### Einspielen

Die App merkt sich nicht, welche Migrationen schon eingespielt sind. Nach einem `git pull` zeigt Git, welche dazugekommen sind:

```bash
git diff --name-only --diff-filter=A ORIG_HEAD HEAD -- db-migrations/
```

Vorher [sichern](#sichern-und-wiederherstellen), dann jede neue `.up.sql` der Reihe nach einspielen:

```bash
# Bash, Git Bash
docker compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 < db-migrations/NNN_name.up.sql
```

```powershell
# PowerShell
docker compose cp db-migrations/NNN_name.up.sql db:/tmp/migration.sql
docker compose exec db psql -U postgres -d aildb -v ON_ERROR_STOP=1 -f /tmp/migration.sql
```

Danach das Backend neu bauen: `docker compose up -d --build backend`

Eine ältere Migration nicht einzeln wiederholen. Einige ersetzen Prompt-Vorlagen und würden damit neuere Fassungen überschreiben.

`.down.sql` nimmt eine Migration zurück. Dabei gehen die Daten der entfernten Tabellen und Spalten verloren.

Den Befehl für den Server zeigt [Deployment](deployment.md#aktualisieren).

### Übersicht

| Nr. | Inhalt |
|---|---|
| 001 | Lehrveranstaltungen: `courses`, `question_courses` |
| 002 | `002_add_fact_check`: Spalte `fact_check` |
| 002 | `002_slides_body_text`: Spalte `body_text` für Folien im Fließtext |
| 003 | Vorlage `FACT_CHECK` |
| 004 | Tabellen der Evaluierung |
| 005 | Vorlage `EVAL_ANSWER` |
| 006 | `slide_deck_courses`, setzt 001 voraus |
| 007 | E-Mail-Adressen in Kleinbuchstaben; bricht bei doppelten Adressen ab |
| 008 | Vorlage `CONTENT`: Antworten nicht über ihre Position nennen |
| 009 | Vorlage `DEDUPLICATE` |
| 010 | Vorlagen für große Aufträge, neu `REPLACE_DUPLICATES`; setzt 009 voraus |
| 011 | Vorlage `REVISE` |
| 012 | Spalte `title` für Fragensammlungen |
| 013 | Spalte `sequence_number` für die Reihenfolge der Fragen |
| 014 | Benutzernamen ohne Rücksicht auf Groß- und Kleinschreibung eindeutig |
| 015 | Bestätigung der E-Mail-Adresse, `rate_limit_attempts` |
| 016 | Folienlayouts, Spalten und Sprechernotizen |
| 017 | Vorlage `SLIDES_REVISE` |
| 018 | Folienvorlagen für Code und Formeln |
| 019 | `uploaded_documents` |
| 020 | Fragenvorlagen für Formeln |
| 021 | Folienvorlagen nach dem Muster der FH-Folien |

### Neue Migration anlegen

1. `db-migrations/NNN_name.up.sql` und `NNN_name.down.sql` mit der nächsten freien Nummer anlegen.
2. Dieselbe Änderung in `db-init/` und bei Tabellen in `sql_models.py` eintragen.
3. Prüfen, dass Migration und Neuinstallation dasselbe Ergebnis liefern und die Rücknahme funktioniert. `db-migrations/test_001_courses.sh` zeigt, wie das mit einer Wegwerf-Datenbank geht.
4. Zeile in der Übersicht ergänzen.

## Arbeiten mit der Datenbank

```bash
docker compose exec db psql -U postgres -d aildb
```

`\dt` listet die Tabellen, `\d questions` zeigt den Aufbau einer Tabelle, `\q` beendet.

```sql
-- Letzte Aufträge
SELECT id, request_type, topic, created_at
FROM generation_requests ORDER BY created_at DESC LIMIT 10;

-- Fehlgeschlagene Jobs
SELECT id, job_type, stage_label, error_message
FROM jobs WHERE status = 'failed' ORDER BY created_at DESC LIMIT 10;

-- Wie viele Versuche brauchte jede Stufe eines Auftrags?
SELECT stage, count(*) FROM prompts
WHERE request_id = '<request_id>' GROUP BY stage;

-- Prompts und KI-Antworten eines Auftrags
SELECT stage, prompt_text, response_text FROM prompts
WHERE request_id = '<request_id>' ORDER BY created_at;
```

### Sichern und wiederherstellen

```bash
docker compose exec -T db pg_dump -U postgres -d aildb --clean --if-exists > backup.sql

# ersetzt den aktuellen Stand
docker compose exec -T db psql -U postgres -d aildb -v ON_ERROR_STOP=1 < backup.sql
```

Unter Windows in Git Bash ausführen, weil PowerShell `<` nicht kennt und beim Umleiten die Kodierung ändert. Die Sicherung enthält Kontodaten und gehört nicht ins Repository.

### Zurücksetzen

Löscht alle Daten und legt die Datenbank neu an:

```bash
docker compose down -v
docker compose up --build
```
