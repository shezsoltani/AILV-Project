# Fact-Checking: Spezifikation, Ablauf und Datenmodell (SCRUM-62 / SCRUM-13)

Dieses Dokument legt verbindlich fest, wie die automatisierte Quellenprüfung (Fact-Checking) für generierte Fragen abläuft, welches Datenformat verwendet wird und wie Fehler- sowie Randfälle behandelt werden.

---

## 1. Zweck & Grundregeln

Das Fact-Checking ermöglicht es Lehrenden nachzuvollziehen, ob und durch welche konkreten Textstellen eine generierte Frage durch ihre bereitgestellten Unterlagen belegt ist.

### Grundregeln:
1. **Keine Veränderung von Fragen:** Das Fact-Checking prüft ausschließlich; es verändert weder Fragetext, Distraktoren, richtige Antworten noch Begründungen.
2. **Geprüft wird nur gegen den Kontext:** Es wird ausschließlich der mitgegebene Text (`context_text` und/oder `upload_context`) herangezogen, kein allgemeines Weltwissen des Modells.
3. **Wörtliche Zitate:** Jedes Zitat in `evidence` muss wörtlich im Kontext vorkommen. Dies wird strikt vom Backend verifiziert, nicht vom Sprachmodell.
4. **Fehlertoleranz (Graceful Degradation):** Schlägt das Fact-Checking fehl, bricht der Gesamtauftrag **nicht** ab. Die Fragen werden normal ausgeliefert und gespeichert (Status `not_checked` für die Fragen, die nicht belegt werden konnten; siehe Abschnitt 5).
5. **Bedingte Ausführung:** Die Prüfung findet **nur** statt, wenn ein Kontext übergeben wurde. Ohne Kontext entfällt die Stufe vollständig.
6. **Provider-Kompatibilität:** Das Fact-Checking funktioniert gleichermaßen mit OpenAI- und lokalen Ollama-Modellen.

---

## 2. Datenmodell & Ergebnisformat (`fact_check`)

Jede generierte Frage erhält ein optionales Objekt `fact_check`.

### 2.1 Felddefinitionen

```json
{
  "status": "supported | partially_supported | not_supported | not_checked",
  "evidence": ["Wörtliches Zitat 1", "Wörtliches Zitat 2"],
  "note": "Kurze Begründung in einem Satz."
}
```

| Feld | Typ | Beschreibung |
|---|---|---|
| `status` | String | Einer der vier definierten Statuswerte (`supported`, `partially_supported`, `not_supported`, `not_checked`). |
| `evidence` | List[str] | Liste wörtlicher Zitate aus dem Kontext. Bei `not_supported` und `not_checked` stets eine leere Liste (`[]`). |
| `note` | String | Prägnante Begründung bzw. Zusammenfassung in einem Satz. |

#### Statuswerte im Detail:
- **`supported`**: Frage und korrekte Antwort(en) sind vollständig durch die Unterlagen belegt. Mindestens ein wörtliches Zitat in `evidence`.
- **`partially_supported`**: Nur ein Teil der Aussage oder Antwort ist belegt. Mindestens ein wörtliches Zitat in `evidence`; `note` erläutert, was fehlt.
- **`not_supported`**: Die Unterlagen enthalten keine Belege für die Frage/Antwort. `evidence` ist eine leere Liste (`[]`).
- **`not_checked`**: Die Prüfung konnte nicht erfolgreich durchgeführt werden (z. B. Timeout, Modellfehler, Validierungsfehlschlag) **oder** die Frage wurde nachträglich manuell bearbeitet. Dieser Status wird **ausschließlich vom Backend** gesetzt, niemals vom LLM.

> **Wichtig:** Wurde bei der Generierung kein Kontext mitgegeben (`context_text = null` und `upload_context = null`), bleibt das Feld `fact_check` leer (`null`).

### 2.2 TypeScript / Pydantic Modell

```python
class FactCheckResult(BaseModel):
    status: Literal["supported", "partially_supported", "not_supported", "not_checked"]
    evidence: list[str] = Field(default_factory=list)
    note: str

class GeneratedQuestion(BaseModel):
    id: Optional[UUID] = None
    question: str
    type: str
    difficulty: str
    choices: Optional[list[str]] = None
    correct_index: Optional[int] = None
    correct_indices: Optional[list[int]] = None
    answer: Optional[str] = None
    rationale: Optional[str] = None
    fact_check: Optional[FactCheckResult] = None
```

