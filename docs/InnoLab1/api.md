# API-Referenz – AILV Project

Alle Endpunkte – außer `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/forgot-password`, `POST /api/auth/reset-password` und `GET /health` – erfordern einen gültigen JWT als Bearer-Token im `Authorization`-Header.

Eine interaktive Version dieser Dokumentation steht zur Laufzeit unter http://localhost:8000/docs (Swagger UI) zur Verfügung.

---

## Authentifizierung

### POST /api/auth/register

Legt einen neuen User an.

**Request Body:**
```json
{
  "username": "string",
  "email": "user@example.com",
  "password": "string"
}
```

**Response:**
```json
{
  "id": "uuid",
  "username": "string",
  "email": "user@example.com"
}
```

### POST /api/auth/login

Gibt bei gültigen Credentials einen JWT zurück.

**Request Body:**
```json
{
  "username": "string",
  "password": "string"
}
```

**Response:**
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer"
}
```

### PUT /api/auth/password

Ändert das Passwort des eingeloggten Users. Neues Passwort muss mindestens 8 Zeichen haben.

**Request Body:**
```json
{
  "current_password": "string",
  "new_password": "string"
}
```

### POST /api/auth/forgot-password

Sendet eine Reset-Mail an die angegebene Adresse. Gibt immer `200 OK` zurück – unabhängig davon, ob die E-Mail existiert.

**Request Body:**
```json
{
  "email": "user@example.com"
}
```

### POST /api/auth/reset-password

Setzt das Passwort mit einem gültigen Einmal-Token zurück. Neues Passwort muss mindestens 8 Zeichen haben.

**Request Body:**
```json
{
  "token": "string",
  "new_password": "string"
}
```

---

## Fragegenerierung

### POST /api/generate

Startet die 3-Stage-Pipeline zur Fragegenerierung.

**Request Body:**

| Feld | Typ | Pflicht | Beschreibung |
|------|-----|---------|--------------|
| `topic` | `string` | ja | Thema oder Kapitel (min. 3 Zeichen) |
| `language` | `"de"` \| `"en"` | nein | Sprache (Standard: `"de"`) |
| `count` | `integer` | nein | Anzahl der Fragen, 1–50 (Standard: `10`) |
| `types` | `array<string>` | nein | `"MCQ"`, `"SHORT_ANSWER"`, `"TRUE_FALSE"` (Standard: `["MCQ"]`) |
| `difficulty_distribution` | `object` | nein | Prozentuale Aufteilung, Summe = 100 (Standard: `{"easy": 50, "medium": 30, "hard": 20}`) |
| `context_text` | `string` | nein | Freitext als zusätzlicher Kontext |
| `upload_context` | `string` | nein | Aus PDF extrahierter Text |
| `course_ids` | `array<uuid>` | nein | Eigene Lehrveranstaltungen für diesen Auftrag (Standard: `[]` = keine LV / allgemein). Siehe [LV-Auswahl beim Generieren und Speichern](#lv-auswahl-beim-generieren-und-speichern-course_ids) |

**Response:** `GenerateResponse`
```json
{
  "accepted": true,
  "request_id": "uuid",
  "topic": "string",
  "language": "de",
  "count": 10,
  "questions": [
    {
      "id": "uuid",
      "question": "string",
      "type": "MCQ",
      "difficulty": "medium",
      "choices": ["A", "B", "C", "D"],
      "correct_index": 1,
      "answer": null,
      "rationale": "string",
      "course_ids": [],
      "fact_check": {
        "status": "supported",
        "evidence": ["Wörtliches Zitat aus den Unterlagen."],
        "note": "Kurze Begründung in einem Satz."
      }
    }
  ],
  "note": "string"
}
```

### Prüfergebnisse / Fact-Checking (`fact_check`, SCRUM-63)

Jede Frage im Ergebnis eines Generierungsjobs (`GET /api/jobs/{id}` unter `result_data.questions`) und im Archiv (`GET /api/archive/{request_id}/questions` sowie Antwort von `PUT /api/archive/{request_id}/questions`) enthält das optionale Feld `fact_check`:

```json
{
  "status": "supported | partially_supported | not_supported | not_checked",
  "evidence": ["Wörtliches Zitat aus den Unterlagen"],
  "note": "Kurze Begründung in einem Satz"
}
```

| Fall | Wert von `fact_check` |
|------|-----------------------|
| Generierung mit Kontext (`context_text` oder `upload_context`) | Prüfergebnis mit `status`, `evidence` und `note` |
| Generierung ohne Kontext (oder ältere Bestandsfragen) | `null` |
| `POST /api/finalize` ohne inhaltliche Änderung | Prüfergebnis wird 1:1 vom Entwurf ins Archiv übernommen |
| Inhaltliche Bearbeitung vor `POST /api/finalize` oder per `PUT /api/archive/{request_id}/questions` (Änderung an `stem`/`question`, `choices`, `correct_index`, `correct_indices`, `answer` oder `rationale`) bei bereits geprüfter Frage | Automatisch zurückgesetzt auf `{"status": "not_checked", "evidence": [], "note": "Frage wurde manuell nachbearbeitet. Bitte erneut prüfen."}` |
| Änderung nur an `difficulty` oder unveränderte Frage | Bestehendes Prüfergebnis bleibt unverändert erhalten |
| Bearbeitung einer ungeprüften Frage (`fact_check = null`) | Bleibt `null` |

Exporte (PDF, Moodle) ignorieren `fact_check` und bleiben unverändert. Details zu Ablauf und Validierung stehen in `docs/InnoLab1/fact-checking.md`.

### POST /api/finalize

Verschiebt generierte Fragen aus dem temporären Speicher ins Archiv. Die Fragen können vor der Finalisierung noch bearbeitet werden – alle Felder im `questions`-Array sind optional und überschreiben den generierten Wert.

**Request Body:**
```json
{
  "request_id": "uuid",
  "questions": [
    {
      "generated_question_id": "uuid",
      "type": "MCQ",
      "difficulty": "medium",
      "stem": "Fragetext",
      "choices": ["A", "B", "C", "D"],
      "correct_index": 1,
      "answer": null,
      "rationale": "Begründung"
    }
  ],
  "course_ids": ["uuid"]
}
```

`course_ids` ist optional (Standard: `[]`). Ohne das Feld funktioniert der Aufruf wie bisher.

**Response:**
```json
{
  "success": true,
  "request_id": "uuid",
  "finalized_count": 10,
  "message": "Questions finalized successfully"
}
```

### LV-Auswahl beim Generieren und Speichern (`course_ids`)

Fragen können schon beim Generieren eigenen Lehrveranstaltungen zugeordnet werden (SCRUM-43). Die Zuordnungen entstehen erst beim Speichern, weil erst dort die endgültigen Fragen angelegt werden.

1. `POST /api/generate` mit `course_ids` senden. Das Backend prüft vor dem Jobstart, dass alle LVs dem angemeldeten Nutzer gehören, und speichert die Auswahl mit den Job-Eingaben. Die LVs werden nicht in die KI-Prompts eingebaut.
2. `POST /api/finalize` mit **derselben** Auswahl als `course_ids` senden. Das Backend prüft die LVs erneut und legt die Zuordnungen in derselben Transaktion wie die Fragen an. Jede gespeicherte Frage erhält alle angegebenen LVs.

| Fall | Antwort |
|------|---------|
| Feld fehlt oder `[]` | gültig; die Fragen bleiben allgemein (ohne LV) |
| Doppelte IDs | werden ignoriert |
| Unbekannte, gelöschte oder fremde LV | `404 Not Found` mit `"Course not found"`. Bei `/api/generate` wird kein Job gestartet. Bei `/api/finalize` wird nichts gespeichert, auch keine Fragen; die Entwürfe bleiben erhalten und können erneut gespeichert werden |
| `null` oder ungültige UUID | `422 Unprocessable Entity` |

Nachträglich ändern lassen sich die Zuordnungen über `PUT /api/archive/questions/{question_id}/courses`.

---

## Fragen-Archiv

| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| `GET`    | `/api/archive/topics` | Eigene finalisierte Themen (optional `?q=Suchbegriff`, `?course_id=...`, `?unassigned=true`) |
| `GET`    | `/api/archive/{request_id}/questions` | Alle Fragen eines Themas (optional `?course_id=...`, `?unassigned=true`) |
| `PUT`    | `/api/archive/{request_id}/questions` | Fragen eines Themas aktualisieren |
| `DELETE` | `/api/archive/{request_id}` | Themen-Eintrag löschen |
| `PUT` / `PATCH` | `/api/archive/questions/{question_id}/courses` | Vollständige LV-Zuordnung einer Frage setzen oder entfernen |

---

## Lehrveranstaltungen (LV)

> **Status:** Umgesetzt in SCRUM-30 (Modell: SCRUM-6 / Migration: SCRUM-7, Variante B: keine bis mehrere LVs pro Frage, Fragen ohne LV erlaubt, LV mit Bezeichnung).

Alle Endpunkte erfordern einen JWT als Bearer-Token. Es sind ausschließlich **eigene** LVs und **eigene** Fragen erreichbar. Fremde oder unbekannte IDs werden einheitlich mit `404` beantwortet, um ID-Enumeration zu verhindern. Fehlerantworten haben die Form `{"detail": "..."}`.

### Felder

| Feld | Typ | Beschreibung |
|------|-----|--------------|
| `id` | `uuid` | ID der LV |
| `name` | `string` | Bezeichnung, 1–255 Zeichen nach dem Trimmen, eindeutig pro User (ohne Beachtung von Groß-/Kleinschreibung) |
| `created_at` | `datetime` | Zeitstempel der Erstellung |
| `question_count` | `integer` | Anzahl zugeordneter Fragen (in der LV-Listen-/Detailantwort) |
| `deck_count` | `integer` | Anzahl zugeordneter Foliendecks (in der LV-Listen-/Detailantwort, SCRUM-85) |
| `course_ids` | `array<uuid>` | LV-IDs einer Frage bzw. eines Foliendecks (Antwortfeld im Fragen- und im Folienarchiv) |

### LVs verwalten

| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| `GET`    | `/api/courses` | Eigene LVs auflisten inkl. `question_count` |
| `POST`   | `/api/courses` | Neue LV anlegen |
| `GET`    | `/api/courses/{course_id}` | Einzelne LV anzeigen |
| `PUT` / `PATCH` | `/api/courses/{course_id}` | LV umbenennen |
| `DELETE` | `/api/courses/{course_id}` | LV löschen (entfernt nur die Zuordnungen in `question_courses` und `slide_deck_courses`, keine Fragen und keine Decks) |

#### Beispiel 1: LV anlegen
```http
POST /api/courses
Authorization: Bearer eyJ...
Content-Type: application/json

