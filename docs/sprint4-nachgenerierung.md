# Sprint 4 – Fragen im Archiv nachgenerieren

## Ablauf im Archiv

1. **Sammlung erweitern:** Das Formular lädt Thema, Sprache und Vorschläge für Anzahl, Typen und Schwierigkeit. Die Pipeline verwendet den gespeicherten Kontext, das Server-Standardmodell und Standard-Prompts. Historische Custom Prompts werden nicht übernommen.
2. **Einzelfrage neu generieren:** Derselbe Job startet mit `count=1`, dem Typ und 100 % der Schwierigkeit der Zielfrage. Der Worker prüft diese Vorgaben auch am Ergebnis.
3. **Fortschritt und Neuladen:** Der Hook pollt den Job. Beim Öffnen oder Neuladen findet er über den Entwurfs-Endpunkt den aktiven Job oder die offene Vorschau. Bei `409 job_active` setzt er das Polling mit der gelieferten Job-ID fort. Bei einem Endstatus lädt er die Vorschau erneut und zeigt gegebenenfalls die Fehlermeldung an.
4. **Vorschau:** Lehrende können ausgewählte Entwürfe übernehmen oder verwerfen. Eine Einzelalternative kann zusätzlich gespeichert werden oder das Original ersetzen. Beim Ersetzen bleiben Frage-ID und LV-Zuordnungen erhalten. Nach einer Aktion oder einem Konflikt lädt der Hook Archiv und Vorschau neu.

Die Sammlung ist ein bestehender `generation_requests`-Eintrag vom Typ `questions`. Formularwerte stammen aus dem Request. Standardwerte sind 10 Fragen, bei fehlenden oder ungültigen Altwerten `SCQ` und eine Schwierigkeit von 50/30/20. Der Server lädt Thema, Sprache und Kontext aus der Sammlung. Das Standardmodell ist `openai` mit `settings.openai_model_name`. Als LV-Vorauswahl dient die Schnittmenge über alle finalen Fragen. Bei leerer Sammlung oder einer Frage ohne LV ist die Auswahl leer.

## API-Vertrag

Alle sieben Archiv-Endpunkte verwenden den Präfix `/api/archive/{request_id}` und das bestehende JWT-Verfahren. IDs sind UUIDs. JSON-Objekte akzeptieren nur die dokumentierten Felder. Die Responses in der Tabelle sind vollständige fachliche Antwortformen. Typen sind darunter definiert.

| Aktion | Methode und Pfad ab Präfix | Request | Erfolg | Fachliche Fehler zusätzlich zu den gemeinsamen Fehlern |
| --- | --- | --- | --- | --- |
| Parameter anzeigen | `GET /extension/parameters` | Kein Body | `200` mit `{request_id, topic, language, has_context, has_upload_context, count, types, difficulty_distribution, course_ids}` | — |
| Sammlung erweitern | `POST /extension` | `{count, types, difficulty_distribution}` | `202` mit `JobAccepted` | `409` aktiver Job, `422` ungültige Generierungsparameter oder gespeicherter Kontext |
| Offene Entwürfe laden | `GET /extension/drafts` | Kein Body | `200` mit `DraftPreview`, auch wenn keine Entwürfe offen sind | — |
| Entwürfe übernehmen | `POST /extension/drafts/accept` | `{job_id, draft_ids, course_ids?}` | `200` mit `{request_id, job_id, accepted: [{draft_id, question_id}]}` | `403/404` Job, Entwurf oder LV fremd/unbekannt, `409` aktiver Job, bereits übernommener Entwurf oder Lauf ohne freigegebene Vorschau |
| Entwürfe verwerfen | `POST /extension/drafts/discard` | `{job_id, draft_ids}` | `200` mit `{request_id, job_id, discarded_draft_ids}` | `403/404` Job oder Entwurf fremd/unbekannt, `409` aktiver Job, bereits übernommener Entwurf oder Lauf ohne freigegebene Vorschau |
| Einzelfrage neu generieren | `POST /questions/{question_id}/regenerate` | Kein Body | `202` mit `JobAccepted` | `403/404` Zielfrage fremd/unbekannt, `409` aktiver Job, `422` fehlender oder ungültiger Typ bzw. Schwierigkeitsgrad der Zielfrage oder ungültiger gespeicherter Kontext |
| Einzelfrage ersetzen | `PUT /questions/{question_id}/replacement` | `{job_id, draft_id}` | `200` mit `{request_id, job_id, draft_id, question_id}` | `403/404` Frage, Job oder Entwurf fremd/unbekannt, `409` aktiver Job, bereits übernommener Entwurf oder Lauf ohne freigegebene Vorschau, `422` unpassender Ersetzungslauf oder zwischenzeitlich geänderter Typ/Schwierigkeitsgrad |

