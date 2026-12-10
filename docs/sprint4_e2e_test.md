# Sprint 4 – End-to-End-Testplan (SCRUM-75)

## Ziel und Status

Dieser Plan prüft die Sprint-4-Funktionen aus Nutzersicht und auf Regressionen:

- Fact-Check-Anzeige aus Epic SCRUM-62 / SCRUM-17
- Test-Sets und Evaluierungsläufe aus Epic SCRUM-72 / SCRUM-19, SCRUM-20, SCRUM-73 und SCRUM-74
- LV-Zuordnung für Foliendecks aus Epic SCRUM-30 / SCRUM-85 und SCRUM-86

**Plan erstellt:** 10.12.2026  
**Durchführung:** ausstehend; erst starten, wenn SCRUM-17, SCRUM-19, SCRUM-20, SCRUM-73, SCRUM-74, SCRUM-85 und SCRUM-86 auf `innolab1/entwicklung_2` eingebaut und benutzbar sind.  
**Umgebung:** ausschließlich lokale Docker-Umgebung mit lokaler PostgreSQL-Datenbank und Ollama. Keine Verbindung und keine Änderungen an der FH-Datenbank.

Einzelne bereits dokumentierte Tests (z. B. der Fact-Check-Live-Test vom 01.12.2026 in `docs/InnoLab1/fact-checking.md`) sind Hintergrundinformation und zählen nicht als Durchführung dieses SCRUM-75-Plans.

## Voraussetzungen

- [ ] Branch und Commit notieren; alle genannten Abhängigkeiten sind enthalten.
- [ ] Lokale Docker-Services starten und prüfen, dass Frontend, Backend und PostgreSQL erreichbar sind.
- [ ] Lokale Datenbankmigrationen und Prompt-Vorlagen sind eingespielt.
- [ ] Anmeldung mit zwei getrennten lokalen Testkonten A und B möglich.
- [ ] Ollama läuft; Generierungsmodell und Embedding-Modell sind notiert.
- [ ] Falls ein OpenAI-Key bereits in der lokalen Umgebung eingerichtet ist, kann der optionale OpenAI-Lauf ausgeführt werden. Schlüssel nicht in Testnotizen, Screenshots oder Jira-Kommentare schreiben.
- [ ] Testdaten sind eindeutig als lokal markiert. Erstellte Fragen, Test-Sets, Läufe, Folien und LVs gehören ausschließlich zu den lokalen Testkonten.

**Benutzte Basisdaten**

- Fact-Check-PDF: `backend/tests/fixtures/fact_check/doc_datenbanken_de.pdf`
- Evaluierungs-Import: JSON aus SCRUM-74; zusätzlich kann `backend/tests/fixtures/evaluation/testset_grundlagen.json` als lokale Vergleichsdatei dienen.
- Folien: eine kurze, neu generierte lokale Präsentation; keine produktiven Kursdaten.

## Manuelle End-to-End-Fälle

### A. Fact-Check-Anzeige

| ID | Fall und Schritte | Erwartetes Ergebnis / Nachweis |
| --- | --- | --- |
| FC-01 | Als Nutzer A das Datenbanken-PDF hochladen, ein passendes Thema mit wenigen Fragen generieren und die Ergebnisansicht öffnen. | Für jede geprüfte Frage wird ein textlicher Status angezeigt. Unterstützte und teilweise unterstützte Antworten lassen die Belegzitate und `note` aufklappen. `not_supported` zeigt den Hinweis, dass die Unterlagen keinen Beleg enthalten. Die Zusammenfassung stimmt mit den sichtbaren Ergebnissen überein. |
| FC-02 | Einen Beleg aufklappen und das Zitat mit dem extrahierten PDF-Text vergleichen. | Das Zitat kommt wörtlich in den bereitgestellten Unterlagen vor. Status und Begründung werden nicht nur durch Farbe vermittelt. |
| FC-03 | Das Fragenpaket speichern, im Archiv öffnen und eine Frage mit vorhandenem Fact-Check bearbeiten und speichern. | Das gespeicherte Archiv zeigt denselben Prüfstatus und dieselben Belege. Die bearbeitete Frage wird als „Nicht geprüft“ erklärt; unveränderte Fragen behalten ihre Ergebnisse. |
| FC-04 | Ohne manuelle oder hochgeladene Unterlagen Fragen generieren und das Ergebnis sowie das Archiv öffnen. | Es erscheint weder ein Status-Badge noch eine Fact-Check-Zusammenfassung. Die API enthält für diese Fragen `fact_check: null` oder ein leeres Feld; die Generierung funktioniert wie bisher. |
| FC-05 | Ergebnis- und Archivansicht bei 390 px, 768 px und 1440 px Breite öffnen; Status aufklappen. | Kein horizontaler Seitenüberlauf. Badge, Zusammenfassung, Zitate und Hinweis bleiben lesbar und bedienbar; lange Zitate umbrechen. Viewport und Auffälligkeiten notieren. |