### 2.3 Beispiel: Vollständiges Fragenobjekt in der API-Antwort

```json
{
  "id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "question": "Was besagt die erste Normalform (1NF) im relationalen Datenbankmodell?",
  "type": "SCQ",
  "difficulty": "easy",
  "choices": [
    "Alle Attributwerte müssen atomar sein und frei von Wiederholungsgruppen.",
    "Jede Tabelle muss mindestens zwei Fremdschlüssel besitzen.",
    "Alle Tabellenspalten müssen verschlüsselt vorliegen."
  ],
  "correct_index": 0,
  "rationale": "Die 1NF verlangt atomare Wertebereiche ohne zusammengesetzte Attribute.",
  "fact_check": {
    "status": "supported",
    "evidence": [
      "Die erste Normalform (1NF) verlangt, dass alle Attributwerte atomar sind, also keine Wiederholungsgruppen enthalten."
    ],
    "note": "Die Anforderung der 1NF wird in den Unterlagen wörtlich definiert."
  }
}
```

---

## 3. Geprüfte Inhalte je Fragetyp

Um Halluzinationen oder inkorrekte Musterlösungen aufzudecken, prüft die Fact-Checking-Stufe **stets die Kombination aus Frage, richtiger Antwort und Begründung**:

- **Fragetext (`stem` / `question`):** Prüft, ob der Sachverhalt der Frage im Text behandelt wird.
- **Richtige Antwort(en):**
  - **SCQ / TRUE_FALSE:** Die durch `choices[correct_index]` ausgewählte Option.
  - **MCQ (Multiple Choice):** **Alle** als richtig markierten Optionen (`[choices[i] for i in correct_indices]`).
  - **SHORT_ANSWER:** Die im Feld `answer` hinterlegte Musterantwort.
- **Begründung (`rationale`):** Erläuterung, warum die Antwort zutrifft.

Distraktoren (falsche Antwortmöglichkeiten) müssen **nicht** in den Unterlagen vorkommen.

---

## 4. Pipeline-Ablauf & Fortschrittsberechnung

Die Fact-Checking-Stufe (`FACT_CHECK`) wird als **4. Stufe** direkt nach `IMPROVE` ausgeführt.

### 4.1 Ablaufdiagramm

```mermaid
flowchart TD
    A[Generierungsauftrag empfangen] --> B[Stufe 1: SKELETON]
    B --> C[Stufe 2: CONTENT]
    C --> D[Stufe 3: IMPROVE]
    D --> E{Kontext vorhanden?}
    E -- Nein --> F[fact_check = null]
    E -- Ja --> G[Stufe 4: FACT_CHECK]
    G --> H{Prüfung erfolgreich?}
    H -- Ja --> I[Ergebnis mit status & evidence anheften]
    H -- Nein / max. Retries erreicht --> J[status = not_checked, evidence = []]
    F --> K[Speichern & API-Response ausliefern]
    I --> K
    J --> K
```

### 4.2 Fortschrittsberechnung (`on_progress`)

Die Fortschrittsanzeige passt sich dynamisch an das Vorhandensein von Kontext an:

| Stufe | Mit Kontext (`context_text` oder `upload_context`) | Ohne Kontext |
|---|---|---|
| **SKELETON** | 25 % ("Grundstruktur wird erstellt") | 33 % ("Grundstruktur wird erstellt") |
| **CONTENT** | 50 % ("Inhalte werden generiert") | 66 % ("Inhalte werden generiert") |
| **IMPROVE** | 75 % ("Fragen werden optimiert") | 100 % ("Fragen werden optimiert") |
| **FACT_CHECK** | vor der Prüfung 75 % ("Quellenbelege werden geprüft"), danach 100 % ("Quellenbelege geprüft") | *(entfällt)* |

Bei mehrteiligen Batches (z. B. 25 Fragen) gilt diese Schrittaufteilung proportional je Teilbatch.

---

## 5. Fehlerbehandlung & Ausfallsicherheit

