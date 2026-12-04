# Spezifikation: Wöchentliches Long-Screening für Knock-outs (Trade Republic)

Stand 04.12.2026, Version 2.0-Entwurf. **Diese Datei ist die einzige verbindliche Beschreibung.** Alle Zahlen
(Schwellen, Tage, Prozent) stehen ausschließlich in `config/regeln.json`; hier steht nur die Logik.
Ältere Dokumente (`screening-methodik.md`, `strategie-zustand.json`, Six-Agent-Aufbauplan, alter Task-Prompt)
gelten nicht mehr, sobald diese Pipeline produktiv ist.

## 1. Ziel

Jede Woche bis zu `ausgabe.max_kandidaten` Long-Kandidaten aus S&P 500 und Nasdaq 100, die sich auf
Trade Republic mit einem Knock-out von `risiko.hebel_min`–`risiko.hebel_max` handeln lassen. Ein Stop kostet
höchstens `risiko.max_verlust_pct` % des Einsatzes, das CRV liegt bei mindestens `setup.crv_min`.
Gibt es weniger Kandidaten, wird mit einer Beobachtungsliste auf `ausgabe.beobachtungsliste_auffuellen_bis`
Namen aufgefüllt, jeweils mit dem fehlenden Auslöser. Kriterien werden nie gelockert.

Die Pipeline liefert Daten und Einordnung, keine Kaufempfehlung. Die Entscheidung liegt bei Flo.

## 2. Ablauf (Montag 07:00 Berlin, auf dem letzten vollständigen Schlusskurs)

| Schritt | Wer | Inhalt |
| --- | --- | --- |
| 0 Buchung | Skript | `tools/buchen.py` bucht alle offenen Picks, `tools/bilanz.py` liefert die Bilanz |
| 1 Pool | Skript | Sektor-ETF-Stärke (5 und 60 Tage), Pool A etablierte Stärke, Pool B Wendepunkt, dazu EPS-Revision; ca. 20 Titel |
| 2 Earnings | Claude + Skript | unter `earnings.hart_ausschliessen_unter_tagen` raus, sonst Hinweis im Fenster |
| 3 Technik | Skript | alle Kriterien aus `technik` (MACD über Signal, Histogramm und RSI steigend, Kurs ≥ SMA20, Trendlinie) |
| 4 Setup | Skript | Einstiegszone (Limit), Ziel aus 250-Tage-Levels oder Measured Move, Stop, CRV, Hebel |
| 5 Knock-out | Claude | Produkt eines Emittenten aus `produkt.emittenten`, Barriere und Spread prüfen |
| 6 Sentiment | Claude | Bigdata.com, nur für die Finalisten |
| 7 Report | Claude | Kandidaten, Beobachtungsliste, Rückschau mit SPY-Vergleich, Kontrolle |

Reihenfolge der Filter: billig vor teuer. Knock-out-Check vor Sentiment, damit kein Guthaben für nicht
handelbare Titel verbraucht wird.

## 3. Trade-Setup

- **Einstieg:** Limit am oberen Rand der Pullback-Zone, gültig `setup.einstieg_gueltig_handelstage` Handelstage
  ab Pick-Datum. Nicht gefüllt = `nicht_ausgeloest`.
- **Stop:** unter dem nächsten Support und mindestens `setup.stop_min_atr_unter_einstieg` ATR unter dem Einstieg.
- **Ziel:** nächster Widerstand aus der 250-Tage-Level-Historie; ohne Widerstand Measured Move.
- **CRV** = (Ziel − Einstieg) / (Einstieg − Stop) am Einstieg, mindestens `setup.crv_min`.
- **Hebel** = `max_verlust_pct` ÷ Stop-Abstand in %, gerundet ab, begrenzt auf `hebel_min`–`hebel_max`.
  ADX unter 20: höchstens `adx_unter_20_hebel_max`. ADX unter 20 und ATR % ab `adx_unter_20_und_atr_pct_ab`: kein Trade.
  Liegt der Hebel unter `hebel_min`, ist der Titel nicht handelbar.
