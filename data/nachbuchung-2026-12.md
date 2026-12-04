# Nachbuchung der Altfälle (04.12.2026)

Alle Picks mit vollständigem Einstieg, Ziel und Stop aus beiden alten Systemen wurden in `picks.jsonl`
übernommen und mit den Regeln aus `config/regeln.json` neu gebucht (Stop und Ziel intraday).
Kurse: Twelve Data, Tageskerzen, abgerufen am 04.12.2026.

## Ergebnis

| Pick | Quelle | Status | Datum | Bewegung | Anmerkung |
| --- | --- | --- | --- | --- | --- |
| MPC 15.09. | altes Screening | Ziel | 08.10. | +9,4 % | im alten Log nie gebucht |
| XOM 15.09. | altes Screening | Stop | 21.09. | −6,1 % | |
| CVX 15.09. | altes Screening | Stop | 18.09. | −4,0 % | |
| META 22.09. | Six-Agent | Ziel | 24.09. | +3,1 % | im Log seit 13.10. „offen“ |
| NVDA 22.09. | Six-Agent | Ziel | 28.09. | +1,1 % | intraday; per Schlusskurs erst 01.10. |
| INTC 22.09. | Six-Agent | Ziel | 24.09. | +3,1 % | |
| MO 17.11. | altes Screening | Stop | 19.11. | −3,9 % | per Schlusskurs erst 23.11. |
| COST 17.11. | altes Screening | nicht ausgelöst | | | Zone nie erreicht |
| KO 17.11. | altes Screening | offen | seit 19.11. | −1,4 % | Stand 03.12. |
| HWM 01.12. | altes Screening | wartet auf Einstieg | | | Zone bis 05.12. gültig |
| AMD 22.09. | Six-Agent, Test | Ziel | 06.10. | +7,2 % | zählt nicht |
| AAL 22.09. | Six-Agent, Test | Stop | 24.09. | −2,9 % | zählt nicht; altes Log sagte 01.10. |
| COIN 22.09. | Six-Agent, Test | Stop | 07.10. | −10,5 % | zählt nicht |

**Bilanz der 7 zählenden, abgeschlossenen Picks:** 4 Treffer (57 %), Schnitt +0,37 % Kursbewegung je Trade.
Mit der jeweils unteren Hebel-Grenze gerechnet ergibt das im Schnitt −0,4 % je Trade, noch ohne Spread und
Gebühren. Bisher gibt es also keinen messbaren Vorteil; bei n=7 ist das aber auch kein Gegenbeweis.

## Nicht übernommen

Diese Picks des alten Screenings lassen sich nicht nachbuchen, weil das alte Log Einstieg, Ziel und Stop
nach einer Woche überschrieben hat: NVDA, MPC und CSX (06.10.), CCI, MA und AMT (13.10.), AXP und UNH (~20.10.),
SLB und JNJ (~27.10.), MAR und SCHW (03./04.11.), HWM (10.11.). Ebenso der TMO-Fall (Ende September).
Bei Bedarf lassen sich die Werte aus den alten Wochendokumenten (Artifacts) nachtragen.