### B. Test-Sets und Evaluierung

| ID | Fall und Schritte | Erwartetes Ergebnis / Nachweis |
| --- | --- | --- |
| EV-01 | Als Nutzer A ein Test-Set über die Website anlegen, mehrere Fragen mit erwarteten Antworten hinzufügen, eine Frage ändern und speichern. | Name, Sprache, Positionen und Änderungen bleiben nach erneutem Laden erhalten. Leere Pflichtfelder werden verständlich abgelehnt. |
| EV-02 | Das Test-Set-JSON aus SCRUM-74 über den Import in die Website laden. | Import gelingt mit den enthaltenen Fragen und Antworten; die Anzahl und Reihenfolge stimmen mit der Quelldatei überein. Ungültiges JSON zeigt einen verständlichen Fehler und legt kein unvollständiges Set an. |
| EV-03 | Mit dem Ollama-Generierungsmodell einen vollständigen Lauf starten und die Statusseite beobachten. | Lauf beginnt, Fortschritt bewegt sich über die Fragen und endet mit einem sichtbaren Endstatus. Antworten, Scores, Übereinstimmung und Laufdetails sind im Ergebnis verfügbar. |
| EV-04 | Falls ein OpenAI-Key bereits lokal verfügbar ist, dasselbe Test-Set mit einem freigegebenen OpenAI-Modell ausführen. | Lauf wird korrekt dem gewählten Anbieter und Modell zugeordnet. OpenAI-Ergebnisse werden separat notiert; Ollama bleibt der lokale Bewertungsdienst. Ohne vorhandenen Key diesen Fall als „nicht durchgeführt – kein lokaler Key“ markieren. |
| EV-05 | Einen ausreichend langen Lauf starten und während der Verarbeitung abbrechen. | Abbruch wird angenommen, der Lauf endet in einem Endstatus und es werden nach dem Abbruch keine weiteren Antworten ergänzt. Bereits gespeicherte Teilergebnisse bleiben konsistent. |
| EV-06 | In einer isolierten lokalen Konfiguration ein nicht installiertes Embedding-Modell auswählen und einen Lauf starten. | Der Lauf beantwortet die Fragen und wird abgeschlossen. Scores bleiben leer und werden als „Nicht bewertet“/„Kein Score“ erklärt; ein verständlicher Hinweis nennt das fehlende Embedding-Modell. Andere bewertbare Laufdaten bleiben sichtbar. Konfiguration danach zurücksetzen. |
| EV-07 | Test-Set und Lauf unter Nutzer A anlegen; als Nutzer B Liste öffnen und bekannte IDs direkt über Website bzw. `/docs` aufrufen. | Nutzer B sieht keine fremden Sets oder Läufe und erhält keinen Inhalt bei Direktzugriff. Nutzer A kann die eigenen Daten weiterhin laden. |
| EV-08 | Ein Set mit mehreren Fragen ausführen und die Ergebniszahlen mit den einzelnen Resultaten vergleichen. | `matched_count`, `scored_count`, Durchschnittsscore und Ergebnisliste sind konsistent. Antworten ohne Score werden nicht als Übereinstimmung gezählt. |

Für Abbruchtests ein separates Test-Set verwenden. Für EV-06 nur die lokale Testkonfiguration ändern; keine installierten Modelle löschen und keine gemeinsam genutzte FH-Konfiguration verändern.

