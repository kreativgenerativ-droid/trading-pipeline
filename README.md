# Trading-Pipeline

Wöchentliches Long-Screening für Knock-outs auf Trade Republic. Verbindliche Beschreibung: [SPEC.md](SPEC.md).
Alle Zahlen und Defaults: [config/regeln.json](config/regeln.json).

```
python tools/screening.py abrufplan   # welche Kurse abzurufen sind
python tools/kurse_import.py          # Twelve-Data-Abrufe aus dem Sitzungsprotokoll nach data/kurse
python tools/screening.py sektoren    # Sektor-Pool
python tools/screening.py titel       # Technik, Setup, Hebel
python tools/report.py --eintragen    # Report + Picks eintragen
python tools/buchen.py      # Ergebnisse aller Picks aus data/kurse neu buchen
python tools/bilanz.py      # Bilanz der zählenden, abgeschlossenen Picks
python -m pytest -q         # Tests der Buchungslogik
```

| Pfad | Inhalt |
| --- | --- |
| `data/picks.jsonl` | Ergebnis-Log, eine Zeile pro Pick, nie löschen |
| `data/kurse/` | Tageskerzen je Ticker (Twelve Data), Grundlage der Buchung |
| `data/nachbuchung-2026-12.md` | Was aus den alten Systemen übernommen wurde und was nicht |
| `config/universum.csv` | Titel je Sektor |
| `data/laeufe/<stichtag>/` | Ergebnisse eines Wochenlaufs (sektoren, screening, produkte, sentiment, report) |
| `tools/` | Skripte |
| `ROUTINE.md` | Anleitung für den Wochenlauf |

Stand: Phase 1 bis 3 umgesetzt, Phase 4 (wöchentlicher Lauf, 4 Wochen parallel zum alten Screening) läuft.
Keine Kaufempfehlung; die Entscheidung liegt bei Flo.
