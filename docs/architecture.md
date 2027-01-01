# Architektur

## Überblick

```mermaid
flowchart LR
    F[Frontend<br>React] -->|REST, JWT| A[Backend<br>FastAPI]
    A --> D[(PostgreSQL)]
    A -->|Prompts| K[OpenAI-kompatible API<br>oder Ollama]
    A --> M[Mailserver]
```

Das Frontend spricht nur mit dem Backend. Das Backend prüft Eingaben, führt die Generierung im Hintergrund aus und speichert alles in PostgreSQL. Den Betrieb auf einem Server zeigt [Deployment](deployment.md).

## Backend

Alle Pfade beziehen sich auf `backend/app`. Abhängigkeiten zeigen nur nach unten:

| Ordner | Aufgabe |
|---|---|
| `api/` | Request annehmen, Benutzer prüfen, Service aufrufen |
| `services/` | Geschäftslogik, KI-Stufen, Exporte |
| `persistence/` | Datenbankzugriffe |
| `models/` | Tabellen in `sql_models.py`, sonst Pydantic-Modelle |
| `core/` | Fehlerklassen, Anmeldung, Rate-Limit, E-Mail |

Älterer Code hält das nicht überall ein, neuer schon.

Fehler mit eigenem Code stehen in `core/exceptions.py`, `main.py` macht daraus die Antwort. Welche Formen es gibt, beschreibt die [API-Doku](api.md#fehler).

## Generierung

### Ablauf eines Auftrags

1. Das Backend prüft Eingaben, KI-Auswahl und Lehrveranstaltungen, legt einen Job an und antwortet sofort mit der `job_id`.
2. `services/job_runner.py` führt den Job im Hintergrund aus, `batch_runner.py` teilt ihn in Batches von 30 Fragen oder 15 Folien. Bis zu 3 Batches laufen gleichzeitig, mit Ollama nur einer. Ist das Limit des Anbieters pro Minute erreicht, wartet `llm_client.py` bis zu 60 Sekunden und fragt erneut.
3. Jeder Batch durchläuft die Stufen. `generation/stage_runner.py` füllt die Vorlage aus `prompt_templates`, fragt die KI und speichert Prompt und Antwort in `prompts`.
4. Ein Validator prüft jede Antwort. Ist sie unbrauchbar, geht die Fehlermeldung mit dem nächsten Versuch an die KI. Nach 3 Versuchen gilt die Stufe als gescheitert, und der Batch beginnt von vorn, insgesamt höchstens dreimal.
5. Die Ergebnisse liegen als Entwürfe in `generated_questions` oder `generated_slides`. Erst beim Speichern kommen sie ins Archiv, und die Entwürfe werden gelöscht.

Bricht ein Job ab, werden seine Teilergebnisse gelöscht.

### Stufen für Fragen

| Stufe | Aufgabe |
|---|---|
| `SKELETON` | Typ und Schwierigkeit jeder Frage festlegen |
| `CONTENT` | Fragetext, Antworten und Begründung schreiben |
| `IMPROVE` | Sprache und Didaktik verbessern, Typ und Schwierigkeit bleiben. Danach mischt das Backend die Antworten. |
| `FACT_CHECK` | Nur mit Unterlagen: [Belege suchen](features/fact-checking.md) |

Batches kennen einander nicht. Ab zwei Batches sucht `DEDUPLICATE` deshalb in allen Fragen nach inhaltlich doppelten, `REPLACE_DUPLICATES` schreibt Ersatz. Scheitert das, bleiben die Fragen, wie sie sind.

### Stufen für Folien

| Stufe | Aufgabe |
|---|---|
| `SLIDES_OUTLINE` | Gliederung aller Folien mit Titel, Typ, Kerngedanke und Layout, einmal pro Auftrag |
| `SLIDES_CONTENT` | Inhalt und Sprechernotizen passend zum Layout |
| `SLIDES_IMPROVE` | Fachlich, sprachlich und didaktisch prüfen. Anzahl, Reihenfolge, Typ und Layout bleiben. |

Das Muster folgt den Folien der FH: kurze Titel, Punkte mit Unterpunkten und ab 12 Folien eine Agenda, ab 17 Folien auch Kapitelfolien. Farben und Maße stehen in `pptx_export_service.py` und für die Vorschau in `slides.css`. Logo und Titelbild liegen in `backend/app/assets/images` und `frontend/src/assets`; ein Austausch betrifft beide Ordner.

Welche Felder ein Layout füllt und wie viel Text erlaubt ist, steht in `LAYOUT_RULES` in `validators/slides_content_validator.py`. Jede Einheit beginnt mit einem Fallbeispiel, die Folie danach löst es und stellt damit das Thema vor. Alle weiteren Folien bauen darauf auf; `link` in der Gliederung hält fest, wie eine Folie an die vorherige anschließt. Ein „Bsp.“ steht nur dort, wo die Gliederung für schwierigen Stoff eines vorsieht.

Diesen Aufbau prüft `find_structure_problems` in `validators/slides_outline_validator.py`, außer bei eigenen Prompts. Stimmt er auch nach 3 Versuchen nicht, gilt die Gliederung mit den wenigsten Fehlern. Gibt es Kapitelfolien, übernimmt die Agenda deren Titel im Code, und `SLIDES_IMPROVE` kann sie nicht umbenennen.

Bei Folien entsteht zuerst die Gliederung, danach schreiben alle Batches gleichzeitig. Vor `SLIDES_IMPROVE` wartet ein Batch auf die Inhalte der früheren und bekommt sie ohne Notizen zum Abgleich. Nur spätere Folien weichen früheren aus, sonst würden beide Seiten denselben Punkt ersetzen.

### Neu generieren

- **Fragen im Archiv:** `REVISE` bekommt die ausgewählten Fragen, die übrigen der Sammlung und auf Wunsch eine Anmerkung. Die neuen Fassungen sind Entwürfe, bis sie eine Frage ersetzen oder zusätzlich übernommen werden.
- **Sammlung erweitern:** Läuft durch alle Stufen, mit Thema, Sprache und Unterlagen der Sammlung.
- **Einzelne Folie:** `SLIDES_REVISE` bekommt die Folie, die übrigen ohne Notizen, die Unterlagen und die Anmerkung. Der Vorschlag geht direkt an den Browser. Erst das Speichern des Decks übernimmt ihn.

Erweitern und Neugenerieren ändern eine bestehende Sammlung. Deshalb gilt:

- Starten, Übernehmen, Ersetzen und Verwerfen sperren die Zeile in `generation_requests` (`SELECT … FOR UPDATE`). Auch der Job prüft unter dieser Sperre vor jedem Schreiben, ob er noch aktuell ist.
- Pro Sammlung läuft höchstens ein solcher Job. Bewegt er sich 15 Minuten nicht, gilt er als abgebrochen.
- Während die KI antwortet, ist nichts gesperrt.
- Beim Ersetzen behält die Frage ihre ID und ihre Lehrveranstaltungen.
- Entwürfe mit gleichem Fragetext werden markiert (`archive/duplicate_check.py`). Groß- und Kleinschreibung, Leerraum und Satzzeichen zählen dabei nicht. Übernehmen lassen sie sich trotzdem.

### Neustart des Servers

Während ein Job läuft, hält sein Prozess eine Sperre in PostgreSQL (`persistence/job_lock.py`). Beim Start markiert `services/job_recovery.py` unfertige Jobs ohne Sperre als fehlgeschlagen. Fortgesetzt werden sie nicht, der Nutzer startet sie neu.

### Anbieterwahl

`services/llm_selection.py` prüft Anbieter und Modell gegen die Konfiguration und erstellt pro Auftrag einen Provider, den alle Batches und Stufen verwenden. Parallele Aufträge beeinflussen einander deshalb nicht. Einen automatischen Wechsel zu einem anderen Anbieter gibt es nicht.

Ein weiterer Anbieter braucht eine Klasse mit `complete(prompt) -> str` (`llm_provider.py`) und einen Zweig in `llm_selection.py`. Vorbild ist `ollama_provider.py`.

## Unterlagen und Formeln

**PDF-Upload:** PyMuPDF liest den Text aus. Enthält das PDF mehr als 50.000 Zeichen, wird es abgelehnt, damit kein Teil unbemerkt fehlt. Der Text geht mit dem Auftrag an die KI. Die Datei selbst bleibt in `uploaded_documents` und lässt sich im Archiv herunterladen.

**Formeln** stehen in Fragen und Folien als LaTeX zwischen Dollarzeichen. Was als Formel zählt, legen `frontend/src/utils/formulaText.ts` und `backend/app/services/slide_text.py` gleich fest. Beide müssen zusammen geändert werden.

| Ausgabe | Darstellung |
|---|---|
| Browser | gesetzt mit KaTeX (`FormattedText.tsx`) |
| PowerPoint | bearbeitbare Formel (`formula_omml.py`) |
| Moodle | `\( … \)` |
| PDF | lesbarer Text wie `P(A ∩ B)/P(B)` (`formula_text.py`) |

Lässt sich eine Formel nicht umwandeln, erscheint ihr Text.

## Anmeldung

- Passwörter werden mit bcrypt gehasht.
- Das JWT gilt 8 Stunden. Bei offener App verlängert das Frontend es, höchstens bis 7 Tage nach der Anmeldung.
- Das Token enthält einen Fingerabdruck des Passworts. Ein Passwortwechsel beendet deshalb alle Anmeldungen.
- Links zum Zurücksetzen gelten 15 Minuten und einmal. Gespeichert wird nur ihr Hash.
- Versuche zählt die Tabelle `rate_limit_attempts`, damit die Grenzen über alle Worker gelten.
- Jeder Zugriff auf Nutzerdaten prüft das Eigentum im Backend.

## Frontend

### Schichten

Alle Pfade beziehen sich auf `frontend/src`. Jede Schicht verwendet nur die darunterliegenden:

| Schicht | Aufgabe | Beispiel |
|---|---|---|
| `pages/` | Setzt eine Seite aus Hooks und Komponenten zusammen, eine Datei pro Route | `pages/slides/SlidesGeneratePage.tsx` |
| `components/` | Zeigt an und meldet Eingaben nach oben, ruft kein `fetch` auf | `components/slides/SlidesPreview.tsx` |
| `hooks/` | Hält Zustand und Abläufe einer Seite | `hooks/slides/useSlidesGenerateForm.ts` |
| `validators/` | Prüft Formulare vor dem Absenden | `validators/slidesGenerateValidator.ts` |
| `services/` | Eine Datei pro API-Bereich, übersetzt zwischen Formular- und API-Feldern | `services/slidesApi.ts` |
| `services/apiClient.ts` | Setzt den Auth-Header, liest JSON und wirft die Fehlerklassen | `apiCall` |

`services/exportApi.ts` ruft `fetch` selbst auf, weil Exporte Dateien statt JSON liefern. Die Routen stehen in `App.tsx`. `ProtectedRoute` verlangt eine Anmeldung, `GuestRoute` leitet angemeldete Nutzer auf die Startseite.

### Contexts

**`context/AuthContext.tsx`** hält das JWT und speichert es im `localStorage` unter `authToken`. Beim Laden wird ein abgelaufener Token verworfen. Antwortet das Backend mit `401`, ruft `apiClient` das hier registrierte `logout` auf.

**`context/JobContext.tsx`** verfolgt den zuletzt gestarteten Job:

- `addJob` merkt sich Job-ID, Jobtyp und LV-Auswahl im `localStorage` unter `activeJobId`. Dadurch wird der Job nach einem Neuladen wieder aufgenommen.
- Alle zwei Sekunden wird `GET /api/jobs/{job_id}` abgefragt, bis der Job `completed` oder `failed` ist.
- Bei Netzwerk- und Serverfehlern läuft die Abfrage weiter und zeigt „Verbindung wird wiederhergestellt“. Nach 15 Fehlversuchen in Folge gilt der Job in der Oberfläche als fehlgeschlagen.
- Ein fertiger Job bleibt erhalten, bis das Ergebnis gespeichert oder geschlossen wird. `dismissJob` und das Abmelden entfernen ihn.

`JobStatusBar` zeigt den Stand auf allen Seiten. Die Hooks der Seiten lesen `activeJob` und übernehmen nur Ergebnisse ihres eigenen Jobtyps.

### Fehler

1. `error-handling/apiErrorParser.ts` macht aus der HTTP-Antwort einen `ApiError` mit Status und Fehlercode. Weitere Klassen wie `NetworkError` stehen in `AppErrors.ts`.
2. `error-handling/errorMappers.ts` übersetzt den Fehler in eine deutsche Meldung. Bekannte Codes des Backends stehen in `errorCodes.ts`, unbekannte bekommen eine allgemeine Meldung je Status.
3. Hooks speichern die Meldung, `ErrorBanner` zeigt sie an.

Fehler beim Rendern fängt `ErrorBoundary` in `layout/Layout.tsx` ab. Kopfzeile und Navigation bleiben dabei benutzbar.

### Dialoge und ungespeicherte Änderungen

`Modal` und `ConfirmDialog` verwenden `hooks/shared/useDialog.ts`: Der Fokus bleibt im Dialog und kehrt danach zum Auslöser zurück, Escape schließt nur den obersten Dialog, die Seite dahinter scrollt nicht. Neue Dialoge bauen auf einer der beiden Komponenten auf.

`hooks/shared/useUnsavedChanges.ts` fragt nach, bevor Änderungen durch einen Seitenwechsel oder das Schließen des Tabs verloren gehen. Der Hook nutzt `useBlocker` und braucht deshalb den Data-Router aus `index.tsx`. In Tests ersetzt ihn `test/DataRouter.tsx`.

### Styles

- `styles/base.css` enthält Farben, Abstände und Schriftgrößen als CSS-Variablen. Neue Styles verwenden nur diese.
- `layout.css`, `forms.css`, `buttons.css`, `modal.css` und `shared.css` gelten überall, die übrigen Dateien für einen Bereich. `main.css` importiert alle.
- Regeln für schmale Fenster stehen in derselben Datei wie die normalen. Ab 1024px Breite ist die Navigation links sichtbar, darunter öffnet sie sich über „Menü“.
- Fragen und Folien haben eigene Farben aus `result-colors.css`.

**Dunkles Design:** `base.css` überschreibt die Variablen unter `:root[data-theme='dark']`, neue Farben brauchen also zwei Werte. Flächen mit weißem Text verwenden `--color-primary-fill`, Text und Rahmen `--color-primary`. Ohne eigene Auswahl gilt die Einstellung des Systems. Umgeschaltet wird in `hooks/shared/useTheme.ts`. Folien bleiben immer hell, weil sie so exportiert werden.

### Beispiel: neue Seite „Statistik“

1. `types/statistics.ts`: Typen der API-Antwort
2. `services/statisticsApi.ts`: Aufruf über `apiCall`
3. `hooks/statistics/useStatistics.ts`: Laden, Ladezustand und Fehlermeldung über `getUserFriendlyMessage`
4. `components/statistics/`: Anzeige, falls sie nicht direkt in die Seite passt
5. `pages/statistics/StatisticsPage.tsx`: setzt Hook und Komponenten zusammen
6. Route in `App.tsx`, bei Bedarf in `ProtectedRoute`, und Eintrag in `NAV_GROUPS` in `layout/Layout.tsx`, daraus entsteht auch der Fenstertitel
7. `styles/statistics.css`, falls nötig, mit Import in `main.css`
8. Tests unter `test/` im passenden Unterordner

## Entscheidungen

| Entscheidung | Grund |
|---|---|
| Mehrere kleine Stufen statt einer Anfrage | Jede Stufe lässt sich prüfen und einzeln wiederholen. |
| Hintergrundjobs im Backend-Prozess statt einer Warteschlange | Kein weiterer Dienst nötig. Dafür brechen Jobs bei einem Neustart ab. |
| Entwürfe in eigenen Tabellen | Ins Archiv kommt nur, was Lehrende bewusst speichern. |
| Prompt-Vorlagen in der Datenbank | Alle Stufen und Sprachen werden gleich geladen. Änderungen brauchen eine Migration. |
| Mehrere Lehrveranstaltungen pro Frage | Dieselbe Frage passt in mehrere Fächer, ohne kopiert zu werden. |
| SQL-Dateien statt Alembic | Einfach nachzuvollziehen. Dafür muss jeder selbst wissen, welche Migrationen schon eingespielt sind. |
