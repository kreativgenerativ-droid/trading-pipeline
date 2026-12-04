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
| 1 Pool | Skript | Sektor-ETF-Stärke relativ zu SPY (`pool.rs_kurz_tage`, `pool.rs_lang_tage`); Pool A etablierte Stärke, Pool B Wendepunkt; je Sektor die `pool.titel_pro_sektor` größten Werte aus `config/universum.csv` |
| 2 Earnings | Claude + Skript | unter `earnings.hart_ausschliessen_unter_tagen` raus, sonst Hinweis im Fenster |
| 3 Technik | Skript | alle Kriterien aus `technik` (MACD über Signal, Histogramm und RSI steigend, Kurs ≥ SMA20, Trendlinie) |
| 4 Setup | Skript | Einstiegszone (Limit), Ziel aus 250-Tage-Levels oder Measured Move, Stop, CRV, Hebel |
| 5 Knock-out | Claude | Produkt eines Emittenten aus `produkt.emittenten`, Barriere und Spread prüfen |
| 6 Sentiment | Claude | Bigdata.com, nur für die Finalisten |
| 7 Report | Skript + Claude | `tools/report.py` schreibt Report und trägt Picks ein; Claude legt ihn als Doc an |

Wie Claude die Schritte ausführt (Datenabruf, Abruflimit, Dateien), steht in [ROUTINE.md](ROUTINE.md).

### Pool im Detail

- **Pool A:** Sektoren mit relativer Stärke über `rs_lang_tage` > 0, die `sektoren_pool_a` stärksten.
- **Pool B:** Sektoren mit relativer Stärke über `rs_lang_tage` ≤ 0, aber über `rs_kurz_tage` > 0, die
  `sektoren_pool_b` stärksten nach kurzer Frist. Pool B muss zusätzlich über dem SMA20 schließen.
- EPS-Revisionen und Kurszielanhebungen sind kein Filter, sondern Kontext im Report (Claude, `kontext.json`).
- Das Universum (`config/universum.csv`) ist eine gepflegte Liste der größten Werte je Sektor, quartalsweise prüfen.

Reihenfolge der Filter: billig vor teuer. Knock-out-Check vor Sentiment, damit kein Guthaben für nicht
handelbare Titel verbraucht wird.

## 3. Trade-Setup

- **Einstieg:** Pullback-Zone von Schlusskurs − `zone_unten_atr` ATR bis Schlusskurs − `zone_oben_atr` ATR.
  Limit am oberen Rand, gültig `setup.einstieg_gueltig_handelstage` Handelstage ab Pick-Datum (erster Werktag
  nach dem Stichtag). Nicht gefüllt = `nicht_ausgeloest`.
- **Stop:** das Tiefere aus „nächster Support (höchstes Pivot-Tief der letzten `support_lookback_tage` unter dem
  Einstieg) minus `stop_puffer_unter_support_atr` ATR“ und „Einstieg minus `stop_min_atr_unter_einstieg` ATR“.
- **Ziel:** nächster Widerstand über dem aktuellen Kurs aus der Level-Historie (Pivot-Hochs der letzten
  `level_lookback_tage`, gebündelt innerhalb `level_toleranz_atr` ATR). Zielzone = Level minus
  `zielzone_breite_atr` ATR bis Level. Ohne Widerstand Measured Move: Hoch der letzten
  `measured_move_lookback_tage` plus Spanne × `measured_move_faktor`.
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
| 2026-12-04 | Phase 2/3: Pool, Zonen, Level und Measured Move konkret definiert; Skripte screening.py, report.py, kurse_import.py; ROUTINE.md | Umsetzung |
| 2026-12-04 | Version 2.0-Entwurf: ein System statt zwei, Ergebnis-Log mit festen Buchungsregeln, Hebel aus Stop, CRV ≥ 2, Knock-out-Check für Trade Republic | Audit vom 04.12.2026 |
