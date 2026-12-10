# Evaluierung: Test-Sets, Testläufe und Bewertung (SCRUM-72 / SCRUM-18)

Dieses Dokument legt verbindlich fest, wie Test-Sets aufgebaut sind, wie ein Testlauf KI-Modelle (OpenAI und Ollama) befragt, wie Antworten bewertet werden, welcher Schwellwert gilt und wo die Grenzen der Methode liegen.

---

## 1. Zweck & Grundregeln

Mit der Evaluierung messen Lehrende und das Projektteam reproduzierbar, wie gut ein Sprachmodell Fachfragen anhand hinterlegter Referenzantworten beantwortet. Sie bildet die Grundlage für den Modellvergleich Ollama gegen OpenAI GPT in Sprint 5 (Deliverables D5 und D6).

### Grundregeln:
1. **Unabhängig vom Fragenarchiv:** Die Evaluierung liest oder verändert keine gespeicherten Prüfungsfragen oder Foliendecks.
2. **Strikte Benutzertrennung:** Jeder Nutzer sieht und bearbeitet nur eigene Test-Sets und Testläufe. Fremde oder unbekannte IDs unter `/api/evaluation/*` ergeben einheitlich HTTP `404`.
3. **Freigabeprüfung vor dem Start:** Anbieter (`provider`) und Modell (`model`) werden vor Jobstart wie bei Fragen und Folien über `resolve_selection` geprüft. Nicht freigegebene Modelle/Anbieter, OpenAI ohne hinterlegten Server-API-Key oder ein leeres Test-Set werden vor dem Start mit HTTP `422` abgelehnt.
4. **Hintergrundauftrag mit Abbruch:** Jeder Testlauf läuft asynchron als Job (`job_type = "evaluation"`) mit Fortschritt pro Frage (`GET /api/jobs/{job_id}`) und kann über `DELETE /api/jobs/{job_id}` abgebrochen werden.
5. **Fairer Modellvergleich:** Unabhängig davon, welches Modell geantwortet hat (OpenAI oder Ollama), bewertet **immer dasselbe lokale Embedding-Modell** über Ollama (`nomic-embed-text`).
6. **Fehlertoleranz (Graceful Degradation):** Schlägt eine einzelne Frage fehl oder ist das Embedding-Modell nicht erreichbar, bricht der Testlauf **nicht** ab (`score = null`, der Lauf läuft bis `completed` durch).
7. **Migrationen nur lokal:** Datenbankmigrationen (`004`, `005`) werden nur lokal eingespielt; Deployment und Migration auf der FH-Umgebung übernimmt InnoLab 3 am Semesterende.

---

## 2. Begriffe & Datenmodell (SCRUM-19)

Das Datenformat aus Epic SCRUM-72 ist unverändert in PostgreSQL (`db-init/01_tables.sql`, Migration `db-migrations/004_add_evaluation.up.sql`) und den Backend-Modellen (`evaluation_models.py`, `sql_models.py`) umgesetzt:

| Begriff | Tabelle | Felder & Regeln |
|---|---|---|
| **Test-Set** | `evaluation_test_sets` | `id` (UUID), `user_id` (FK → `users`, `CASCADE`), `name` (1–255 Zeichen, getrimmt), `language` (`"de"` \| `"en"`, Standard `"de"`), `description` (optional), `created_at`, `updated_at`. Höchstens **100 Fragen** pro Set. |
| **Testfrage** | `evaluation_items` | `id` (UUID), `test_set_id` (FK → `evaluation_test_sets`, `CASCADE`), `position` (ab `1`, lückenlos; rückt beim Löschen nach), `question` (Pflicht), `expected_answer` (Pflicht), `context` (optional, max. **5000 Zeichen**), `created_at`. |
| **Testlauf** | `evaluation_runs` | `id` (UUID), `test_set_id` (FK, `CASCADE`), `provider` (`"openai"` \| `"ollama"`), `model`, `status` (`"pending"` \| `"running"` \| `"completed"` \| `"failed"`), `job_id` (FK → `jobs`, `ON DELETE SET NULL`), `created_at`, `finished_at`. |
| **Ergebnis** | `evaluation_results` | `id` (UUID), `run_id` (FK, `CASCADE`), `item_id` (FK, `CASCADE`), `answer` (Text oder `null`), `score` (`0.0`–`1.0` oder `null`), `matched` (Boolean, Standard `false`), `duration_ms` (Int ≥ 0), `error` (optional), `created_at`. Eindeutig pro `(run_id, item_id)`. |