- **Klumpenrisiko:** höchstens `ausgabe.max_kandidaten_pro_sektor` Kandidat je Sektor.

## 4. Produkt (Trade Republic)

- Knock-out Long eines Emittenten aus `produkt.emittenten`.
- KO-Barriere mindestens `produkt.barriere_min_atr_unter_stop` ATR unter dem Stop. Die Barriere ist nur
  Lückenschutz; der Stop ist eine Stop-Loss-Order (laut Flo in der App verfügbar).
- Spread höchstens `produkt.spread_max_pct` %, gemessen während der US-Handelszeit.
- Der Report nennt je Kandidat: WKN, Emittent, Barriere, Hebel, Spread, Gewinn und Verlust in Euro für einen
  Beispieleinsatz nach Gebühren (`produkt.gebuehr_pro_order_eur` je Order).
- Findet sich kein passendes Produkt, nennt der Report Hebel und Barriere, und Flo wählt in der App.

## 5. Buchung (Ergebnis-Log)

`data/picks.jsonl`, eine Zeile pro Pick, Picks werden nie gelöscht. Nur `ergebnis` wird von
`tools/buchen.py` aus den Kursen in `data/kurse/` neu berechnet, damit jede Buchung reproduzierbar ist.

Regeln (Werte in `buchung`):
- Stop: Tagestief ≤ Stop = gestoppt zum Stop; öffnet der Kurs schon darunter, zum Eröffnungskurs.
- Ziel: Tageshoch ≥ untere Grenze der Zielzone = erreicht; bei Lücke nach oben zum Eröffnungskurs.
- Stop und Ziel am selben Tag: zählt als Stop (Reihenfolge in der Kerze unbekannt).
- Am Tag der Limit-Füllung zählt nur der Stop.
- Zeitstopp nach `zeitstopp_handelstage` Handelstagen zum Schlusskurs.
- Markt-Einstieg (nur Altfälle): Bewertung ab dem Handelstag nach dem Pick.

Status: `wartet_auf_einstieg`, `nicht_ausgeloest`, `offen`, `ziel_erreicht`, `stop_erreicht`, `zeitstopp`.

### Felder eines Picks

| Feld | Inhalt |
| --- | --- |
| `pick_id` | `JJJJ-MM-TT-TICKER` |
| `datum`, `quelle`, `zaehlt` | Pick-Datum, erzeugendes System, zählt für die Statistik ja/nein |
| `ticker`, `name`, `sektor` | Stammdaten |
| `einstieg` | `{"typ":"limit","zone":[von,bis]}` oder Altfall `{"typ":"markt","preis":x}` |
| `ziel`, `stop` | Zielzone `[von,bis]`, Stop-Kurs |
| `hebel_vorschlag`, `crv`, `indikatoren` | Werte zum Pick-Zeitpunkt |
| `produkt` | WKN, Emittent, Barriere, Spread (ab Version 2.0) |
| `ergebnis` | wird nur von `tools/buchen.py` geschrieben |

## 6. Auswertung

Erst ab `auswertung.start_ab_abgeschlossenen_picks` abgeschlossenen, zählenden Picks. Gruppen
(ADX-Klasse, CRV-Klasse, Pool, Sektor) erst ab `auswertung.min_faelle_pro_gruppe` Fällen. Regeländerungen nur
als Vorschlag, Flo bestätigt. Jede Rückschau zeigt die Bewegung von SPY im selben Zeitraum.

## 7. Changelog

| Datum | Änderung | Grund |
| --- | --- | --- |
| 2026-12-04 | Version 2.0-Entwurf: ein System statt zwei, Ergebnis-Log mit festen Buchungsregeln, Hebel aus Stop, CRV ≥ 2, Knock-out-Check für Trade Republic | Audit vom 04.12.2026 |