Gemeinsam gelten `401` bei fehlendem oder ungültigem JWT, `403` bei fremden Ressourcen, `404` bei unbekannter ID oder falscher Sammlungszugehörigkeit einer eigenen Ressource und `422` bei ungültigen Pfad- oder Body-Feldern. Der Besitz von Fragen und Entwürfen ergibt sich aus dem zugehörigen Generation Request. Ein Request für Folien ergibt `404`. Fachliche Fehler verwenden `{"detail": {"code": "...", "message": "..."}}`, bei aktivem Job zusätzlich `detail.job_id` und `code = "job_active"`. Bereits verbrauchte Entwürfe liefern `code = "draft_already_accepted"`. FastAPI-Feldvalidierung verwendet das bestehende `detail`-Array.

- **Generierungsparameter:** `count` ist eine ganze Zahl zwischen 1 und 50. `types` ist eine nicht leere Liste eindeutiger Werte aus `SCQ`, `MCQ`, `SHORT_ANSWER`, `TRUE_FALSE`. `difficulty_distribution` enthält ganzzahlige Anteile zwischen 0 und 100 für `easy`, `medium` und `hard` mit Summe 100. Fehlende Stufen zählen als 0.
- **JobAccepted:** `{request_id, job_id, job_type: "extend_questions", status: "pending"}`.
- **DraftPreview:** `{request_id, active_job_id, preview_job_id, target_question_id, drafts}`. Die drei IDs außer `request_id` dürfen `null` sein. Bei aktivem Job sind `preview_job_id` und `target_question_id` null und `drafts` ist leer. Sobald ein erfolgreicher Lauf offene Entwürfe hat, identifiziert `preview_job_id` diesen Lauf. `target_question_id` ist dessen optionale Zielfrage. Ohne aktiven Job und ohne offene Entwürfe sind alle drei optionalen IDs null.
- **Entwurf:** `{id, question, type, difficulty, choices, correct_index, correct_indices, answer, rationale, duplicate_of}`. `question` entspricht dem gespeicherten `stem`. Antwortfelder und `rationale` sind je nach Fragetyp nullable, Indizes sind nullbasiert. `duplicate_of` ist `null` oder `{kind, id}`.
- **Auswahl:** `draft_ids` enthält mindestens eine eindeutige ID. Die Mutation gilt atomar für die gesamte Auswahl. `course_ids` gilt bei Übernahme für alle ausgewählten Entwürfe. Bei fehlendem Feld berechnet der Server die Schnittmenge beim Speichern erneut. `[]` speichert ohne LV. Angegebene LVs müssen bekannt und im Besitz der angemeldeten Person sein.

Fortschritt und Abbruch laufen über das bestehende `GET /api/jobs/{job_id}` und `DELETE /api/jobs/{job_id}`, jeweils ohne Body. Beide antworten mit `200 JobStatusResponse` (`job_id, job_type, status, progress, batch_current, batch_total, batch_retrying, stage_label, result_data, error_message`). Es gelten `401`, `403` fremder Job, `404` unbekannter Job und `422` ungültige UUID. Für Erweiterungsjobs setzt der Abbruch den laufenden Job atomar auf `failed` mit Abbruchmeldung und räumt seine Entwürfe auf. Bei einem bereits beendeten Job antwortet DELETE mit dem vorhandenen Endstatus. Die Antwort liefert für Erweiterungsjobs in `result_data` nur `{request_id}` oder null. Die Vorschau wird separat geladen.

## Job, Sperre und Entwürfe

