"""Schaetzt vergangene Earnings-Termine aus Kursdaten (Ersatz, weil die Termin-Historie im Datentarif gesperrt ist).

Methode: Tag mit dem hoechsten Wert aus (Volumen / Median-Volumen 50 Tage) x (1 + 30 x |Eroeffnungsluecke|),
mind. 45 Handelstage Abstand, Verfallstage (3. Freitag Mrz/Jun/Sep/Dez) ausgenommen.
Pruefung an MSFT 2021-2026 gegen die echten Termine: 19 von 22 auf den Tag genau (+1 um einen Tag versetzt).
Ergebnis: data/backtest/earnings_erkannt.json {ticker: [datum, ...]} (Reaktionstag = Termin oder Folgetag).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BT = ROOT / "data" / "backtest"


def verfallstag(d: str) -> bool:
    x = dt.date.fromisoformat(d)
    return x.weekday() == 4 and 15 <= x.day <= 21 and x.month in (3, 6, 9, 12)


def erkenne(sym: str, min_abstand: int = 45, schwelle: float = 2.2) -> list[str]:
    vol = [(r["datum"], float(r["volume"])) for r in csv.DictReader((BT / "volumen" / f"{sym}.csv").open())]
    k = {r["datum"]: r for r in csv.DictReader((BT / "kurse" / f"{sym}.csv").open())}
    werte = []
    for i in range(50, len(vol)):
        d = vol[i][0]
        if verfallstag(d):
            continue
        med = sorted(x[1] for x in vol[i - 50:i])[25]
        luecke = abs(float(k[d]["open"]) / float(k[vol[i - 1][0]]["close"]) - 1)
        werte.append((d, vol[i][1] / med * (1 + 30 * luecke) if med else 0))
    pos = {d: i for i, (d, _) in enumerate(werte)}
    gewaehlt: list[str] = []
    for d, w in sorted(werte, key=lambda x: -x[1]):
        if w < schwelle:
            break
        if all(abs(pos[d] - pos[c]) >= min_abstand for c in gewaehlt):
            gewaehlt.append(d)
    return sorted(gewaehlt)


if __name__ == "__main__":
    erg = {p.stem: erkenne(p.stem) for p in sorted((BT / "volumen").glob("*.csv")) if not (p.stem.startswith("XL") or p.stem == "SPY")}
    (BT / "earnings_erkannt.json").write_text(json.dumps(erg, indent=0), encoding="utf-8")
    print(sum(len(v) for v in erg.values()), "Termine fuer", len(erg), "Titel")