{
  "name": "Mathematik 1"
}
```
**Response `201 Created`:**
```json
{
  "id": "3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41",
  "name": "Mathematik 1",
  "created_at": "2026-11-01T10:00:00Z",
  "question_count": 0
}
```

#### Beispiel 2: LVs auflisten
```http
GET /api/courses
Authorization: Bearer eyJ...
```
**Response `200 OK`:**
```json
[
  {
    "id": "3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41",
    "name": "Mathematik 1",
    "created_at": "2026-11-01T10:00:00Z",
    "question_count": 2
  }
]
```

#### Beispiel 2b: Einzelne LV anzeigen
```http
GET /api/courses/3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41
Authorization: Bearer eyJ...
```
**Response `200 OK`:**
```json
{
  "id": "3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41",
  "name": "Mathematik 1",
  "created_at": "2026-11-01T10:00:00Z",
  "question_count": 2
}
```

#### Beispiel 3: LV umbenennen
```http
PATCH /api/courses/3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41
Authorization: Bearer eyJ...
Content-Type: application/json

{
  "name": "Höhere Mathematik 1"
}
```
*(Auch via `PUT /api/courses/3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41` möglich)*

**Response `200 OK`:**
```json
{
  "id": "3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41",
  "name": "Höhere Mathematik 1",
  "created_at": "2026-11-01T10:00:00Z",
  "question_count": 2
}
```

#### Beispiel 4: LV löschen
```http
DELETE /api/courses/3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41
Authorization: Bearer eyJ...
```
**Response `200 OK`:**
```json
{
  "success": true,
  "course_id": "3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41",
  "removed_assignments": 2,
  "removed_deck_assignments": 1
}
```
`removed_assignments` zählt die entfernten Zuordnungen zu Fragen, `removed_deck_assignments` die zu Foliendecks.

---

### Fragen einer LV zuordnen & Zuordnung entfernen

`PUT /api/archive/questions/{question_id}/courses` (oder `PATCH`) setzt die **vollständige** Menge der LVs einer Frage (idempotent).
Eine leere Liste entfernt alle Zuordnungen; die Frage bleibt dabei vollständig bestehen.

#### Beispiel 1: Frage einer oder mehreren LVs zuordnen
```http
PUT /api/archive/questions/9a1c7e20-5b3d-4f88-a2c4-7e6d0b1f3a55/courses
Authorization: Bearer eyJ...
Content-Type: application/json