- **Eine Sprache pro Test-Set:** `language` bestimmt die Sprache des Antwort-Prompts (`EVAL_ANSWER`). Damit Modellantwort und `expected_answer` in derselben Sprache verglichen werden, werden deutsche und englische Fragen in getrennten Test-Sets geführt (Referenz-Sets aus SCRUM-74 in `backend/tests/fixtures/evaluation/`: `testset_grundlagen.json` mit 16 deutschen Fragen, `testset_grundlagen_en.json` mit 8 englischen Fragen).
- **Nachvollziehbarkeit pro Lauf:** Beim Start eines Testlaufs friert das Backend die geltenden Werte für `match_threshold` und `embedding_model` in `jobs.request_data` ein und liefert sie bei `GET /api/evaluation/runs/{run_id}` mit aus.

---

## 3. Ablauf eines Testlaufs, Prompt & Messgrößen (SCRUM-73)

### 3.1 Ablaufdiagramm

```mermaid
flowchart TD
    A["POST /api/evaluation/test-sets/{id}/runs"] --> B{"Eigentum & Auswahl gültig?"}
    B -- "Fremd / unbekannt" --> C["HTTP 404"]
    B -- "Modell gesperrt / Set leer / Key fehlt" --> D["HTTP 422"]
    B -- "Gültig" --> E["Job & Run anlegen (status = pending)"]
    E --> F["Hintergrundlauf startet (status = running)"]
    F --> G["Nächste Frage nach position: Prompt EVAL_ANSWER rendern"]
    G --> H["Modell aufrufen, duration_ms messen, <think>-Blöcke entfernen"]
    H --> I{"Antwort erhalten?"}
    I -- "Nein (Timeout / Fehler)" --> J["answer = null, score = null, Fehler in error"]
    I -- "Ja" --> K{"Embedding über Ollama /api/embed möglich?"}
    K -- "Ja" --> L["Kosinus-Ähnlichkeit -> score & matched"]
    K -- "Nein" --> M["score = null, matched = false, Hinweis in error"]
    J --> N["Ergebnis sofort speichern & Job-Fortschritt aktualisieren"]
    L --> N
    M --> N
    N --> O{"Weitere Fragen offen & nicht abgebrochen?"}
    O -- "Ja" --> G
    O -- "Abgebrochen" --> P["Run & Job = failed (Teilergebnisse bleiben)"]
    O -- "Alle Fragen fertig" --> Q["Kennzahlen aggregieren, Run & Job = completed"]
```

### 3.2 Antwort-Prompt (`EVAL_ANSWER`)

Die Vorlage `EVAL_ANSWER` liegt in `db-init/02_questions_templates.sql` sowie in `db-migrations/005_eval_answer_template.up.sql` und wird anhand von `test_set.language` gewählt.

**Deutsch (`de`):**
```text
Beantworte die folgende Frage kurz und sachlich in einem bis drei Sätzen auf Deutsch.
{% if context %}
Verwende nur den folgenden Kontext. Steht die Antwort nicht im Kontext, schreibe genau: "Die Antwort steht nicht im Kontext."

=== KONTEXT (BEGINN) ===
{{ context }}
=== KONTEXT (ENDE) ===
{% endif %}

Frage: {{ question }}

Gib nur die Antwort als Fließtext zurück, ohne Überschrift, ohne Aufzählung, ohne JSON und ohne Wiederholung der Frage.
```

