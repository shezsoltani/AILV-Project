# Konfiguration

Alle Einstellungen kommen aus Umgebungsvariablen. Docker Compose liest sie aus der Datei `.env` im Projektordner, die Vorlage dafür ist [`.env.example`](../.env.example). Die `.env` gehört nicht ins Repository.

Nach einer Änderung das Backend neu starten: `docker compose up -d backend`

## Pflichtangaben

Fehlt einer dieser Werte, startet das Backend nicht. Die Meldung im Log nennt die fehlenden Variablen.

| Variable | Bedeutung |
|---|---|
| `JWT_SECRET_KEY` | Schlüssel für die Anmelde-Token, zum Beispiel aus `openssl rand -hex 32`. Ein neuer Wert meldet alle ab. |
| `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD` | Zugang zum Mailserver, er muss STARTTLS unterstützen |
| `MAIL_FROM` | Absenderadresse |

Der Port steht in `SMTP_PORT`, Standard ist `587`. E-Mails verschickt die App nur zum Bestätigen der Adresse und zum Zurücksetzen des Passworts.

**Zum Testen** eignet sich ein Dienst wie [Mailtrap](https://mailtrap.io), der E-Mails nur abfängt.

**Mit Gmail** gilt `SMTP_HOST=smtp.gmail.com`. `SMTP_USER` und `MAIL_FROM` sind die eigene Adresse, `SMTP_PASSWORD` ist ein [App-Passwort](https://myaccount.google.com/apppasswords) ohne Leerzeichen. Es setzt die Bestätigung in zwei Schritten voraus.

## KI-Anbieter

| Variable | Standard | Bedeutung |
|---|---|---|
| `OPENAI_API_KEY` | leer | Ohne Key ist der Anbieter in der Auswahl gesperrt. |
| `OPENAI_MODEL_NAME` | `gpt-4o` | Verwendetes Modell |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Adresse der API, auch für andere OpenAI-kompatible Anbieter |
| `OLLAMA_ENABLED` | `false` | Lokale Modelle anbieten, siehe [Ollama](features/ollama.md) |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11434` | Adresse von Ollama aus Sicht des Backend-Containers |
| `OLLAMA_MODELS` | `qwen3:8b` | Freigegebene Modelle, mit Komma getrennt |
| `OLLAMA_TIMEOUT_SECONDS` | `120` | Zeitlimit pro Anfrage |
| `QUESTION_BATCH_SIZE` | `30` | Fragen pro Batch, 1 bis 50 |
| `QUESTION_BATCH_CONCURRENCY` | `3` | So viele Fragen-Batches laufen gleichzeitig, 1 bis 10. Bei einem niedrigen Anfragelimit des Anbieters verkleinern. Mit Ollama läuft immer nur einer. |
| `SLIDE_BATCH_SIZE` | `15` | Folien pro Batch, 1 bis 30 |
| `SLIDE_BATCH_CONCURRENCY` | `3` | So viele Folien-Batches laufen gleichzeitig, 1 bis 10. Mit Ollama läuft immer nur einer. |
| `EVALUATION_EMBEDDING_MODEL` | `nomic-embed-text` | Modell für die Bewertung in der [Evaluierung](features/evaluation.md) |
| `EVALUATION_MATCH_THRESHOLD` | `0.80` | Ab diesem Score gilt eine Antwort als übereinstimmend, 0 bis 1 |

Kleine lokale Modelle kommen mit kleineren Batches besser zurecht.

## Adressen

| Variable | Standard | Bedeutung |
|---|---|---|
| `FRONTEND_BASE_URL` | `http://localhost:3000` | Öffentliche Adresse der App ohne `/` am Ende. Steht in den Links der E-Mails und bestimmt in Produktion die Domain für HTTPS. |
| `ALLOWED_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Adressen, von denen der Browser die API aufrufen darf, mit Komma getrennt |
| `VITE_API_BASE` | – | Adresse des Backends ohne `/api`. Vite baut sie fest in das JavaScript ein, eine Änderung braucht einen neuen Build. |

`docker-compose.yml` ist für `localhost` gedacht und übernimmt diese drei Werte nicht aus der `.env`. In Produktion wird `VITE_API_BASE` aus `FRONTEND_BASE_URL` gesetzt.

## Datenbank

| Variable | Bedeutung |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Zugang zur Datenbank im Produktions-Setup. In der Entwicklung sind `postgres`, `postgres` und `aildb` fest eingetragen. |
| `DATABASE_URL` | Verbindung des Backends. Beide Compose-Dateien setzen sie selbst, der Wert zählt nur beim Start ohne Docker. |

## Anmeldung und Schutz vor Missbrauch

| Variable | Standard | Grenze gilt pro |
|---|---|---|
| `LOGIN_RATE_LIMIT_PER_USER` | `5` | Konto |
| `LOGIN_RATE_LIMIT_PER_IP` | `50` | IP-Adresse |
| `REGISTER_RATE_LIMIT_PER_IP` | `20` | IP-Adresse |
| `CHANGE_PASSWORD_RATE_LIMIT_PER_USER` | `5` | Konto |
| `VERIFICATION_EMAIL_RATE_LIMIT_PER_USER` | `3` | Konto |
| `FORGOT_PASSWORD_RATE_LIMIT_PER_EMAIL` | `3` | E-Mail-Adresse |
| `FORGOT_PASSWORD_RATE_LIMIT_PER_IP` | `10` | IP-Adresse |
| `RESET_PASSWORD_RATE_LIMIT_PER_IP` | `10` | IP-Adresse |

Alle Grenzen gelten innerhalb von `RATE_LIMIT_WINDOW_SECONDS` (Standard `900`). Danach antwortet die API mit `429`.

| Variable | Standard | Bedeutung |
|---|---|---|
| `JWT_ALGORITHM` | `HS256` | Signaturverfahren der Token |
| `TRUST_PROXY_HEADERS` | `false` | IP-Adresse aus dem Header des Proxys lesen. Nur hinter einem eigenen Proxy einschalten; `docker-compose.prod.yml` setzt `true`. |
| `ENABLE_DOCS` | `false` | Swagger UI unter `/docs`. `docker-compose.yml` schaltet sie immer ein. |

## Logging

| Variable | Standard | Bedeutung |
|---|---|---|
| `LOG_LEVEL` | `INFO` | Ab dieser Stufe schreibt das Backend ins Log: `DEBUG`, `INFO`, `WARNING`, `ERROR` oder `CRITICAL`. Bei einem anderen Wert startet es nicht. |

Jede Meldung beginnt mit Zeitpunkt, Stufe und Modul, auch die von Uvicorn. Das Format steht in `backend/app/server.py`. `DEBUG` ist nur für die Entwicklung gedacht, weil dann auch Prompts samt Unterlagen im Log stehen.
