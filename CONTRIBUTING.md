# Mitarbeiten

Tickets, Commits, Kommentare und Doku sind auf Deutsch, Bezeichner im Code auf Englisch.

## Ablauf

1. [Issue](https://github.com/shezsoltani/AILV-Project/issues) wählen oder anlegen und sich selbst zuweisen. Das Team plant zusätzlich im [Kanban-Board](https://github.com/users/shezsoltani/projects/17), es ist nur für Mitglieder sichtbar.
2. Von `main` einen Branch anlegen. Nie direkt auf `main` arbeiten.
3. Änderung mit Tests umsetzen. Bei einem Fehler zuerst einen Test schreiben, der ihn zeigt.
4. Prüfungen ausführen (siehe unten).
5. Pull Request öffnen und das Ticket verlinken. Vor dem Merge den aktuellen Stand von `main` in den Branch holen, weil die CI nur den Branch testet.

Den lokalen Start beschreibt die [README](README.md#schnellstart), den Aufbau die [Architektur](docs/architecture.md).

## Code

- Nur bauen, was das Ticket verlangt. Neue Abhängigkeiten vorher absprechen.
- Schichten einhalten, siehe [Backend](docs/architecture.md#backend) und [Frontend](docs/architecture.md#frontend).
- Python mit Typangaben, TypeScript im `strict`-Modus ohne `any`.
- Kommentare erklären das Warum, nicht den Code.
- Jeder Zugriff auf Nutzerdaten prüft das Eigentum. Fehler erreichen Nutzer als verständliche deutsche Meldung.

Manche Änderungen betreffen mehrere Stellen:

| Änderung | Stellen |
|---|---|
| Tabelle oder Spalte | `sql_models.py`, `db-init/01_tables.sql`, neue Migration, [Datenbank-Doku](docs/database.md) |
| Prompt-Vorlage | `db-init/02_questions_templates.sql` oder `03_slides_templates.sql`, neue Migration |
| Umgebungsvariable | `config.py`, `.env.example`, `docker-compose.yml`, bei Bedarf `docker-compose.prod.yml`, [Konfiguration](docs/configuration.md) |
| Fehlercode | Backend und `frontend/src/error-handling/errorCodes.ts` |

## Prüfungen

```bash
# in backend/, Docker muss laufen
pip install "$(grep '^ruff==' requirements-dev.txt)"   # einmalig
ruff check .
docker compose -f compose.test.yml run --build --rm tests

# in frontend/ (Windows: Git Bash)
npm ci
npm run lint
npm run typecheck
VITE_API_BASE=http://ailv-test.invalid npm test -- --run
VITE_API_BASE=http://ailv-test.invalid npm run build
```

Einzelne Tests und Regeln für neue Tests stehen unter [Tests](docs/testing.md).

## Commits

Ein Thema pro Commit, zusammen mit den Tests. Der Titel nennt Bereich, Änderung und Ticket:

```text
Backend | PDF-Export mit Unicode-Schrift #409
```

Bereiche sind `Backend`, `Frontend`, `Tests`, `Infrastructure` und `Doku`. Darunter bei Bedarf ein bis drei Sätze zum Warum.

## Vertrauliches

Das Repository ist öffentlich. Schlüssel, Inhalte der `.env` und echte Nutzerdaten gehören nicht in Code, Commits, Tickets oder Screenshots.

Sicherheitslücken nicht als Issue melden, sondern wie in [SECURITY.md](SECURITY.md) beschrieben.
