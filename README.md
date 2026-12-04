# Trading-Pipeline

Wöchentliches Long-Screening für Knock-outs auf Trade Republic. Verbindliche Beschreibung: [SPEC.md](SPEC.md).
Alle Zahlen und Defaults: [config/regeln.json](config/regeln.json).

```
python tools/buchen.py      # Ergebnisse aller Picks aus data/kurse neu buchen
python tools/bilanz.py      # Bilanz der zählenden, abgeschlossenen Picks
python -m pytest -q         # Tests der Buchungslogik
```

| Pfad | Inhalt |
| --- | --- |
| `data/picks.jsonl` | Ergebnis-Log, eine Zeile pro Pick, nie löschen |
| `data/kurse/` | Tageskerzen je Ticker (Twelve Data), Grundlage der Buchung |
| `data/nachbuchung-2026-12.md` | Was aus den alten Systemen übernommen wurde und was nicht |
| `tools/` | Skripte |

Stand: Phase 1 (Spezifikation, Log, Buchung). Phase 2 (Screening-Skript) folgt.
Keine Kaufempfehlung; die Entscheidung liegt bei Flo.
