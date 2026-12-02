# Testunterlagen für das Fact-Checking (SCRUM-66)

Kleines Set aus Unterlagen, Beispielfragen und erwarteten Prüfergebnissen. Damit lässt sich die
Quellenprüfung (Stufe `FACT_CHECK`, Epic SCRUM-62) beurteilen: Wir kennen für jede Frage das
richtige Ergebnis schon vorher.

Verwendet in: SCRUM-14 (Prompt ausprobieren), SCRUM-65 (Gesamttest), Evaluierung in Sprint 4 und 5.

## Inhalt

| Unterlage | Sprache | Fragen | supported | partially_supported | not_supported |
|---|---|---|---|---|---|
| `datenbanken` | de | 6 | 4 | 1 | 1 |
| `netzwerke` | de | 6 | 4 | 1 | 1 |
| `operating_systems` | en | 6 | 3 | 2 | 1 |
| **Summe** | | **18** | **11** | **4** | **3** |

Alle Fragetypen kommen vor (SCQ, MCQ, TRUE_FALSE, SHORT_ANSWER). Die Texte sind selbst geschrieben
und enthalten keine geschützten Inhalte und keine personenbezogenen Daten.

## Dateien

Pro Unterlage gibt es vier Dateien (`<name>` = `datenbanken_de`, `netzwerke_de`, `operating_systems_en`):

| Datei | Inhalt |
|---|---|
| `doc_<name>.txt` | Der Text der Unterlage, jeweils unter 5000 Zeichen (Grenze für den Kontext). |
| `doc_<name>.pdf` | Derselbe Text als PDF, für den Upload über die Website. |
| `questions_<name>.json` | Die Fragen im Format nach der Stufe `IMPROVE` (`id` als UUID, `type`, `difficulty`, `stem`, je nach Typ `choices` + `correct_index`/`correct_indices` oder `answer`, `rationale`). |
| `expected_<name>.json` | Das erwartete Prüfergebnis pro Frage im Format aus SCRUM-62: `id` (gleich wie bei der Frage), `status`, `evidence` (wörtliche Zitate), `note`. |

## Regeln für die erwarteten Ergebnisse

- `supported`: Die richtige Antwort steht in der Unterlage. Mindestens ein wörtliches Zitat.
- `partially_supported`: Nur ein Teil der Antwort steht in der Unterlage. Mindestens ein Zitat; `note` sagt, was fehlt.
- `not_supported`: Die Unterlage sagt dazu nichts. `evidence` ist `[]`.
- Jedes Zitat steht wörtlich in der `.txt` **und** im Text, den das Backend aus der `.pdf` liest.
  Beides ist mit `fact_check_validator.validate_fact_check` geprüft.

## Verwendung

**Prompt von Hand ausprobieren:** Den Inhalt von `questions_<name>.json` als `questions_raw` und den
Text der Unterlage als `upload_context` in die Vorlage `FACT_CHECK` einsetzen, an das Modell
schicken und die Antwort mit `expected_<name>.json` vergleichen.

**Über die Website:** Fragen zum Thema der Unterlage generieren und dabei `doc_<name>.pdf` hochladen.
Die erwarteten Ergebnisse passen dann nur sinngemäß, weil das Modell eigene Fragen erzeugt.

**In Tests (Python):**

```python
import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures" / "fact_check"  # Pfad je nach Testordner anpassen
doc = (FIXTURES / "doc_datenbanken_de.txt").read_text(encoding="utf-8")
questions = json.loads((FIXTURES / "questions_datenbanken_de.json").read_text(encoding="utf-8"))
expected = json.loads((FIXTURES / "expected_datenbanken_de.json").read_text(encoding="utf-8"))
```

## Ändern oder erweitern

- Neue Unterlage: alle vier Dateien mit demselben `<name>` anlegen und die Tabelle oben ergänzen.
- Nach jeder Änderung prüfen, dass die Zitate noch wörtlich vorkommen
  (`validate_fact_check(expected, questions, doc)` darf keinen Fehler werfen).
- Wird ein Text geändert, auch das PDF neu erzeugen.