1. **Wiederholungsversuche:**
   - Pro Fact-Checking-Durchlauf sind bis zu **3 Versuche** (`max_attempts = 3`) zulässig.
   - Ein Wiederholungsversuch wird ausgelöst bei:
     - Ungültigem JSON (Parsing-Fehler).
     - Nicht-Übereinstimmung der Frage-IDs.
     - Ungültigen Statuswerten.
     - Fehlenden Pflichtfeldern.
     - Zitaten, die nicht wörtlich im Kontext vorkommen.
   - Bei jedem Neuversuch wird dem Prompt der Fehlerkontext (`previous_error`, `attempt`) mitgegeben.
2. **Fallback bei anhaltendem Fehler:**
   - Schlagen alle 3 Versuche fehl oder kommt es zu einem Timeout/Dienstausfall des LLMs (z. B. lokaler Ollama-Container offline), wird **keine Exception** nach außen geworfen.
   - **Einzelergebnisse werden behalten (Entscheidung 01.12.2026):** Waren alle 3 Versuche als Ganzes ungültig, behält jede Frage ihr zuletzt gültiges Einzelergebnis (Zitat wörtlich, Status passt). Nur Fragen ohne gültiges Einzelergebnis bekommen `not_checked` mit der Notiz „Für diese Frage konnte kein wörtlicher Beleg aus den Unterlagen bestätigt werden.“ Grund: Vorher machte eine einzige Frage mit falschem Zitat den Beleg aller Fragen des Batches zunichte.
   - **`not_checked`, nicht `not_supported`:** Ein falsches Zitat heißt nur, dass der Beleg nicht bestätigt werden konnte. Oft steht die Antwort sehr wohl in den Unterlagen und das Modell hat den Satz nur umformuliert. `not_supported` würde behaupten, dass sie fehlt.
   - War keine Frage gültig, oder der Anbieter war nicht erreichbar bzw. die Vorlage fehlte, erhält jede Frage:
     ```json
     {
       "status": "not_checked",
       "evidence": [],
       "note": "Quellenprüfung konnte nicht erfolgreich durchgeführt werden."
     }
     ```
   - Der Generierungsauftrag wird erfolgreich abgeschlossen und die Fragen stehen dem Nutzer sofort zur Verfügung.

---

## 6. Manuelle Nachbearbeitung von Fragen (SCRUM-63)

Wird eine bereits geprüfte Frage nachträglich von Hand durch die Lehrkraft bearbeitet (z. B. über den Editor im Archiv `PUT /api/archive/{request_id}/questions`):
- Verändert die Bearbeitung frage- oder antwortrelevante Felder (`stem`, `choices`, `correct_index`, `correct_indices`, `answer`, `rationale`), **verfällt der bisherige Prüfbeleg**.
- Das Backend setzt in diesem Fall das Feld automatisch auf:
  ```json
  {
    "status": "not_checked",
    "evidence": [],
    "note": "Frage wurde manuell nachbearbeitet. Bitte erneut prüfen."
  }
  ```
- Damit wird verhindert, dass modifizierte Fragen fälschlicherweise als durch Quellen belegt ausgewiesen werden.

---

## 7. Grenzen & Validierungsregeln

1. **Kontextlänge & Truncation:**
   - Der maximale Kontext ist auf **5000 Zeichen** begrenzt (`MAX_EXTRACTED_TEXT_LENGTH = 5000`).
   - Längere PDFs oder Texte werden nach Whitespace-Normalisierung deterministisch bei 5000 Zeichen abgeschnitten.
   - Geprüft wird ausschließlich gegen diesen trunkierten Textabschnitt.
2. **Backend-Validierung der Zitate:**
   - Ein Zitat gilt nur dann als gültig, wenn es nach String-Normalisierung (Entfernen redundanter Whitespaces, Trimmen) als exakter Teilstring im normalisierten Kontext enthalten ist.
   - Ein Satzzeichen am Ende des Zitats (z. B. ein Punkt nach einem Satzteil) zählt nicht mit. Kleine Modelle beenden zitierte Satzteile oft mit einem Punkt, der im Text an dieser Stelle nicht steht.
   - Kann ein vom Modell geliefertes Zitat nicht im Kontext gefunden werden, lehnt der Backend-Validator das Fact-Checking-Ergebnis ab. Die Fehlermeldung nennt das falsche Zitat und, falls vorhanden, den ähnlichsten Satz aus den Unterlagen. Diese Meldung bekommt das Modell beim nächsten Versuch als `previous_error`. Das Ergebnis selbst korrigiert das Backend nicht.
   - Sind mehrere Zitate falsch, nennt die Fehlermeldung **alle** (eine Zeile pro Zitat). Vorher wurde nur das erste gemeldet; das Modell korrigierte dann diesen einen Fehler und machte beim nächsten Versuch einen anderen (siehe Abschnitt 10).