### C. Foliendecks und LV-Zuordnung

| ID | Fall und Schritte | Erwartetes Ergebnis / Nachweis |
| --- | --- | --- |
| LV-01 | Eine lokale LV anlegen und ein Foliendeck mit dieser LV speichern. | Speichern gelingt; das Deck wird der ausgewählten LV zugeordnet. |
| LV-02 | Ein zweites Deck ohne Auswahl speichern und Seite neu laden. | Speichern funktioniert weiterhin. Deck erscheint als „Ohne LV / Allgemein“. |
| LV-03 | Im Folienarchiv zuerst nach der angelegten LV und danach nach „Ohne LV / Allgemein“ filtern. | Je Filter erscheinen die passenden Decks; „Alle“ stellt die gesamte Liste wieder her. Zugeordnete LV-Namen sind auf Decks sichtbar. |
| LV-04 | Deckdetail öffnen, Zuordnung ändern, speichern und Detail sowie Archiv neu laden. | Die neue Zuordnung bleibt bestehen; eine leere Auswahl entfernt alle Zuordnungen und zeigt „Allgemein“. |
| LV-05 | Als Nutzer B die Archiv-Decks von Nutzer A aufrufen bzw. eine bekannte fremde Deck-ID öffnen. | Fremde Decks und deren LV-Zuordnungen werden nicht angezeigt oder ausgeliefert. |

## Regression und automatisierte Suites

Nach den manuellen Fällen im Repository-Root ausführen und Ergebnisse inklusive Laufzeit festhalten:

```powershell
Push-Location backend
python -m pytest -q
Pop-Location

Push-Location frontend
$env:VITE_API_BASE = 'http://localhost:8000'
npm test -- --run
npm run build
Remove-Item Env:VITE_API_BASE
Pop-Location
```

Bei fehlgeschlagenen Suites zunächst den Fehler mit derselben Revision reproduzieren. Einen nach einer Behebung erneut ausgeführten Lauf als separaten Versuch protokollieren. Live-Tests und automatisierte Tests getrennt ausweisen.

## Kennzahlen pro Evaluierungslauf

Pro Lauf die angezeigten Werte und Laufzeit notieren. Die Rate berechnet sich als `matched_count / scored_count`; zusätzlich Zähler und Gesamtzahl des Test-Sets notieren, damit nicht bewertete Antworten nicht stillschweigend in den Nenner rutschen.

| Lauf-ID | Datum | Provider / Antwortmodell | Embedding-Modell | Test-Set / Fragen | Übereinstimmend | Bewertet | Rate | Durchschnittsscore | Dauer | Ergebnis / Hinweis |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| — | — | — | — | — | — | — | — | — | — | Noch nicht durchgeführt |

## Fehlerprotokoll und Nachtest

Für jeden Fehler Schritte und Revision notieren. Betroffene Funktion einem Sprint-Ticket zuordnen und nach der Korrektur denselben Fall mit denselben Testdaten erneut ausführen.

| Datum / Revision | Fall-ID | Schritte zum Nachstellen | Erwartet / tatsächlich | Ticket | Fix-Revision | Nachtest |
| --- | --- | --- | --- | --- | --- | --- |
| — | — | — | — | — | — | Noch keine Durchführung |

## Jira-Kommentar nach Abschluss

Nach Abschluss der manuellen und automatisierten Prüfungen einen Kommentar in SCRUM-75 mit diesen Punkten veröffentlichen:

1. Branch-Revision und Testumgebung (lokal; keine FH-Datenbank).
2. Durchgeführte und ausgelassene Fälle samt Begründung.
3. Kennzahlen jedes Evaluierungslaufs aus der Tabelle oben.
4. Backend-, Frontend- und Build-Ergebnis.
5. Gefundene Fehler mit Reproduktionsschritten, zugeordnetem Ticket und Ergebnis des Nachtests.
6. Mobile-, Tablet- und Desktop-Prüfung.

Dieser Abschnitt ist eine Vorlage, kein bereits veröffentlichter Testergebnis-Kommentar. Solange die Abhängigkeiten nicht eingebaut und die Fälle nicht ausgeführt sind, keine Ergebnisse als bestanden markieren.