**Englisch (`en`):**
```text
Answer the following question briefly and factually in one to three sentences in English.
{% if context %}
Use only the following context. If the answer is not in the context, write exactly: "The answer is not in the context."

=== CONTEXT (BEGIN) ===
{{ context }}
=== CONTEXT (END) ===
{% endif %}

Question: {{ question }}

Return only the answer as plain text, without a heading, without a list, without JSON and without repeating the question.
```

- **Formatvorgabe:** 1–3 Sätze reiner Fließtext ohne Überschriften, Listen oder Fragewiederholung halten die Modellantwort strukturell nah an der kurzen Referenzantwort (`expected_answer`) und reduzieren Längenverzerrungen im Embedding.
- **Bereinigung:** Bei lokalen Modellen wie `qwen3:8b` (`think: false`, `temperature: 0.7`) entfernt das Backend vor der Bewertung zusätzlich etwaige `<think>…</think>`-Blöcke.

### 3.3 Fehlerbehandlung & zusätzliche Messgrößen

- **Einzelfehler:** Schlägt der Modellaufruf einer Frage fehl, bleibt `answer = null`, die Fehlermeldung steht in `error`, und der Lauf fährt mit der nächsten Frage fort.
- **Ausfall des Embedding-Modells:** Ist Ollama oder `nomic-embed-text` nicht erreichbar, bleibt `score = null` (`matched = false`, `error = "Bewertung nicht möglich: …"`). `AnswerScorer` merkt sich den Ausfall für den Rest des Laufs, um nicht bei jeder Folgefrage erneut auf ein Timeout zu warten.
- **Gemessene Größen (Sprint 4):** Pro Frage wird die reine Modell-Antwortzeit **`duration_ms`** (ohne anschließendes Embedding) erfasst. Pro Lauf aggregiert die API `item_count`, `answered_count`, `error_count`, `scored_count`, `matched_count`, `average_score` und `average_duration_ms` (Übereinstimmungsrate bei Auswertungen: `matched_count / scored_count`).
- **Abgrenzung zu Sprint 5:** Tokenverbrauch und API-Kosten werden in Sprint 4 **nicht** gemessen; sie folgen mit Dashboard-Diagrammen (SCRUM-21), dem Vergleichslauf Ollama gegen GPT (SCRUM-22) und der Analyse (SCRUM-23) in Sprint 5.

---

## 4. Bewertung & Schwellwert

### 4.1 Berechnungsverfahren

Da korrekte Freitextantworten unterschiedlich formuliert sein können, ist ein Wort-für-Wort-Vergleich ungeeignet. Bewertet wird die **semantische Ähnlichkeit**:

1. `answer` und `expected_answer` werden gemeinsam an den lokalen Ollama-Endpunkt `POST /api/embed` mit `EVALUATION_EMBEDDING_MODEL` (Standard: **`nomic-embed-text`**, einmalig `ollama pull nomic-embed-text`) gesendet.
2. Aus beiden Vektoren $\vec{a}$ und $\vec{b}$ wird die Kosinus-Ähnlichkeit berechnet, auf das Intervall `[0, 1]` begrenzt (negative Werte zählen als `0`) und auf 4 Nachkommastellen gerundet:

$$
\text{score} = \text{round}\left(\min\left(1,\; \max\left(0,\; \frac{\vec{a} \cdot \vec{b}}{\|\vec{a}\| \cdot \|\vec{b}\|}\right)\right),\; 4\right)
$$

3. Ab `score >= EVALUATION_MATCH_THRESHOLD` (Standard: **`0.80`**) gilt die Antwort als übereinstimmend (`matched = true`).

### 4.2 Messwerte mit `nomic-embed-text` (SCRUM-73 / SCRUM-74, 07.12.2026)

**Echte Testläufe mit `qwen3:8b` auf den Referenz-Test-Sets aus SCRUM-74:**

| Test-Set | Fragen | Übereinstimmend (`≥ 0,80`) | Ø Score | Niedrigster Score |
|---|---:|---:|---:|---|
| `testset_grundlagen.json` (Deutsch) | 16 | 16 von 16 (100 %) | `0,93` | `0,82` |
| `testset_grundlagen_en.json` (Englisch) | 8 | 7 von 8 (87,5 %) | `0,91` | `0,78` *(inhaltlich richtig, abweichend formuliert)* |