3. **Status-Konsistenz:**
   - `status == "supported"` erfordert mindestens 1 gültiges Zitat in `evidence`.
   - `status == "partially_supported"` erfordert mindestens 1 gültiges Zitat in `evidence`.
   - `status == "not_supported"` erfordert `evidence == []`.
   - `status == "not_checked"` wird nur serverseitig vergeben.

---

## 8. Aufbau des Fact-Check-Prompts (SCRUM-14)

Die Prompt-Vorlage `FACT_CHECK` liegt in `db-init/02_questions_templates.sql` (für neue Installationen, Deutsch und Englisch) und in `db-migrations/003_fact_check_templates.up.sql` (für bestehende Datenbanken). Der Text ist in beiden Dateien gleich. Die Migration ersetzt eine schon vorhandene FACT_CHECK-Vorlage, damit lokale Datenbanken mit einer früheren Fassung den neuen Text bekommen. Deployment und Migration auf der FH-Umgebung übernimmt InnoLab 3 am Semesterende.

Im Prompt-Editor der Website ist die Vorlage noch nicht bearbeitbar (nicht Teil von Sprint 3).

### Platzhalter

| Platzhalter | Beschreibung | Pflicht |
|-------------|-------------|---------|
| `{{questions_raw}}` | Die fertigen Prüfungsfragen als JSON (Ausgabe der IMPROVE-Stufe) | Ja |
| `{{context_text}}` | Vom Nutzer eingegebener Kontext (Freitext) | Nein |
| `{{upload_context}}` | Inhalt eines hochgeladenen Dokuments (z. B. PDF-Text) | Nein |
| `{{previous_error}}` / `{{attempt}}` | Feedback-Block bei erneutem Versuch nach Validierungsfehler | Automatisch |

### Aufbau

1. Kurze Aufgabe: richtige Antwort jeder Frage in den Unterlagen suchen und wörtlich belegen.
2. Die Fragen als JSON.
3. Die Unterlagen, klar markiert mit `=== UNTERLAGEN (BEGINN) ===` und `=== UNTERLAGEN (ENDE) ===`. Sie stehen bewusst **nach** den Fragen, also näher an den Anweisungen.
4. Vorgehen in vier Schritten: richtige Antwort bestimmen (je Fragetyp, siehe Abschnitt 3), Satz in den Unterlagen suchen, ganzen Satz kopieren, Status wählen.
5. Regeln für Zitate, mit einem Beispiel für ein richtiges und ein falsches Zitat.
6. Antwortformat (nur JSON-Liste mit `id`, `status`, `evidence`, `note`).
7. Feedback-Block bei Wiederholung: Fehlermeldung des Validators und Aufforderung, den genannten ähnlichsten Satz zu verwenden oder `not_supported` zu setzen.

### Regeln im Prompt

1. **Nur Unterlagen verwenden** – kein eigenes Wissen.
2. **Ganze Sätze Zeichen für Zeichen kopieren** – nichts ändern, nichts ergänzen, nicht zwei Sätze zusammenfügen, einen Satz nicht vorzeitig mit Punkt beenden.
3. **Nicht aus den Fragen zitieren** (`stem`, `choices`, `answer`, `rationale`).
4. **„Der Text erwähnt nicht …“ ist kein Zitat** – gehört in `note`, Status `not_supported`.
5. **Genau ein Ergebnis pro Frage** mit derselben `id`; Fragen nicht verändern.
6. **Nur JSON ausgeben.**

### Ausgabeformat

```json
[
  {
    "id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
    "status": "supported|partially_supported|not_supported",
    "evidence": ["wörtliches Zitat aus den Unterlagen"],
    "note": "kurze Begründung in einem Satz"
  }
]
```

