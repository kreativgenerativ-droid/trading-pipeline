"""Walk-forward-Backtest der Screening-Regeln (config/regeln.json) mit Wochenlaeufen.

Aufruf:  python tools/backtest.py [--von 2022-01-07] [--bis 2026-11-27]
Ergebnis: data/backtest/ergebnis/{laeufe.jsonl, alle_titel.jsonl, zusammenfassung.json}

Strikt point-in-time:
- Jeder Lauf sieht nur Kerzen bis zum Stichtag (letzter Handelstag der Woche, wie der Montagslauf),
  und davon nur die letzten pool.historie_handelstage (wie der echte Abruf).
- Sektor-Ranking, Technik, Setup, Stufen und Auswahl laufen ueber genau den Code aus tools/screening.py.
- Earnings: geschaetzte Termine aus tools/backtest_earnings.py (Termine werden i. d. R. Wochen vorher
  angekuendigt, deshalb gilt der naechste Termin am Stichtag als bekannt).
- Buchung ueber tools/buchen.py ab dem ersten Handelstag nach dem Stichtag (Limit gueltig 5 Tage,
  Stop intraday, Stop vor Ziel am selben Tag, Luecken zum Eroeffnungskurs).

Bekannte Verzerrung: Universum = heutige Liste (Survivorship), siehe Ergebnis-Doc.
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
from datetime import date
from pathlib import Path

import buchen
import screening

ROOT = Path(__file__).resolve().parent.parent
BT = ROOT / "data" / "backtest"
KOSTEN_PCT = 1.0  # Spread + 2 x 1 EUR Gebuehr auf 500 EUR, grob, je Trade auf den Hebel-Ertrag

_CACHE: dict[str, list[dict]] = {}


def kurse(ticker: str) -> list[dict]:
    if ticker not in _CACHE:
        p = BT / "kurse" / f"{ticker}.csv"
        if not p.exists():
            _CACHE[ticker] = []
        else:
            with p.open() as f:
                _CACHE[ticker] = sorted(({"datum": r["datum"], **{k: float(r[k]) for k in ("open", "high", "low", "close")}}
                                         for r in csv.DictReader(f)), key=lambda r: r["datum"])
    return _CACHE[ticker]


def stichtage(von: str, bis: str) -> list[str]:
    """Letzter Handelstag jeder Kalenderwoche (SPY-Kalender)."""
    tage = [b["datum"] for b in kurse("SPY") if von <= b["datum"] <= bis]
    out = []
    for i, d in enumerate(tage):
        if i + 1 == len(tage) or date.fromisoformat(tage[i + 1]).isocalendar()[:2] != date.fromisoformat(d).isocalendar()[:2]:
            out.append(d)
    return out


def earnings_am(stichtag: str, termine: dict[str, list[str]]) -> dict:
    out = {}
    for t, liste in termine.items():
        naechster = next((d for d in liste if d >= stichtag), None)
        if naechster is None or (date.fromisoformat(naechster) - date.fromisoformat(stichtag)).days > 60:
            out[t] = "keiner"
        else:
            out[t] = naechster
    return out


def buche_varianten(e: dict, pick_datum: str, regeln: dict, varianten: dict[str, dict]) -> dict:
    st = e["setup"]
    pick = {"datum": pick_datum, "einstieg": {"typ": "limit", "zone": st["einstieg"]["zone"]},
            "stop": st["stop"], "ziel": st["ziel"]}
    bars = kurse(e["ticker"])
    out = {}
    for name, r in varianten.items():
        erg = buchen.buche(pick, bars, r)
        if erg.get("status") in ("ziel_erreicht", "stop_erreicht", "zeitstopp"):
            ein = erg["einstieg_preis"]
            risiko = ein - st["stop"]
            erg["r"] = round((erg["ausstieg_preis"] - ein) / risiko, 3) if risiko > 0 else None
            hebel = st["hebel"] or 0
            erg["hebel"] = hebel
            erg["hebel_pct"] = round(max(-100.0, hebel * erg["bewegung_pct"]) - KOSTEN_PCT, 2)
        out[name] = erg
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--von", default="2022-01-03")
    ap.add_argument("--bis", default="2026-12-04")
    ap.add_argument("--set", action="append", default=[], help="Regel ueberschreiben, z. B. setup.stop_min_atr_unter_einstieg=2.5")
    ap.add_argument("--tag", default="", help="Ausgabeordner ergebnis_<tag> fuer Varianten")
    a = ap.parse_args()

    regeln = buchen.lade_regeln()
    for s in a.set:
        pfad, wert = s.split("=", 1)
        *vorne, letzt = pfad.split(".")
        ziel = regeln
        for k in vorne:
            ziel = ziel[k]
        ziel[letzt] = json.loads(wert)
    n_hist = regeln["pool"]["historie_handelstage"]
    # point-in-time: screening sieht nur die letzten n_hist Kerzen bis zum Stichtag
    aktueller = {"stichtag": None}

    def lade_pit(ticker: str, ordner=None) -> list[dict]:
        bars = [b for b in kurse(ticker) if b["datum"] <= aktueller["stichtag"]]
        return bars[-n_hist:]

    screening.lade_kurse = lade_pit

    varianten = {}
    for tage in (5, 10, 20):
        r = copy.deepcopy(regeln)
        r["buchung"]["zeitstopp_handelstage"] = tage
        varianten[f"halten_{tage}"] = r

    termine = json.loads((BT / "earnings_erkannt.json").read_text())
    aus = BT / ("ergebnis_" + a.tag if a.tag else "ergebnis")
    aus.mkdir(parents=True, exist_ok=True)
    f_laeufe = (aus / "laeufe.jsonl").open("w")
    f_titel = (aus / "alle_titel.jsonl").open("w")
    spy_tage = [b["datum"] for b in kurse("SPY")]

    for stichtag in stichtage(a.von, a.bis):
        aktueller["stichtag"] = stichtag
        sek = screening.sektoren(regeln, stichtag)
        erg = screening.titel(regeln, stichtag, sek["pool_titel"], earnings_am(stichtag, termine))
        i = spy_tage.index(stichtag)
        pick_datum = spy_tage[i + 1] if i + 1 < len(spy_tage) else None
        lauf = {"stichtag": stichtag, "pick_datum": pick_datum,
                "pool_a": [z["etf"] for z in sek["sektoren"] if z.get("pool") == "A"],
                "pool_b": [z["etf"] for z in sek["sektoren"] if z.get("pool") == "B"],
                "kandidaten": erg["kandidaten"], "stufen": erg["stufen"], "beobachtung": erg["beobachtung"]}
        f_laeufe.write(json.dumps(lauf) + "\n")
        for e in erg["titel"]:
            if e["status"] == "keine_daten":
                continue
            zeile = {"stichtag": stichtag, "ticker": e["ticker"], "sektor": e["sektor"], "pool": e["pool"],
                     "status": e["status"], "stufe": e.get("stufe"), "gesperrt": e["gesperrt"], "punkte": e["punkte"],
                     "kriterien": e["kriterien"], "erfuellt": e["erfuellt"], "werte": {k: v for k, v in e["werte"].items() if k != "trendlinie"},
                     "earnings": e["earnings"], "gruende": e["gruende"][:3],
                     "setup": {k: e["setup"][k] for k in ("einstieg", "ziel", "ziel_quelle", "stop", "risiko_pct", "chance_pct", "crv", "hebel", "kein_trade")}}
            if pick_datum and e["setup"]["risiko_pct"] and e["setup"]["risiko_pct"] > 0:
                zeile["buchung"] = buche_varianten(e, pick_datum, regeln, varianten)
            f_titel.write(json.dumps(zeile) + "\n")
        if not a.tag:
            print(stichtag, lauf["kandidaten"], flush=True)
    f_laeufe.close()
    f_titel.close()


if __name__ == "__main__":
    main()