**Gezielte Gegenproben mit abgewandelten und falschen Antworten (`nomic-embed-text`):**

| Art der Modellantwort | Score (SCRUM-73, 07.12.) | Eigene Probe (SCRUM-18, 10.12.) | `matched` bei `0,80` | Bewertung |
|---|---:|---:|---|---|
| Richtig, anders formuliert | `0,95` | `0,9660` | `true` | Korrekt erkannt |
| Teilweise richtig (nur IPv4 statt IPv4 und IPv6) | `0,94` | `0,9015` | `true` | Unvollständigkeit **nicht** erkannt |
| **Falsche Zahlen zum richtigen Thema („64 Bit“ statt „32 Bit“)** | **`0,985`** | **`0,9868`** | **`true`** | **Faktenfehler nicht erkannt** |
| Falscher Inhalt im selben Fachgebiet (DNS statt TCP / IP-Adresslänge) | `0,57` | `0,7161` | `false` | Korrekt abgelehnt *(unter `0,80`)* |
| Themenfremde Antwort (z. B. Biologie) | `0,59` | `0,5126` | `false` | Korrekt abgelehnt |
| „Die Antwort steht nicht im Kontext.“ (trotz Antwort im Text) | `0,47` | – | `false` | Korrekt abgelehnt |
| Falsche Antwort auf Englisch | `0,49` | – | `false` | Korrekt abgelehnt |

### 4.3 Entscheidung zum Schwellwert: `0,80` bleibt verbindlich

Der Standardwert **`EVALUATION_MATCH_THRESHOLD = 0.80`** wird bestätigt und beibehalten:

1. **Sauberer Trennkorridor zu Fehlantworten:** Themenfremde Antworten liegen unter `0,60` (`0,47`–`0,59`), und selbst inhaltlich falsche Antworten aus demselben Fachgebiet mit ähnlichen Fachbegriffen (DNS statt IP-Adresslänge: `0,7161`) bleiben unter `0,80`, während korrekte Antworten ab `0,78` beginnen.
2. **Anheben löst das Faktenproblem nicht:** Selbst ein strenger Schwellwert von `0,90` oder `0,95` würde Zahlendreher (`0,985`) oder Teilantworten (`0,94`) durchlassen, aber viele korrekte Umformulierungen (`0,82`–`0,89`) fälschlich als Fehler werten.
3. **Bewusst kein Absenken auf `0,75`:** In der Oberfläche (SCRUM-20) dient der Filter „Nicht übereinstimmend“ dazu, Grenzfälle gezielt manuell zu prüfen. Dass eine freier formulierte Antwort mit `0,78` dort zur kurzen Sichtprüfung auffällt, ist gewollt. Zudem vermeidet `0,80` einen Deckeneffekt (100 % Treffer schon beim kleinen `8b`-Modell) beim Vergleich gegen GPT-4o in Sprint 5. Für den Modellvergleich werden stets `matched`-Quote **und** `average_score` gemeinsam betrachtet.

---

## 5. Grenzen der Methode & Ausblick

> **Wichtig:** Der Embedding-Score misst **semantische Ähnlichkeit (Themen- und Bedeutungsnähe), keine fachliche Richtigkeit**. Diese Grenze ist bei der Analyse in Sprint 5 (SCRUM-23) zwingend zu berücksichtigen.

- **Zuverlässig erkannt (`< 0,60`):** Themenverfehlungen, Verwechslungen ganzer Konzepte (z. B. DNS statt TCP), leere Ausweichantworten („steht nicht im Kontext“) und komplett falsche Aussagen.
- **Nicht erkannt – falsche Fakten/Zahlen im richtigen Kontext:** Ändert sich in einem fachlich passenden Satz nur eine Zahl, ein Begriff oder eine Verneinung (z. B. „IPv4 verwendet **64-Bit**-Adressen“ statt „32-Bit“), bleibt der Satzvektor fast identisch (`0,985`).
- **Nicht erkannt – unvollständige Antworten:** Fehlt bei mehrteiligen Fragen eine Hälfte der Antwort (nur IPv4 ohne IPv6), bleibt der Score mit `0,94` hoch.
- **Längen- und Sprachempfindlichkeit:** Sehr knappe Stichworte oder sehr lange Ausschweifungen verzerren den Kosinus-Score gegenüber einer 1–2-sätzigen Referenzantwort (siehe englischer Grenzfall `0,78`). Antwort und Referenz müssen zudem in derselben Sprache stehen.