{
  "course_ids": [
    "3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41",
    "c84d1a77-92be-4e0f-b3a6-5f1e2d9c8b10"
  ]
}
```
**Response `200 OK`:**
```json
{
  "question_id": "9a1c7e20-5b3d-4f88-a2c4-7e6d0b1f3a55",
  "course_ids": [
    "3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41",
    "c84d1a77-92be-4e0f-b3a6-5f1e2d9c8b10"
  ]
}
```

#### Beispiel 2: Zuordnung entfernen (Frage wieder ohne LV)
```http
PUT /api/archive/questions/9a1c7e20-5b3d-4f88-a2c4-7e6d0b1f3a55/courses
Authorization: Bearer eyJ...
Content-Type: application/json

{
  "course_ids": []
}
```
**Response `200 OK`:**
```json
{
  "question_id": "9a1c7e20-5b3d-4f88-a2c4-7e6d0b1f3a55",
  "course_ids": []
}
```

---

### Archiv filtern

`GET /api/archive/topics` und `GET /api/archive/{request_id}/questions` erhalten optionale Query-Parameter:

| Parameter | Typ | Bedeutung |
|-----------|-----|-----------|
| `course_id` | `uuid`, mehrfach erlaubt | nur Fragen, die **mindestens einer** der angegebenen LVs zugeordnet sind (ODER-Verknüpfung) |
| `unassigned` | `boolean` (Standard `false`) | nur Fragen **ohne** LV |

Beide lassen sich weiterhin mit `q` kombinieren (UND-Verknüpfung).
- Bei `GET /api/archive/topics` werden nur Themen mit mindestens einer passenden Frage geliefert. `question_count` zählt dann nur die passenden Fragen dieses Themas.
- Bei `GET /api/archive/{request_id}/questions` enthält jede Frage in der Antwortliste das Feld `course_ids: [...]`. Wenn für das Thema keine Fragen auf den Filter zutreffen, wird `200 OK` mit einer leeren Fragenliste `{"questions": []}` zurückgegeben.

#### Beispiel 1: Themen nach einer LV filtern
```http
GET /api/archive/topics?course_id=3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41
Authorization: Bearer eyJ...
```
**Response `200 OK`:**
```json
{
  "topics": [
    {
      "request_id": "7b1f3a55-5b3d-4f88-a2c4-9a1c7e202e41",
      "topic": "Lineare Algebra",
      "language": "de",
      "question_count": 2,
      "types": ["SCQ"],
      "created_at": "2026-11-01T10:15:00Z",
      "finalized_at": "2026-11-01T10:16:00Z"
    }
  ]
}
```

#### Beispiel 2: Themen nach Fragen ohne LV filtern
```http
GET /api/archive/topics?unassigned=true
Authorization: Bearer eyJ...
```

#### Beispiel 3: Fragen eines Themas nach LV filtern
```http
GET /api/archive/7b1f3a55-5b3d-4f88-a2c4-9a1c7e202e41/questions?course_id=3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41
Authorization: Bearer eyJ...
```
**Response `200 OK`:**
```json
{
  "request_id": "7b1f3a55-5b3d-4f88-a2c4-9a1c7e202e41",
  "topic": "Lineare Algebra",
  "language": "de",
  "questions": [
    {
      "id": "9a1c7e20-5b3d-4f88-a2c4-7e6d0b1f3a55",
      "question": "Was ist der Rang einer Matrix?",
      "type": "SCQ",
      "difficulty": "medium",
      "choices": ["Dimension des Spaltenraums", "Spur der Matrix", "Determinante", "Anzahl der Zeilen"],
      "correct_index": 0,
      "correct_indices": null,
      "answer": null,
      "rationale": "Der Rang entspricht der Dimension des von den Spaltenvektoren aufgespannten Vektorraums.",
      "course_ids": ["3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41"],
      "fact_check": null
    }
  ]
}
```

#### Beispiel 4: Fragen eines Themas nach Fragen ohne LV filtern
```http
GET /api/archive/7b1f3a55-5b3d-4f88-a2c4-9a1c7e202e41/questions?unassigned=true
Authorization: Bearer eyJ...
```
**Response `200 OK`:**
```json
{
  "request_id": "7b1f3a55-5b3d-4f88-a2c4-9a1c7e202e41",
  "topic": "Lineare Algebra",
  "language": "de",
  "questions": [
    {
      "id": "4e7a1c20-1b2c-3d4e-5f6a-7b8c9d0e1f2a",
      "question": "Was ist eine Basis eines Vektorraums?",
      "type": "SHORT_ANSWER",
      "difficulty": "hard",
      "choices": null,
      "correct_index": null,
      "correct_indices": null,
      "answer": "Ein linear unabhängiges Erzeugendensystem.",
      "rationale": "Jeder Vektor lässt sich eindeutig als Linearkombination der Basisvektoren darstellen.",
      "course_ids": []
    }
  ]
}
```

#### Beispiel 5: Fragen eines Themas ungefiltert (Standard / Rückwärtskompatibilität)
```http
GET /api/archive/7b1f3a55-5b3d-4f88-a2c4-9a1c7e202e41/questions
Authorization: Bearer eyJ...
```
**Response `200 OK`:**
```json
{
  "request_id": "7b1f3a55-5b3d-4f88-a2c4-9a1c7e202e41",
  "topic": "Lineare Algebra",
  "language": "de",
  "questions": [
    {
      "id": "9a1c7e20-5b3d-4f88-a2c4-7e6d0b1f3a55",
      "question": "Was ist der Rang einer Matrix?",
      "type": "SCQ",
      "difficulty": "medium",
      "choices": ["Dimension des Spaltenraums", "Spur der Matrix", "Determinante", "Anzahl der Zeilen"],
      "correct_index": 0,
      "correct_indices": null,
      "answer": null,
      "rationale": "Der Rang entspricht der Dimension des von den Spaltenvektoren aufgespannten Vektorraums.",
      "course_ids": ["3f2b8c1e-0a6d-4c52-9f0e-1d7a5b9c2e41"]
    },
    {
      "id": "4e7a1c20-1b2c-3d4e-5f6a-7b8c9d0e1f2a",
      "question": "Was ist eine Basis eines Vektorraums?",
      "type": "SHORT_ANSWER",
      "difficulty": "hard",
      "choices": null,
      "correct_index": null,
      "correct_indices": null,
      "answer": "Ein linear unabhängiges Erzeugendensystem.",
      "rationale": "Jeder Vektor lässt sich eindeutig als Linearkombination der Basisvektoren darstellen.",
      "course_ids": []
    }
  ]
}
```

#### Beispiel 6: Filter ohne Treffer (leere Fragenliste)
```http
GET /api/archive/7b1f3a55-5b3d-4f88-a2c4-9a1c7e202e41/questions?course_id=c84d1a77-92be-4e0f-b3a6-5f1e2d9c8b10
Authorization: Bearer eyJ...
```
**Response `200 OK`:**
```json
{
  "request_id": "7b1f3a55-5b3d-4f88-a2c4-9a1c7e202e41",
  "topic": "Lineare Algebra",
  "language": "de",
  "questions": []
}
```
*(Hinweis für Frontend: Gibt bei gültiger, aber nicht zutreffender LV `200 OK` mit leerem `questions`-Array zurück, kein 404).*

---

### Verhalten bei Sonderfällen

| Fall | Antwort |
|------|---------|
| `name` leer oder nur Leerzeichen | `422 Unprocessable Entity` |
| `name` länger als 255 Zeichen | `422 Unprocessable Entity` |
| LV-Name existiert für diesen User bereits (auch in anderer Schreibweise) | `409 Conflict` |
| `course_id` unbekannt oder gehört anderem User | `404 Not Found` (einheitliche Antwort, keine Preisgabe fremder IDs) |
| `question_id` unbekannt oder fremd | `404 Not Found` |
| `course_ids` enthält eine unbekannte oder fremde ID | `404 Not Found` für den **gesamten** Aufruf; es wird atomar nichts geändert |
| `course_ids` enthält Duplikate | werden ignoriert (Menge) |
| `course_ids` leer | gültig, entfernt alle Zuordnungen |
| Ungültige UUID | `422 Unprocessable Entity` |
| `course_id` und `unassigned=true` gleichzeitig | `422 Unprocessable Entity` (widersprüchlich) |
| Filter mit unbekannter/fremder `course_id` | `404 Not Found` |
| LV existiert, aber keine passende Frage im Filter | `200 OK` mit leerer Liste |
| Kein JWT | `401 Unauthorized` |

#### Typische Fehlerantworten für die Frontend-Arbeit:

- **404 Not Found** (fremde oder unbekannte `course_id` oder `question_id`):
  ```json
  {
    "detail": "Course not found"
  }
  ```
- **403 Forbidden** (Zugriffsversuch auf fremden Archiv-Request):
  ```json
  {
    "detail": "Not allowed to access this resource"
  }
  ```
- **409 Conflict** (LV-Name für diesen Benutzer bereits vergeben):
  ```json
  {
    "detail": "A course with this name already exists"
  }
  ```
- **422 Unprocessable Entity** (widersprüchliche Parameter `course_id` und `unassigned=true` gleichzeitig):
  ```json
  {
    "detail": "Parameters 'course_id' and 'unassigned' cannot be used together."
  }
  ```
- **422 Unprocessable Entity** (leerer oder ungültiger LV-Name):
  ```json
  {
    "detail": [
      {
        "loc": ["body", "name"],
        "msg": "Course name cannot be empty",
        "type": "value_error"
      }
    ]
  }
  ```

---

## Foliengenerierung

### POST /api/slides/generate

Startet die 3-Stage-Pipeline zur Foliengenerierung.

**Request Body:**

| Feld | Typ | Pflicht | Beschreibung |
|------|-----|---------|--------------|
| `topic` | `string` | ja | Thema der Präsentation |
| `language` | `"de"` \| `"en"` | nein | Sprache (Standard: `"de"`) |
| `slide_count` | `integer` | ja | Anzahl der gewünschten Folien |
| `context_text` | `string` | nein | Freitext als zusätzlicher Kontext |
| `upload_context` | `string` | nein | Aus PDF extrahierter Text |
| `provider` | `"openai"` \| `"ollama"` | nein | KI-Anbieter (Standard: `"openai"`). Seit SCRUM-70 wie bei `POST /api/generate` |
| `model` | `string` | nein | Modell des Anbieters. Ohne Angabe nimmt der Server das erste freigegebene Modell (OpenAI: `OPENAI_MODEL_NAME`, Ollama: erster Eintrag in `OLLAMA_MODELS`) |

**KI-Auswahl (SCRUM-70):**

- Welche Anbieter und Modelle freigegeben sind, liefert `GET /api/generation/models`. Es gelten dieselben Regeln wie bei den Fragen.
- Die Auswahl wird vor dem Jobstart geprüft. Ein nicht freigegebener Anbieter, ein nicht freigegebenes Modell oder Ollama bei `OLLAMA_ENABLED=false` ergibt HTTP 422, und es startet kein Job:
  `{"detail": "Dieses Modell ist auf diesem Server nicht freigegeben."}` bzw. `"Dieser KI-Anbieter ist auf diesem Server nicht freigegeben."`
- Die geprüfte Auswahl wird mit dem Job gespeichert. Alle drei Stufen (Gliederung, Inhalt, Verbesserung) und alle Batches verwenden denselben Anbieter.
- Anfragen ohne `provider` und `model` laufen unverändert über OpenAI.

```json
{
  "topic": "Grundlagen relationaler Datenbanken",
  "slide_count": 10,
  "language": "de",
  "provider": "ollama",
  "model": "qwen3:8b"
}
```

**Response:** `SlidesGenerateResponse`
```json
{
  "status": "ok",
  "request_id": "uuid",
  "slides": [
    {
      "position": 1,
      "slide_type": "title",
      "title": "string",
      "bullets": []
    }
  ]
}
```

### POST /api/slides/finalize

Speichert den generierten Foliensatz als Deck im Archiv. Der Name muss mindestens 3 Zeichen lang sein. Optional lässt sich das Deck eigenen Lehrveranstaltungen zuordnen (`course_ids`, gleiche Regeln wie bei den Fragen).

**Request Body:**
```json
{
  "request_id": "uuid",
  "name": "Mein Foliensatz",
  "course_ids": ["uuid-lv-1", "uuid-lv-2"]
}
```

- `course_ids` ist optional; fehlt das Feld oder ist die Liste leer, wird das Deck keiner LV zugeordnet (wie bisher). Doppelte IDs werden entfernt.
- Unbekannte, gelöschte oder fremde LV: `404 {"detail": "Course not found"}`. Dann wird **nichts** gespeichert; die generierten Folien bleiben erhalten und das Speichern kann wiederholt werden.

**Response:**
```json
{
  "deck_id": "uuid",
  "saved_slides_count": 12,
  "course_ids": ["uuid-lv-1", "uuid-lv-2"]
}
```

---

## Folien-Archiv

| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| `GET`    | `/api/slides/archive` | Eigene Decks, jeweils mit `course_ids`; optional gefiltert nach LV |
| `GET`    | `/api/slides/archive/{deck_id}` | Deck-Detail mit allen Folien und `course_ids` |
| `PUT`    | `/api/slides/archive/{deck_id}` | Deck und Folien bearbeiten (die LV-Zuordnung bleibt) |
| `PUT` / `PATCH` | `/api/slides/archive/{deck_id}/courses` | LV-Zuordnung des Decks ersetzen (SCRUM-85) |
| `DELETE` | `/api/slides/archive/{deck_id}` | Deck löschen (seine LV-Zuordnungen verschwinden, die LVs bleiben) |

### Foliendecks Lehrveranstaltungen zuordnen (SCRUM-85)

Gleiche Regeln wie bei den Fragen: keine, eine oder mehrere eigene LVs pro Deck; fremde oder unbekannte LVs und Decks ergeben `404`.

**Filter in `GET /api/slides/archive`:**

| Parameter | Beschreibung |
|---|---|
| `course_id` | Nur Decks, die mindestens einer der angegebenen LVs zugeordnet sind. Mehrfach möglich: `?course_id=A&course_id=B`. Unbekannte oder fremde LV: `404`. |
| `unassigned=true` | Nur Decks ohne LV. |
| beide zusammen | `422` |

Ohne Parameter liefert der Endpunkt alle eigenen Decks wie bisher (neu ist nur das Feld `course_ids`).

**Zuordnung ändern:**
```http
PUT /api/slides/archive/{deck_id}/courses
Authorization: Bearer eyJ...
Content-Type: application/json

