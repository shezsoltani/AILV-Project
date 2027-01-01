# AILV-Project

[![CI](https://github.com/shezsoltani/AILV-Project/actions/workflows/ci.yml/badge.svg)](https://github.com/shezsoltani/AILV-Project/actions/workflows/ci.yml)

Web-App, mit der Lehrende Prüfungsfragen und Vorlesungsfolien per KI erstellen. Die KI liefert einen Entwurf, die Lehrenden prüfen, bearbeiten und exportieren ihn.

Statt einer einzigen großen Anfrage durchläuft jeder Auftrag mehrere Stufen. Nach jeder Stufe prüft das Backend das Ergebnis und lässt Fehler von der KI korrigieren.

![Foliensatz im FH-Design mit Übersicht, Vergleichstabelle und Sprechernotizen](docs/images/slides.png)

| Thema und Unterlage angeben | Fragen mit Lösung und Beleg erhalten |
|---|---|
| ![Formular mit Thema, Lehrveranstaltung und hochgeladenem PDF](docs/images/form.png) | ![Frage mit richtiger Antwort, Begründung und Zitat aus der Unterlage](docs/images/question.png) |

## Funktionen

- **Prüfungsfragen:** Single Choice, Multiple Response, Kurzantwort und Wahr/Falsch, bis zu 300 pro Auftrag, mit wählbarer Schwierigkeitsverteilung
- **Foliensätze:** 5 bis 50 Folien im Design der FH Technikum Wien. Ein Fallbeispiel führt ins Thema, dazu kommen Lernziele, Agenda, Kapitel, Definitionen, Vergleiche, Abläufe, Code, Formeln, eine Teamdiskussion und Sprechernotizen.
- **Präsentieren:** Folien direkt im Browser im Vollbild zeigen, mit Pfeiltasten oder Presenter
- **Eigene Unterlagen:** Grundlage kann ein PDF oder eingefügter Text sein. Fragen bekommen dann wörtliche [Belege aus der Unterlage](docs/features/fact-checking.md).
- **Überarbeiten:** Inhalte selbst bearbeiten oder einzelne Fragen und Folien mit einer Anmerkung neu generieren lassen
- **Archiv:** Sammlungen durchsuchen, erweitern und Lehrveranstaltungen zuordnen
- **Export:** PDF mit und ohne Lösungen, Moodle-XML und PowerPoint
- **Prompt-Editor:** Prompts vor der Generierung ansehen und anpassen
- **KI-Anbieter:** OpenAI, OpenAI-kompatible Dienste oder lokale Modelle über [Ollama](docs/features/ollama.md)
- **Evaluierung:** Modelle mit eigenen [Test-Sets](docs/features/evaluation.md) vergleichen

Generiert wird auf Deutsch oder Englisch, die Oberfläche ist deutsch.

## Schnellstart

Voraussetzungen sind [Docker](https://docs.docker.com/get-docker/) mit Compose v2 und ein API-Key von [OpenAI](https://platform.openai.com/api-keys) oder einem kompatiblen Anbieter. Ohne Key geht es mit einem lokalen Modell über [Ollama](docs/features/ollama.md).

1. Repository klonen und Konfiguration anlegen:

   ```bash
   git clone https://github.com/shezsoltani/AILV-Project.git
   cd AILV-Project
   cp .env.example .env
   ```

2. In der `.env` diese Werte eintragen:

   | Variable | Wert |
   |---|---|
   | `OPENAI_API_KEY` | API-Key des Anbieters |
   | `JWT_SECRET_KEY` | langer Zufallswert, zum Beispiel aus `openssl rand -hex 32` |
   | `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` | Zugang zum Mailserver |

   Ohne die SMTP-Werte startet das Backend nicht. Zum Ausprobieren reichen Platzhalter wie `localhost`, `test`, `test` und `test@example.com`, dann kommen nur keine E-Mails an. Alle Variablen stehen in der [Konfiguration](docs/configuration.md).

3. Starten:

   ```bash
   docker compose up --build
   ```

   Der erste Start dauert einige Minuten.

4. http://localhost:3000 öffnen und ein Konto registrieren. Die API-Dokumentation liegt unter http://localhost:8000/docs.

Wer schon eine Datenbank hat, spielt nach einem `git pull` neue [Migrationen](docs/database.md#migrationen) ein.

## Technik

| Bereich | Technologie |
|---|---|
| Frontend | React 18, TypeScript, Vite |
| Backend | Python 3.11, FastAPI, SQLAlchemy 2 |
| Datenbank | PostgreSQL 15 |
| Export | fpdf2, python-pptx, Moodle-XML |
| Tests | pytest, Vitest, GitHub Actions |
| Betrieb | Docker Compose, nginx, Caddy |

```text
backend/         FastAPI-Anwendung und Tests
frontend/        React-Anwendung und Tests
db-init/         Tabellen und Prompt-Vorlagen für eine neue Datenbank
db-migrations/   Änderungen für bestehende Datenbanken
docs/            Dokumentation
```

## Dokumentation

| Dokument | Inhalt |
|---|---|
| [Architektur](docs/architecture.md) | Aufbau, Abläufe und Entscheidungen |
| [API](docs/api.md) | Anmeldung, Jobs, Fehler und Regeln der Endpunkte |
| [Datenbank](docs/database.md) | Schema, Migrationen und Sicherung |
| [Konfiguration](docs/configuration.md) | Alle Umgebungsvariablen |
| [Deployment](docs/deployment.md) | Betrieb auf einem Server mit HTTPS |
| [Tests](docs/testing.md) | Tests ausführen und schreiben, CI |

Regeln für die Mitarbeit stehen in [CONTRIBUTING.md](CONTRIBUTING.md). Sicherheitslücken bitte wie in [SECURITY.md](SECURITY.md) beschrieben melden.

## Team

Projekt an der FH Technikum Wien, mitgewirkt haben:

- Emre Can Yüksel
- Elena Dordevic
- Abdullah Hakimi
- Melek Bice
- Hakan Sevik
- Arun Sherzai
- Shez Abbas Soltani

## Lizenz

Alle Rechte vorbehalten. Der Code ist öffentlich einsehbar, darf aber ohne Zustimmung des Teams nicht kopiert, verändert oder weiterverwendet werden.

Die mitgelieferten Schriften stehen unter [eigener Lizenz](backend/app/assets/fonts/LICENSE).