**Ausblick (nicht Teil von Sprint 4):** Um falsche Zahlen, Verneinungen oder fehlende Teilaspekte automatisiert aufzudecken, wäre eine nachgelagerte Prüfung durch ein Sprachmodell (**LLM-as-a-Judge** mit explizitem Faktenabgleich gegen `expected_answer`) oder eine regelbasierte Pflichtbegriff-Prüfung erforderlich. In Sprint 4 wird dies bewusst nicht gebaut; auffällige Ergebnisse werden manuell gesichtet.

---

## 6. Konkretes Beispiel

### 6.1 Test-Set importieren (`POST /api/evaluation/test-sets/import`)

```json
{
  "name": "Netzwerke Kurztest (de)",
  "language": "de",
  "description": "Beispiel-Set mit Kontext aus den Lehrunterlagen",
  "items": [
    {
      "question": "Wie läuft der Drei-Wege-Handshake von TCP ab?",
      "expected_answer": "Der Client sendet SYN, der Server antwortet mit SYN-ACK, und der Client bestätigt mit ACK.",
      "context": "TCP verwendet einen Drei-Wege-Handshake zum Verbindungsaufbau: Der Client sendet ein SYN-Paket, der Server antwortet mit SYN-ACK, und der Client bestätigt mit ACK."
    }
  ]
}
```

### 6.2 Ergebnis eines Testlaufs (`GET /api/evaluation/runs/{run_id}`)

Nach Start über `POST /api/evaluation/test-sets/{id}/runs` mit `{"provider": "ollama", "model": "qwen3:8b"}`:

```json
{
  "id": "a4f0c812-3b9d-4e21-9c1a-8f52e10d4b77",
  "test_set_id": "6d12b9e0-7c44-4a18-b512-3e9f01c8a211",
  "test_set_name": "Netzwerke Kurztest (de)",
  "provider": "ollama",
  "model": "qwen3:8b",
  "status": "completed",
  "job_id": "f19e4a30-1d8b-47c9-8a63-0c2b5e71d904",
  "created_at": "2026-12-07T22:15:00Z",
  "finished_at": "2026-12-07T22:15:04Z",
  "item_count": 1,
  "answered_count": 1,
  "error_count": 0,
  "scored_count": 1,
  "matched_count": 1,
  "average_score": 0.9612,
  "average_duration_ms": 1840,
  "match_threshold": 0.8,
  "embedding_model": "nomic-embed-text",
  "results": [
    {
      "id": "c91b7d44-82e1-4f09-a3d5-71e0b64c9f12",
      "item_id": "2e8a5c19-4f70-4b33-9d18-5a6c2f80e341",
      "position": 1,
      "question": "Wie läuft der Drei-Wege-Handshake von TCP ab?",
      "expected_answer": "Der Client sendet SYN, der Server antwortet mit SYN-ACK, und der Client bestätigt mit ACK.",
      "answer": "Beim Drei-Wege-Handshake von TCP sendet der Client zuerst ein SYN-Paket an den Server. Der Server antwortet mit SYN-ACK, woraufhin der Client die Verbindung mit ACK bestätigt.",
      "score": 0.9612,
      "matched": true,
      "duration_ms": 1840,
      "error": null
    }
  ]
}
```

Weiterführende Referenzen: API-Endpunkte in `docs/InnoLab1/api.md` (Abschnitte „Evaluierung: Test-Sets“, „Evaluierung: Testläufe“, „Evaluierung: Oberfläche“), Datenbankschema in `docs/database.md` sowie Referenz-Test-Sets in `backend/tests/fixtures/evaluation/README.md`.