{ "course_ids": ["uuid-lv-1"] }
```
**Response `200 OK`:**
```json
{ "deck_id": "uuid", "course_ids": ["uuid-lv-1"] }
```
`{"course_ids": []}` entfernt alle Zuordnungen (Deck wieder ohne LV). Bei einer fremden LV bleibt die bisherige Zuordnung unverändert (`404 Course not found`); bei einem fremden Deck `404 Deck not found`.

---

## Evaluierung: Test-Sets (SCRUM-19)

Test-Sets sind Fragen mit erwarteter Antwort, mit denen Testläufe (SCRUM-73) ein Modell bewerten. Begriffe und Felder: Epic SCRUM-72. Jeder sieht und ändert nur eigene Test-Sets; fremde oder unbekannte IDs ergeben `404`.

| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| `GET`    | `/api/evaluation/test-sets` | Eigene Test-Sets mit `item_count`, neueste zuerst |
| `POST`   | `/api/evaluation/test-sets` | Leeres Test-Set anlegen (`201`) |
| `POST`   | `/api/evaluation/test-sets/import` | Test-Set samt Fragen aus JSON anlegen (`201`, Format wie SCRUM-74) |
| `GET`    | `/api/evaluation/test-sets/{id}` | Test-Set mit allen Fragen (nach `position`) |
| `PUT`    | `/api/evaluation/test-sets/{id}` | Umbenennen; `language` und `description` optional (fehlt ein Feld, bleibt es) |
| `DELETE` | `/api/evaluation/test-sets/{id}` | Löschen samt Fragen, Testläufen und Ergebnissen |
| `POST`   | `/api/evaluation/test-sets/{id}/items` | Frage am Ende anhängen (`201`) |
| `PUT`    | `/api/evaluation/items/{item_id}` | Frage, erwartete Antwort und Kontext ändern |
| `DELETE` | `/api/evaluation/items/{item_id}` | Frage löschen; die übrigen rücken nach (Positionen ohne Lücke) |

**Prüfungen (`422`):** Name nicht leer (max. 255 Zeichen), `language` nur `de` oder `en` (Standard `de`), Frage und erwartete Antwort nicht leer, `context` höchstens 5000 Zeichen, höchstens 100 Fragen pro Test-Set. Leerzeichen am Rand werden entfernt; leerer Kontext oder leere Beschreibung wird zu `null`.

**Import:**
```http
POST /api/evaluation/test-sets/import
Authorization: Bearer eyJ...
Content-Type: application/json

