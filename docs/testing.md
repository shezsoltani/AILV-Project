# Tests

## Alle Prüfungen

```bash
# in backend/, Docker muss laufen
pip install "$(grep '^ruff==' requirements-dev.txt)"   # einmalig
ruff check .
docker compose -f compose.test.yml run --build --rm tests

# in frontend/
npm ci
npm run lint
npm run typecheck
VITE_API_BASE=http://ailv-test.invalid npm test -- --run
VITE_API_BASE=http://ailv-test.invalid npm run build
```

In PowerShell die Variable vorher setzen: `$env:VITE_API_BASE = "http://ailv-test.invalid"`

Die Tests brauchen keine `.env`, keinen API-Key und kein laufendes Backend.

## Backend

| Ordner | Inhalt |
|---|---|
| `tests/unit/` | Regeln und Abläufe ohne Datenbank |
| `tests/integration/` | Endpunkte und Abläufe mit PostgreSQL |
| `tests/fixtures/` | Gemeinsame Testdaten |
| `tests/fakes/` | Ersatz für KI, E-Mail und Fortschritt |

`--build` ist nur beim ersten Mal und nach Änderungen an Abhängigkeiten nötig. Nur ein Teil der Tests:

```bash
docker compose -f compose.test.yml run --rm tests tests/unit -q
docker compose -f compose.test.yml run --rm tests tests/integration/test_courses_api.py -v
docker compose -f compose.test.yml run --rm tests -k "duplicate" -v
```

Mit Testabdeckung, der Bericht liegt danach in `backend/reports/htmlcov/`:

```bash
docker compose -f compose.test.yml run --rm tests --cov=app --cov-report=term --cov-report=html:reports/htmlcov
```

### Testdatenbank

`compose.test.yml` startet eine eigene PostgreSQL-Datenbank, die Entwicklungsdatenbank bleibt unberührt. Jeder Test läuft in einer Transaktion, die am Ende zurückgerollt wird, auch nach `commit()`. Das Netzwerk der Container ist abgeschottet, echte KI- oder Mailaufrufe sind also nicht möglich.

Die Tabellen entstehen aus den SQLAlchemy-Modellen. Regeln und Vorlagen, die nur in `db-init/` stehen, gibt es in den Tests nicht.

Tests lassen sich auch ohne Docker ausführen, die Einstellungen dafür beschreibt `backend/.env.test.example`.

## Frontend

Die Tests liegen in `frontend/src/test/`, geordnet wie der Code. Sie laufen mit Vitest und Testing Library in `jsdom`, API-Aufrufe sind ersetzt.

```bash
VITE_API_BASE=http://ailv-test.invalid npx vitest run src/test/pages/ArchivePage.test.tsx
VITE_API_BASE=http://ailv-test.invalid npm test -- --run --coverage
```

`jsdom` berechnet kein Layout. Änderungen an der Darstellung deshalb zusätzlich im Browser ansehen, auch schmal und im dunklen Design.

## E2E

Die Tests in `e2e/tests/` bedienen die Anwendung mit Playwright im Browser. Sie laufen gegen den Stack aus `docker-compose.prod.yml`. `docker-compose.e2e.yml` ergänzt dafür `e2e/fake_ollama.py`, das statt eines Modells feste Antworten liefert.

```bash
# im Hauptordner (Windows: Git Bash), Docker muss laufen
STACK="docker compose --env-file e2e/test.env -f docker-compose.prod.yml -f docker-compose.e2e.yml"
$STACK up -d --build --wait

cd e2e
npm ci
npx playwright install --only-shell chromium   # einmalig
npm test
npx playwright show-report

# danach wieder im Hauptordner: Stack samt Testdaten entfernen
$STACK down -v
```

- Die Anwendung läuft dabei unter `http://localhost:8090`, getrennt von der Entwicklungsumgebung und ohne die eigene `.env`.
- Der Ersatz erkennt die Stufe am Text der Prompt-Vorlage. Eine geänderte Vorlage oder neue Stufe braucht deshalb auch dort eine Antwort.
- Nicht abgedeckt sind das Ersetzen von Duplikaten und das Überarbeiten einzelner Fragen und Folien.

## Neue Tests

- Jede Verhaltensänderung bekommt einen Test für Normalfall, Fehlerfall und den Grenzfall aus dem Ticket.
- Bei einem Fehler zuerst den Test schreiben, der ihn zeigt.
- Tests prüfen Verhalten, nicht interne Aufrufe. Ersetzt wird nur, was außerhalb liegt: KI, E-Mail, HTTP.
- Der Name beschreibt das erwartete Verhalten.
- Neue Endpunkte bekommen einen Test, dass fremde Nutzer nicht zugreifen können.
- `monkeypatch.setattr` ersetzt die Funktion dort, wo sie verwendet wird, zum Beispiel `app.services.auth.auth_service.send_reset_email`.
- Dateien nur unter `tmp_path` anlegen.

Fixtures und Fakes beschreibt [`backend/tests/README.md`](../backend/tests/README.md).

## CI

Die Jobs auf GitHub Actions, siehe [`ci.yml`](../.github/workflows/ci.yml):

| Check | Wann | Inhalt |
|---|---|---|
| `Lint & Typecheck` | jeder Push | Ruff, ESLint und `tsc` |
| `Backend Tests` | nach `Lint & Typecheck` | alle Backend-Tests mit PostgreSQL |
| `Frontend Tests & Build` | nach `Lint & Typecheck` | Vitest und Produktions-Build |
| `E2E Tests` | nach beiden Test-Jobs | Playwright gegen den Produktions-Stack |
| `Security Scan` | Push auf `main` und jeden Montag | Snyk für Abhängigkeiten, Code und Images |

- `Security Scan` braucht das Repository-Secret `SNYK_TOKEN` und wird ab Schweregrad `high` rot. Befunde im eigenen Code erscheinen nur als Anzahl, weil das Log öffentlich ist. Die Details zeigt `snyk code test` lokal.
- Schlägt ein E2E-Test fehl, liegen Bericht, Screenshots und Trace unter „Artifacts“. Den Trace öffnet `npx playwright show-trace <Datei>`.
- Geprüft wird der Branch, nicht das Ergebnis des Merges. Vor dem Merge deshalb `main` in den Branch holen.
- Anzahl, Fehler und Testabdeckung stehen im Lauf unter „Summary“, die Berichte unter „Artifacts“.
