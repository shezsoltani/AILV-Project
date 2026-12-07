# Test-Sets für die Evaluierung (SCRUM-74)

Erste Test-Sets mit geprüften Referenzantworten für die Evaluierung (Epic SCRUM-72). Sie werden verwendet von:
- Testläufen (SCRUM-73)
- der Evaluierungsseite (SCRUM-20)
- dem Modellvergleich Ollama gegen GPT (SCRUM-22)

## Inhalt

| Datei | Sprache | Fragen | Themen |
|---|---|---|---|
| `testset_grundlagen.json` | de | 16 | relationale Datenbanken (8), Computernetzwerke (8) |
| `testset_grundlagen_en.json` | en | 8 | Betriebssysteme |
| **Summe** | | **24** | zwei Drittel Deutsch, ein Drittel Englisch |

**Warum zwei Dateien:** Ein Test-Set hat genau eine Sprache (`language` = `de` oder `en`). SCRUM-73 wählt danach die Prompt-Vorlage. Lägen englische Fragen in einem deutschen Set, käme die Antwort auf Deutsch. Der Vergleich mit der englischen Referenzantwort würde dann zu schlecht ausfallen.

## Aufbau

Format wie im Epic SCRUM-72. Der Import aus SCRUM-19 nimmt es direkt an:

```json
{
  "name": "Grundlagen Informatik (de)",
  "language": "de",
  "description": "…",
  "items": [
    { "question": "…", "expected_answer": "…", "context": "…" }
  ]
}
```

- **`expected_answer`**: kurze, eindeutige Referenzantwort (ein bis zwei Sätze). Sie gibt nur wieder, was in der Unterlage steht.
- **`context`**: der vollständige Text der passenden Unterlage aus `../fact_check/doc_<name>.txt`. Er ist jeweils unter 5000 Zeichen lang, das Maximum sind 3224 Zeichen.

Die Fragen sind bewusst gemischt (Nummer = Position im Test-Set):

| Art | `testset_grundlagen.json` | `testset_grundlagen_en.json` |
|---|---|---|
| Wissensfrage, auch ohne Kontext beantwortbar | 1–4, 9–12 | 1–4 |
| Nur mit dem Kontext beantwortbar („laut Unterlage“) | 5, 6, 13, 14 | 5, 6 |
| Schwieriger (Begründung oder mehrere Teile) | 7, 8, 15, 16 | 7, 8 |

## Herkunft der Texte

Die Unterlagen stammen aus den Testunterlagen für das Fact-Checking (SCRUM-66, `../fact_check/`). Fragen und Referenzantworten sind selbst geschrieben. Es gibt keine geschützten Skripten und keine personenbezogenen Daten.

## Laden

**Über die API** (Token aus dem Login):

```powershell
$headers = @{ Authorization = "Bearer <token>" }
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/evaluation/test-sets/import `
  -Headers $headers -ContentType "application/json; charset=utf-8" `
  -InFile backend/tests/fixtures/evaluation/testset_grundlagen.json
```

Mit `testset_grundlagen_en.json` geht es genauso. Die Antwort ist `201` mit dem neuen Test-Set samt allen Fragen.

Hinweis: In Windows PowerShell 5.1 sehen Umlaute in der **Ausgabe** dieses Befehls kaputt aus, zum Beispiel `PrimÃ¤rschlÃ¼ssel`. Gespeichert wird trotzdem richtig. PowerShell 5.1 liest die Antwort ohne Zeichensatz-Angabe nicht als UTF-8. In Swagger (`/docs`), im Browser oder in PowerShell 7 ist alles korrekt.

**Über die Website**: auf der Evaluierungsseite (SCRUM-20) die JSON-Datei importieren.

## Prüfung

`backend/tests/integration/test_evaluation_fixtures.py` prüft beide Dateien automatisch:
- Format und Grenzwerte aus SCRUM-19
- Sprache
- keine doppelten Fragen
- Kontext gleich der Unterlage
- Import über die API

Ein Teil der Fragen wurde einmal von Hand gegen Ollama (`qwen3:8b`) geprüft (siehe Ticket SCRUM-74).