Die Validierung erfolgt durch `backend/app/services/validators/fact_check_validator.py` (siehe Abschnitt 7).

### Erkenntnisse beim Ausprobieren (01.12.2026)

Getestet mit Ollama `qwen3:8b` (Einstellungen wie im Backend: `think: false`, Temperatur 0,7) auf allen drei Unterlagen aus SCRUM-66, Unterlage als `upload_context`, bis zu 3 Versuche wie im Backend, Prüfung mit dem echten Validator. OpenAI wurde nicht getestet (kein Key vorhanden).

| Fassung | Gültiges Ergebnis nach ≤ 3 Versuchen | Davon schon im 1. Versuch | Status wie erwartet (bei gültigen Läufen) |
|---|---|---|---|
| Erste Fassung (30.11.) | 0 von 9 Läufen | 0 | – |
| Überarbeitete Fassung + Validator-Hinweis | 8 von 9 Läufen | 3 | 14 von 18 Fragen pro Durchgang |

Was dem Modell schwerfiel und wie der Prompt darauf reagiert:

- **Satz gekürzt und mit Punkt beendet** („IPv4 verwendet 32-Bit-Adressen.“, im Text geht der Satz weiter). → Prompt verlangt den ganzen Satz; der Validator ignoriert zusätzlich einen Punkt am Ende.
- **Aus der `rationale` der Frage zitiert** statt aus den Unterlagen. → Eigene Regel im Prompt; Unterlagen klar markiert und nach den Fragen.
- **Begriffe aus der Frage übernommen** („OSI-Referenzmodell“ statt „Open Systems Interconnection (OSI) Modell“). Das Modell wiederholte denselben Fehler bei jedem Versuch. → Der Validator nennt jetzt den ähnlichsten Satz aus den Unterlagen; damit klappte meist der 2. Versuch.
- **Erfundenes „Zitat“** wie „The text does not mention …“ bei `supported`. → Eigene Regel im Prompt; seitdem nicht mehr aufgetreten.
- **`partially_supported` wird selten erkannt.** Das Modell wählt meist `supported` oder `not_supported`. Das ist kein Formatfehler, sondern eine Schwäche des kleinen Modells; die Messung über alle Fälle macht SCRUM-65.

### Testdaten

Testunterlagen, Beispielfragen und erwartete Ergebnisse liegen in `backend/tests/fixtures/fact_check/` (SCRUM-66, Aufbau siehe `README.md` dort). Der Test `backend/tests/unit/validators/test_fact_check_fixtures.py` prüft, dass alle erwarteten Zitate wörtlich in der `.txt` und im PDF-Text vorkommen.

---

## 9. Testplan & Durchführung (SCRUM-16)

### Testplan

| Nr | Fall | Vorgehen | Erwartung |
|----|------|----------|-----------|
| T1 | PDF als Kontext | PDF hochladen, Fragen generieren, speichern, im Archiv abrufen | Jede Frage hat genau ein Ergebnis. Zitate kommen wörtlich im PDF-Text vor. Status passt zur Frage. |
| T2 | Manueller Kontext | `context_text` eingeben, sonst wie T1 | wie T1 |
| T3 | Ohne Kontext | Weder `context_text` noch Upload | Prüfung wird übersprungen (`fact_check = null`), Generierung läuft normal durch, kein Fehler. |
| T4 | Thema passt nicht zu den Unterlagen | Thema bewusst abweichend wählen (z. B. Unterlagen zu Photosynthese, Thema "Mittelalter") | Viele Fragen `not_supported`, keine Zitate bei diesen. |
| T5 | Mehr als 10 Fragen | 25 Fragen anfordern | Mehrere Batches. Am Ende hat jede Frage ein Ergebnis, keine doppelt, keine fehlt. |
| T6 | Prüfung schlägt fehl | Ollama während der Prüfung beenden (`docker stop` bzw. Prozess beenden) | Fragen werden trotzdem gespeichert, Prüfstatus `not_checked`, Auftrag bricht nicht ab. |
| T7 | Falsche Modellantwort (optional) | Falls reproduzierbar: Modell liefert erfundene Zitate | Validator lehnt ab, Modell wird erneut gefragt (Wiederholung sichtbar in `prompts`). |

### Durchführung pro Lauf