{
  "name": "Grundlagen KI",
  "language": "de",
  "description": "Erstes Test-Set",
  "items": [
    { "question": "Was ist Overfitting?", "expected_answer": "Das Modell lernt die Trainingsdaten zu genau.", "context": "..." },
    { "question": "Was ist ein Neuron?", "expected_answer": "Eine Recheneinheit im Netz." }
  ]
}
```
1 bis 100 Fragen. Ist eine Frage ungültig, wird nichts gespeichert. Die Antwort entspricht `GET /api/evaluation/test-sets/{id}`:
```json
{
  "id": "uuid", "name": "Grundlagen KI", "language": "de", "description": "Erstes Test-Set",
  "item_count": 2, "created_at": "...", "updated_at": "...",
  "items": [
    { "id": "uuid", "test_set_id": "uuid", "position": 1, "question": "...", "expected_answer": "...", "context": "...", "created_at": "..." }
  ]
}
```

**Löschen:** `DELETE /api/evaluation/test-sets/{id}` antwortet mit `{"success": true, "test_set_id": "uuid", "removed_items": 2, "removed_runs": 0}`.

## Evaluierung: Testläufe (SCRUM-73)

Ein Testlauf lässt ein gewähltes Modell alle Fragen eines Test-Sets beantworten, misst die Antwortzeit und bewertet jede Antwort mit einem Übereinstimmungs-Score. Der Lauf läuft als Hintergrund-Job (`job_type` = `evaluation`).

| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| `POST`   | `/api/evaluation/test-sets/{id}/runs` | Testlauf starten (`201`); Body `{"provider": "ollama", "model": "qwen3:8b"}` |
| `GET`    | `/api/evaluation/test-sets/{id}/runs` | Läufe des Test-Sets mit Kennzahlen, neueste zuerst |
| `GET`    | `/api/evaluation/runs/{run_id}` | Ein Lauf mit allen Ergebnissen (nach Position der Frage) |
| `GET`    | `/api/jobs/{job_id}` | Fortschritt: `progress`, `batch_current` von `batch_total` Fragen, `stage_label` |
| `DELETE` | `/api/jobs/{job_id}` | Abbrechen; der Lauf wird sofort `failed`, bereits gespeicherte Ergebnisse bleiben |

**Starten:** Anbieter und Modell werden wie bei Fragen und Folien geprüft (`422` bei nicht freigegebener Auswahl, bei OpenAI ohne API-Key auf dem Server und bei einem leeren Test-Set). Fremde oder unbekannte Test-Sets: `404`.

**Response `201 Created`:**
```json
{ "run_id": "uuid", "job_id": "uuid", "status": "pending", "provider": "ollama", "model": "qwen3:8b", "item_count": 16 }
```

**Ablauf pro Frage:** Prompt-Vorlage `EVAL_ANSWER` in der Sprache des Test-Sets, mit Kontext falls vorhanden. Antwort holen, Dauer messen, Score berechnen, Ergebnis sofort speichern.
- **Fehler bei einer Frage** (zum Beispiel eine Zeitüberschreitung): Die Antwort bleibt leer, die Meldung steht in `error`, und die nächste Frage wird bearbeitet.
- **Embedding-Modell nicht erreichbar:** Die Antwort wird gespeichert, `score` bleibt `null`, in `error` steht „Bewertung nicht möglich: …“. Der Lauf geht weiter.
- **Status:** Der Lauf ist `completed`, wenn alle Fragen bearbeitet sind. `failed` wird er nur bei einem Abbruch oder bei einem Fehler, der den ganzen Lauf betrifft (zum Beispiel wenn die Vorlage fehlt).

**Score:** Modellantwort und erwartete Antwort werden mit `EVALUATION_EMBEDDING_MODEL` (Standard `nomic-embed-text`, über Ollama) in Vektoren umgewandelt.
- Der Score ist die Kosinus-Ähnlichkeit (0 bis 1, auf 4 Stellen gerundet).
- `matched` ist `true` ab `EVALUATION_MATCH_THRESHOLD` (Standard 0,80).
- Es bewertet immer dasselbe lokale Modell, egal welches Modell geantwortet hat.
- Voraussetzung ist einmalig `ollama pull nomic-embed-text`.

**Grenze:** Der Score misst die Ähnlichkeit der Bedeutung, nicht die fachliche Richtigkeit. Im lokalen Versuch lagen themenfremde oder inhaltlich falsche Antworten bei 0,47–0,59. Eine Antwort mit falschen Zahlen zum richtigen Thema („64 Bit“ statt „32 Bit“) erreichte aber 0,985.

**Lauf-Detail (`GET /api/evaluation/runs/{run_id}`), gekürzt:**
```json
{
  "id": "uuid", "test_set_id": "uuid", "test_set_name": "Grundlagen Informatik (de)",
  "provider": "ollama", "model": "qwen3:8b", "status": "completed",
  "item_count": 16, "answered_count": 16, "error_count": 0, "scored_count": 16, "matched_count": 16,
  "average_score": 0.9313, "average_duration_ms": 1071,
  "match_threshold": 0.8, "embedding_model": "nomic-embed-text",
  "results": [
    { "id": "uuid", "item_id": "uuid", "position": 1, "question": "...", "expected_answer": "...",
      "answer": "...", "score": 0.9748, "matched": true, "duration_ms": 8777, "error": null }
  ]
}
```
Die Liste (`GET …/runs`) enthält dieselben Kennzahlen ohne `results`. `match_threshold` und `embedding_model` sind die Werte zum Startzeitpunkt des Laufs.

## Evaluierung: Oberfläche (SCRUM-20)

Menüpunkt „Evaluierung“ (nur angemeldet). Die Seiten nutzen die Endpunkte oben.

| Seite | Inhalt |
|-------|--------|
| `/evaluation` | Test-Sets mit Sprache und Anzahl der Fragen. Anlegen (Name, Sprache) oder JSON-Import im Format oben. Umbenennen im Dialog, Löschen mit Bestätigung (Fragen und Testläufe werden mitgelöscht). |
| `/evaluation/test-sets/{id}` | Testlauf starten (KI-Auswahl wie bei Fragen und Folien), Fortschritt „x von N Fragen“, Abbrechen mit Bestätigung. Darunter die bisherigen Testläufe und die Testfragen (anlegen, bearbeiten, löschen; höchstens 100). |
| `/evaluation/runs/{run_id}` | Zusammenfassung (Übereinstimmend, Ø Score mit Schwellwert, Ø Antwortzeit, Beantwortet), Hinweis zur Grenze des Scores, Ergebnisse pro Frage mit Filter „Nicht übereinstimmend“. Fehlende Antworten oder Scores werden mit Grund angezeigt. Ein laufender Lauf wird alle 3 Sekunden neu geladen. |

- Der Fortschritt eines Testlaufs wird über `GET /api/jobs/{job_id}` alle 2 Sekunden abgefragt, unabhängig von der Fortschrittsanzeige für Fragen und Folien. Läuft beim Öffnen der Seite noch ein Lauf, wird er wieder angezeigt.
- Die JSON-Datei wird schon im Browser geprüft (höchstens 2 MB, 1 bis 100 Fragen, Pflichtfelder). Fehler nennen die betroffene Frage.
- Auf dem Handy werden die Tabellen als Karten angezeigt.

---

## Upload

### POST /api/upload/pdf

Extrahiert den Text aus einer PDF-Datei und gibt ihn zurück. Der Text kann anschließend als `upload_context` in einen Generierungsrequest eingebunden werden.

- Maximalgröße: **5 MB**
- Verschlüsselte PDFs werden abgelehnt
- Bei sehr langen Dokumenten wird der Text gekürzt (`was_truncated: true`)

**Response:**
```json
{
  "filename": "skript.pdf",
  "char_count": 12400,
  "extracted_text": "...",
  "was_truncated": false
}
```

---

## System

| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| `GET` | `/health` | Statusprüfung |
| `GET` | `/docs` | Interaktive API-Dokumentation (Swagger UI) |


## KI-Auswahl für Fragen (SCRUM-5)

`POST /api/generate` akzeptiert zusätzlich `provider` (`openai` oder `ollama`)
und `model` (z. B. `qwen3:8b`). Ohne Auswahl bleibt OpenAI der Standard.
Die aufgelöste Auswahl wird in den Job-Eingaben gespeichert. Nicht freigegebene
Anbieter oder Modelle werden vor dem Jobstart mit HTTP 422 abgelehnt.

`GET /api/generation/models` benötigt wie die Generierung eine Anmeldung und liefert:

```json
{"models": [{"provider": "ollama", "model": "qwen3:8b", "available": true, "reason": null}]}
```

Die Liste enthält nur serverseitig freigegebene Modelle. OpenAI-Verfügbarkeit
bedeutet hier: API-Key vorhanden (keine kostenpflichtige Probe). Bei Ollama werden
Erreichbarkeit und Installation geprüft; dies garantiert noch keine erfolgreiche
Generierung bei hoher Auslastung. Der Browser übergibt keine Serveradresse.

Lokal in `.env`: `OLLAMA_ENABLED=true`. Weitere Einstellungen stehen in
`.env.example`: `OLLAMA_BASE_URL`, `OLLAMA_MODELS` (kommagetrennt) und
`OLLAMA_TIMEOUT_SECONDS`. Nach Änderungen: `docker compose up -d backend`.
Ohne Freischaltung bleibt Ollama deaktiviert. Kein automatischer Wechsel zu OpenAI.
