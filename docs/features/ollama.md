# Lokale Modelle mit Ollama

[Ollama](https://ollama.com) führt KI-Modelle auf dem eigenen Rechner aus. Fragen und Folien lassen sich damit ohne API-Key und ohne Kosten generieren. Gedacht ist das vor allem für Entwicklung und Tests: Kleine Modelle schreiben einfachere Fragen, machen mehr sachliche Fehler und brauchen öfter mehrere Versuche.

## Einrichten

1. [Ollama installieren](https://ollama.com/download) und ein Modell laden:

   ```bash
   ollama pull qwen3:8b
   ```

2. In der `.env` freischalten:

   ```dotenv
   OLLAMA_ENABLED=true
   OLLAMA_MODELS=qwen3:8b
   ```

3. Backend neu starten: `docker compose up -d backend`
4. Im Formular „Ollama (lokal)“ und das Modell wählen.

Ollama muss während der Generierung laufen, Docker startet es nicht mit. Weitere Modelle mit `ollama pull` laden und in `OLLAMA_MODELS` mit Komma ergänzen.

Das Backend erreicht Ollama über `http://host.docker.internal:11434`, weil `localhost` im Container der Container selbst ist. Docker Desktop kennt diesen Namen von sich aus. Unter Linux muss `OLLAMA_BASE_URL` auf eine Adresse zeigen, unter der Ollama aus dem Container erreichbar ist.

Im Produktions-Setup gelten dieselben Variablen.

## Modell auswählen

Entscheidend ist der Grafikspeicher. Grobe Richtwerte:

| Modellgröße | Grafikspeicher |
|---|---|
| 8 Mrd. Parameter, zum Beispiel `qwen3:8b` | etwa 6 GB |
| 14 Mrd. | 10 bis 12 GB |
| ab 30 Mrd. | ab 20 GB |

Ohne passende Grafikkarte läuft das Modell deutlich langsamer auf dem Prozessor. Ob die Karte genutzt wird, zeigt `ollama ps` direkt nach einer Anfrage.

Das Modell sollte gut Deutsch können und zuverlässig JSON liefern. Bei häufigen Fehlern hilft es, `QUESTION_BATCH_SIZE` und `SLIDE_BATCH_SIZE` zu [verkleinern](../configuration.md#ki-anbieter).

## Verhalten

- Auswählbar ist ein Modell nur, wenn es in `OLLAMA_MODELS` steht und installiert ist. Sonst zeigt das Formular den Grund.
- Fällt Ollama während der Generierung aus, schlägt der Auftrag mit einer Meldung fehl. Zu OpenAI wechselt die App nicht von selbst.

Im Code steckt die Anbindung in `services/ollama_provider.py`, die Auswahl in `services/llm_selection.py`. Mehr dazu unter [Architektur](../architecture.md#anbieterwahl).

## Fehler eingrenzen

| Problem | Lösung |
|---|---|
| Ollama fehlt in der Auswahl | `OLLAMA_ENABLED=true` setzen und das Backend neu starten |
| „Ollama ist nicht erreichbar“ | Ollama starten und http://localhost:11434/api/version im Browser prüfen |
| „Modell ist nicht installiert“ | Name aus `ollama list` mit `OLLAMA_MODELS` vergleichen |
| Im Browser erreichbar, im Container nicht | `docker compose exec backend curl http://host.docker.internal:11434/api/version` |
| Erste Antwort sehr langsam | Das Modell wird geladen und bleibt danach 5 Minuten im Speicher |
| Zeitüberschreitung | `OLLAMA_TIMEOUT_SECONDS` erhöhen oder ein kleineres Modell wählen |