1. Fragen über die Website oder Swagger (`/docs`) generieren und speichern.
2. Ergebnis ansehen: `GET /api/jobs/{id}`, Netzwerk-Tab des Browsers oder Datenbank.
3. Im Archiv abrufen und prüfen, dass das Prüfergebnis mitgespeichert ist (SCRUM-63).
4. Zahlen notieren (siehe Auswertung unten).

#### Status zählen

```bash
curl -s http://localhost:8000/api/jobs/<JOB_ID> \
 | jq '[.. | objects | select(has("status") and has("evidence")) | .status]
       | group_by(.) | map({(.[0]): length}) | add'
```

#### Wiederholungen und Dauer (lokale DB, nicht die FH-Datenbank)

```sql
SELECT stage,
       count(*)        AS modellaufrufe,
       min(created_at) AS start,
       max(created_at) AS ende
FROM prompts
WHERE request_id = '<REQUEST_ID>'
GROUP BY stage
ORDER BY min(created_at);
```

Wiederholungen der Prüfung = Anzahl Aufrufe der Fact-Check-Stufe minus Anzahl Batches.  
Dauer = Ende minus Start über alle Stufen des Auftrags (Stufenname in der Tabelle nachsehen).

#### Zitate wörtlich prüfen

Die Prüfung aus dem Validator wiederverwenden, nicht von Hand vergleichen:

```python
from app.services.validators.fact_check_validator import normalize_text
kontext = normalize_text(open("unterlagen.txt", encoding="utf-8").read())
for z in zitate:
    print(normalize_text(z) in kontext, "|", z[:60])
```

### Ergebnisse

Durchgeführt am 01.12.2026 mit der lokalen App (Docker), Ollama `qwen3:8b`, über die echte API (Login, PDF-Upload, Auftrag, Archiv). Unterlagen aus SCRUM-66 (T1, T4–T6: `doc_datenbanken_de.pdf`, T2: Text von `doc_netzwerke_de` als manueller Kontext). „Zitate wörtlich“ wurde mit derselben Normalisierung wie im Validator nachgeprüft.

| Fall | Modell | Fragen | supported | partially_supported | not_supported | not_checked | Zitate wörtlich | Wiederholungen | Dauer |
|------|--------|--------|-----------|---------------------|---------------|-------------|-----------------|----------------|-------|
| T1 | Ollama qwen3:8b | 5 | 4 | 0 | 0 | 1 | 4/4 | 2 | 46 s |
| T1 | OpenAI | – | – | – | – | – | – | – | nicht getestet (kein Key) |
| T2 | Ollama qwen3:8b | 5 | 3 | 0 | 0 | 2 | 3/3 | 2 | 36 s |
| T3 | Ollama qwen3:8b | 3 | – | – | – | – | – | keine Prüfung, `fact_check = null` | 56 s |
| T4 | Ollama qwen3:8b | 5 | 5 | 0 | 0 | 0 | 6/6 | 2 | 44 s |
| T5 | Ollama qwen3:8b | 12 (2 Batches) | 12 | 0 | 0 | 0 | 15/15 | 2 | 197 s |
| T6 | Ollama qwen3:8b | 3 | 0 | 0 | 0 | 3 | – | 0 | 14 s |

- **T3:** Fortschritt 33/66/100, keine FACT_CHECK-Aufrufe, Auftrag normal abgeschlossen.
- **T4:** Die Generierung hat trotz des Themas „Das Mittelalter in Europa“ Fragen zu Datenbanken erzeugt, also zum Inhalt der Unterlage. Darum sind alle Fragen belegt. Das ist ein Verhalten der Stufe CONTENT, nicht des Fact-Checkings; der Fall „viele `not_supported`“ lässt sich so nicht nachstellen.
- **T5:** Jeder Batch hat nur seine eigenen Fragen geprüft. Batch 1 ist einmal vor der Prüfung gescheitert (ungültige Antwort in CONTENT) und wurde vom Batch Runner wiederholt.
- **T6:** Ollama wurde direkt nach IMPROVE beendet. Alle Fragen `not_checked`, Auftrag trotzdem abgeschlossen, Fragen gespeichert.
- **Archiv (SCRUM-63):** Fragen aus T1 übernommen, im Archiv steht dasselbe `fact_check`. Nach Bearbeiten einer Frage im Archiv bekommt nur diese `not_checked` mit der Notiz „Frage wurde manuell nachbearbeitet. Bitte erneut prüfen.“; die anderen behalten ihr Ergebnis.

