# Wochenlauf (Anleitung für Claude)

Diese Datei ist die Arbeitsanweisung für die wöchentliche Aufgabe (Montag 07:00 Berlin). Alles, was rechnet,
machen die Skripte. Claude holt Daten über die Werkzeuge, prüft Handelbarkeit und Sentiment und schreibt den Report.
Regeln stehen nur in `config/regeln.json`, die Logik in `SPEC.md`. Sperren (Earnings, Hebel/ADX, RSI über 75, weder MACD noch SMA20) werden nie gelockert; Ziel sind mindestens 3 Kandidaten über die Stufen A/B/C (SPEC.md).
Keine Kaufempfehlung: Der Report liefert Daten und Einordnung, Flo entscheidet.

## 0. Arbeitsordner

1. Ist das GitHub-Repo `trading-pipeline` in der Sitzung vorhanden, dort arbeiten und am Ende committen und pushen.
2. Sonst `/mnt/project-files/trading-pipeline/` nach `~/trading-pipeline/` kopieren, dort arbeiten und am Ende
   `data/`, `config/` und neue Dateien zurück nach `/mnt/project-files/trading-pipeline/` kopieren.
   Nichts löschen, `data/picks.jsonl` nur über die Skripte ändern.

## 1. Kurse abrufen

Twelve Data erlaubt **8 Abrufe pro Minute**. Immer höchstens 7 `get_time_series`-Aufrufe absetzen, dann mit
`sleep 62` im Hintergrund (Bash, run_in_background) eine Minute warten. Schlägt ein Abruf mit „run out of API
credits“ fehl, nach der Pause wiederholen.

```
python tools/screening.py abrufplan          # Stichtag + Liste {symbol, outputsize} für SPY und Sektor-ETFs
```

Für jeden Eintrag `get_time_series(symbol, outputsize)` aufrufen, danach:

```
python tools/kurse_import.py                 # liest die Abrufe aus dem Sitzungsprotokoll, schreibt data/kurse/
python tools/screening.py sektoren           # Sektor-Ranking, Pool A/B, Abrufplan für die Pool-Titel
```

Den neuen Abrufplan genauso abarbeiten, wieder `kurse_import.py`. Zusätzlich für jeden offenen Pick aus
`data/picks.jsonl` (Status `offen` oder `wartet_auf_einstieg`) die fehlenden Tage abrufen, damit die Buchung stimmt.
Fehlt ein Titel nach zwei Versuchen, bleibt er `keine_daten` und wird im Report genannt.

## 2. Earnings

Ein Aufruf `FMP calendar earnings-calendar` von Stichtag bis Stichtag + 28 Tage. Daraus
`data/laeufe/<stichtag>/earnings.json` schreiben: `{"TICKER": "JJJJ-MM-TT"}` für jeden Pool-Titel mit Termin,
`"keiner"` für Pool-Titel ohne Termin im Fenster. Liefert FMP für einen Titel nichts, dessen Termin per Websuche
von der Investor-Relations-Seite prüfen.

```
python tools/screening.py titel --earnings data/laeufe/<stichtag>/earnings.json
```

## 3. Knock-out-Check (nur Kandidaten)

Für jeden Kandidaten in `screening.json` auf onvista (`https://www.onvista.de/derivate/Knock-Outs/Knock-Outs-auf-<Name>`)
ein Long-Produkt eines Emittenten aus `produkt.emittenten` suchen mit Hebel nahe `setup.hebel`, Barriere höchstens
`setup.knockout.barriere_hoechstens` und Spread höchstens `produkt.spread_max_pct` %. Ergebnis in
`data/laeufe/<stichtag>/produkte.json`:

```json
{"KO": {"gefunden": true, "wkn": "FC9WQC", "emittent": "Societe Generale", "barriere": 87.1, "hebel": 7.1,
        "spread_pct": 0.8, "quelle": "onvista 07.12.2026 07:20"}}
```

Kein passendes Produkt oder Seite nicht erreichbar: `{"gefunden": false, "hinweis": "warum"}`. Dann nennt der
Report Hebel und Barriere, und Flo wählt in der App. Spreads vor 15:30 Uhr sind nur Richtwerte, das im Hinweis sagen.

## 4. Sentiment und Kontext (nur Kandidaten)

Für jeden Kandidaten `find_securities` und `bigdata_sentiment_tearsheet` (Bigdata.com). Kurz einordnen in
`sentiment.json`: `{"TICKER": {"lage": "positiv|neutral|negativ", "kurz": "ein Satz", "quelle": "Bigdata.com"}}`.
Widerspricht das Sentiment dem Chartbild deutlich, das im Satz sagen, nicht weglassen.
Optional `kontext.json` mit dem Auslöser (Analystenrevision, Guidance) und Quelle.

## 5. Report und Buchung

```
python tools/report.py --eintragen           # bucht alle Picks neu, trägt Kandidaten ein, schreibt report.md
python -m pytest -q                          # muss grün sein
```

Den Inhalt von `data/laeufe/<stichtag>/report.md` als Claude Doc mit dem Titel „Long-Screening TT.MM.JJJJ“
anlegen. Im Doc nichts verändern, was das Skript berechnet hat. Die Kontrolle am Ende des Reports lesen: Meldet sie
ein Problem, steht es oben im Doc.

## 6. Abschluss

Ergebnis sichern (Schritt 0). In der Abschlussnachricht: Zahl der Kandidaten mit Ticker, Einstiegszone und Hebel,
Beobachtungsliste, offene Picks, Link zum Doc. Bei einem Fehler, der den Lauf abbricht, genau sagen, welcher
Schritt fehlgeschlagen ist.

## Parallelbetrieb

Die ersten vier Läufe laufen neben dem alten Screening (Dienstag 16:30). Die alten Tasks werden nicht verändert.
Picks dieser vier Läufe zählen normal, der Vergleich alt gegen neu kommt nach dem vierten Lauf.