- **Jobtyp:** In `job_models.py` stehen `JOB_TYPE_GENERATE_QUESTIONS = "generate_questions"`, `JOB_TYPE_GENERATE_SLIDES = "generate_slides"` und `JOB_TYPE_EXTEND_QUESTIONS = "extend_questions"`. Beide Archiv-Starts verwenden `extend_questions`. `jobs.request_data` enthält `existing_request_id`, optional `target_question_id` und `generation_request` (validierter `GenerateRequest` mit Servermodell und ohne Custom Prompts). `existing_request_id` läuft über `run_question_batches()`, `generate_questions()` und `create_or_load_request()`.
- **Sperre:** Start, Entwurfsaktionen, Worker-Schreibzugriffe und konkurrierende Archiv-Schreibpfade sperren dieselbe Zeile in `generation_requests` per `SELECT … FOR UPDATE`. Ein `pending`- oder `running`-Job blockiert bis 15 Minuten nach `updated_at`. Der Worker aktualisiert den Zeitstempel spätestens alle 60 Sekunden, auch während Modellaufrufen über eine separate Session. Modellaufrufe laufen außerhalb der Sperre. Vor dem Schreiben prüft der Worker unter der Sperre, ob der Job noch aktuell, aktiv und innerhalb der Frist ist.
- **Start und Bereinigung:** Ein gültiger Start markiert hängende Jobs als fehlgeschlagen, verwirft ältere offene Entwürfe und legt den neuen Job in einer Transaktion an. Der Worker startet nach dem Commit. Fehler und Abbruch löschen nur offene Entwürfe des betroffenen Jobs. Hängende Jobs liefern keine Vorschau. Ihre Entwürfe werden beim nächsten Start, Abbruch oder beim Erkennen der Frist durch den Worker bereinigt.
- **Speicherung ohne Migration:** Entwürfe liegen in `generated_questions`. Das bestehende JSONB `jobs.result_data` enthält intern `request_id` und eine Map `drafts` von Entwurfs-ID zu `{state, question_id?}` mit `open | accepted | discarded`. Batch-Entwürfe, Job-Zuordnung und Checkpoint werden gemeinsam gespeichert. Bei unklarer Commit-Bestätigung wird der Checkpoint vor dem Retry erneut gelesen. Die Vorschau lädt nur offene Entwurfszeilen des erfolgreichen Jobs direkt aus der Sammlung.
- **Übernahme:** Ausgewählte Entwürfe werden zusammen mit Prompt-Referenz und LV-Zuordnungen gespeichert und atomar verbraucht. Beim Ersetzen wird die Zeile der Zielfrage aktualisiert. Entwürfe außerhalb der Auswahl bleiben offen. Erneute Aktionen auf übernommenen Entwürfen ergeben `409`, auf verworfenen oder unbekannten Entwürfen `404`. Die Anzahl im Archiv ergibt sich aus den finalen Fragen.
- **Bestehende Schreibpfade:** Archivänderung und -löschung antworten bei aktivem Erweiterungsjob mit `409`. Beim Löschen werden auch Job-Vorschaudaten bereinigt. `/api/finalize` dient der Erstgenerierung und antwortet für Sammlungen mit Erweiterungsjobs unter derselben Sperre mit `409`, da es sammlungsweit Entwürfe löscht.

## Duplikate

Zwei nicht leere Fragetexte gelten bei Gleichheit nach Unicode-NFC, Casefolding und Vereinheitlichung von Leerraum als doppelt. Satzzeichen, Operatoren und Akzente bleiben erhalten. `C++` und `C` sind verschieden, `ß` und `ss` können gleichgesetzt werden. Antworten, Typ und semantische Ähnlichkeit zählen bei der Prüfung nicht.

`duplicate_of` ist `null` oder `{kind, id}`. Die Vorschau nimmt den ersten passenden Treffer in dieser Reihenfolge:

| `kind` | Bedeutung der ID |
| --- | --- |
| `original` | Zielfrage des Einzelfragenjobs |
| `existing` | Andere finale Frage derselben Sammlung |
| `draft` | Früherer offener Entwurf derselben Sammlung |

Innerhalb jeder Gruppe gilt `created_at` aufsteigend, bei Gleichstand die UUID. Der Hinweis blockiert keine Übernahme.

## Module

| Ort | Module und Zuständigkeit |
| --- | --- |
| `backend/app/api/` | `routes_archive_extend.py` für die sieben Routen |
| `backend/app/services/archive/` | `collection_request_builder.py` für Defaults und Generierungsauftrag, `draft_service.py` für Sperre und Entwürfe, `duplicate_check.py` für Duplikate |
| `frontend/src/` | `components/archiveExtend/` für Dialog, Einzelaktion und Vorschau, `hooks/useArchiveExtension.ts` für Polling und Aktionen, `services/archiveExtendApi.ts` für die API |

Die Archivansicht bindet die neuen Komponenten ein. Die Vorschau bezieht ihren Zustand vom Server. Der globale `JobContext` kann den Job zusätzlich in der Statusleiste anzeigen.