### Stichprobe von Hand (mit erwarteten Ergebnissen aus SCRUM-66)

Die echte Stufe (Vorlage aus der Datenbank, Validator, Wiederholungen) mit den 18 Testfragen aus SCRUM-66 und dem PDF-Text als Unterlage. Abweichungen:

| Frage | Erwartet | KI-Ergebnis | Stimmt? | Bemerkung |
|-------|----------|-------------|---------|-----------|
| datenbanken: Wofür steht ACID? | partially_supported | not_supported | nein | |
| netzwerke: Protokolle beim dynamischen Routing | partially_supported | supported | nein | |
| operating_systems: Notwendige Bedingungen für Deadlock | partially_supported | supported | nein | |
| operating_systems: Wofür steht TLB? | partially_supported | supported | nein | |
| alle übrigen 14 Fragen | | | ja | alle 3 `not_supported` richtig erkannt |

Trefferquote: 14 von 18 Fragen stimmen mit der Erwartung überein. Alle Abweichungen betreffen `partially_supported`, das das kleine Modell kaum erkennt.

### Gefundene Fehler

| Nr | Beschreibung | Schritte zum Nachstellen | Ticket | Nach Behebung erneut geprüft |
|----|--------------|--------------------------|--------|------------------------------|
| 1 | Die Meldung „Quellenbelege werden geprüft“ war nie zu sehen: Sie wurde erst nach der Prüfung gesendet, direkt danach war der Auftrag fertig. Während der Prüfung stand „Fragen werden optimiert“. | Fragen mit Unterlagen generieren und `GET /api/jobs/{id}` laufend abfragen | SCRUM-15 | ja, 01.12.2026: Meldung erscheint jetzt bei 75 % während der Prüfung |

### Einschränkungen

- Anzeige im Frontend erfolgt erst in Sprint 4 (SCRUM-17).
- Kleine lokale Modelle erfinden öfter Zitate; der Backend-Validator fängt dies jedoch zuverlässig ab.

---

## 10. Einbau in die Fragengenerierung (SCRUM-15)

### Code

| Datei | Inhalt |
|---|---|
| `backend/app/services/generation/fact_check_service.py` | Neue Stufe. `generate_valid_fact_check` führt die Vorlage `FACT_CHECK` aus, liest das JSON und prüft es mit `validate_fact_check` (bis zu 3 Versuche, Fehler als `previous_error`). `apply_fact_check` hängt das Ergebnis an jede Frage und fängt jeden Fehler ab (gültige Einzelergebnisse bleiben, sonst `not_checked`, Eintrag im Log). |
| `backend/app/services/generation/orchestrator.py` | Ruft die Stufe nach IMPROVE auf, nur wenn `context_text` oder `upload_context` Text enthält. Fortschritt mit Unterlagen 25/50/75/100, ohne wie bisher 33/66/100. |
| `backend/app/services/validators/fact_check_validator.py` | Meldet jetzt alle falschen Zitate auf einmal (siehe 7.2). |

`batch_runner.py` und `job_runner.py` mussten nicht geändert werden: Jeder Batch ruft den Orchestrator auf und prüft dabei nur seine eigenen Fragen, mit dem gewählten Anbieter (OpenAI oder Ollama). Abbrechen funktioniert wie bisher über die Fortschrittsmeldung.

### Details

- **Was das Modell sieht:** pro Frage `id`, `type`, `difficulty`, `stem`, `choices`, `correct_index`/`correct_indices`, `answer`, `rationale`. Fehlt eine `id` oder kommt sie doppelt vor, bekommen die Fragen die Nummern `"1"`, `"2"`, … als `id`, damit jedes Ergebnis eindeutig zugeordnet werden kann.
- **Gespeichert** wird wie bisher die IMPROVE-Fassung (Stufe `IMPROVE` in `generated_questions`), jetzt mit `fact_check` (Speicherung aus SCRUM-63). Die Fragen selbst ändert die Prüfung nicht.
- **`not_checked`** gibt es für eine Frage, wenn sie in keinem der 3 Versuche ein gültiges Einzelergebnis hatte (die anderen Fragen behalten ihres), und für alle Fragen, wenn der Anbieter nicht erreichbar ist (keine Wiederholung) oder die Vorlage `FACT_CHECK` in der Datenbank fehlt (Migration 003 nicht eingespielt). Der Auftrag läuft in allen Fällen durch.
- **Eigene Prompts** aus dem Prompt-Editor gibt es für `FACT_CHECK` noch nicht; es wird immer die Vorlage aus der Datenbank verwendet.

### Tests

- `backend/tests/unit/generation/test_fact_check_stage.py`: Service und Orchestrator mit dem Fake-LLM (mit Kontext, nur Upload, ohne Kontext, erfundenes Zitat mit Wiederholung, drei Fehlversuche (gültige Einzelergebnisse bleiben, Rest `not_checked`), Anbieterfehler, fehlende Vorlage, Reihenfolge der Ergebnisse, Ersatz-ids, Fortschritt, Abbrechen, Anbieterwahl, die erwarteten Ergebnisse aus SCRUM-66).
- `backend/tests/integration/test_fact_check_generation_flow.py`: Ende zu Ende über `POST /api/generate`, echten Job Runner und PostgreSQL bis ins Archiv; zusätzlich ohne Vorlage, ohne Kontext, mit einer richtig und einer falsch belegten Frage, und mit zwei Batches (12 Fragen).
- Gesamte Suite: 691 Tests bestanden (01.12.2026).

### Live-Test mit Ollama (01.12.2026)

Ganzer Ablauf (alle vier Stufen) mit `qwen3:8b`, echten Vorlagen aus der lokalen Datenbank und dem PDF-Text der drei Unterlagen aus SCRUM-66 als `upload_context`, je 5 Fragen gemischter Typen.

**Erster Lauf (Validator meldet nur das erste falsche Zitat):** 0 von 3 Aufträgen mit gültigem Prüfergebnis, alle 12 Fragen `not_checked`. In den Logs sieht man, dass das Modell bei jedem Versuch einen anderen Fehler machte.

**Zweiter Lauf (Validator meldet alle falschen Zitate):**

| Unterlage | Ergebnis | Einzeln gültige Ergebnisse je Versuch |
|---|---|---|
| Netzwerke (de) | gültig im 2. Versuch: 4× supported, 1× not_supported | 4/5, 5/5 |
| Operating Systems (en) | gültig im 1. Versuch: 5× supported | 5/5 |
| Datenbanken (de) | nach 3 Versuchen `not_checked` | 2/5, 4/5, 3/5 |

Die Zitate der gültigen Läufe wurden von Hand angesehen und passen zur jeweiligen Frage.

**Was auffiel:**

- **Eine falsche Frage machte den ganzen Batch ungültig.** Bei Datenbanken formulierte das Modell einzelne Sätze um („Indizes sind Datenstrukturen …“ statt „Ein Index ist eine Datenstruktur …“) oder erfand ein Zitat für ACID, das in der Unterlage nicht vorkommt. Dadurch verloren auch die richtig belegten Fragen ihren Beleg.
- **Darum werden jetzt gültige Einzelergebnisse behalten** (Abschnitt 5). Die drei echten Ollama-Antworten des Datenbanken-Laufs wurden danach noch einmal durch die neue Logik geschickt: Statt 5× `not_checked` ergeben sie 4× `supported` und 1× `not_supported` (ACID). Jede Frage war in mindestens einem Versuch richtig belegt.
- **Überschriften im Zitat.** Beim PDF-Text steht die Überschrift ohne Satzzeichen vor dem ersten Satz („Indizes Ein Index ist …“). Das Modell übernimmt sie manchmal ins Zitat. Das ist wörtlich richtig und wird angenommen, sieht aber etwas unschön aus.
- **`note` bleibt oft leer.** Das Modell liefert meist `""`. Das ist erlaubt, aber für Lehrende wenig hilfreich.
- **CONTENT liefert gelegentlich ungültiges JSON**, schon vor der Prüfung. Das fängt die Wiederholung im Batch Runner ab und hat mit dem Fact-Checking nichts zu tun.
- OpenAI wurde nicht getestet (kein Key vorhanden).
