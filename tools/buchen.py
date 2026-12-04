"""Bucht Ergebnisse aller Picks in data/picks.jsonl nach den Regeln in config/regeln.json.

Aufruf:  python tools/buchen.py            -> bucht neu und schreibt data/picks.jsonl
         python tools/buchen.py --pruefen  -> nur anzeigen, nichts schreiben

Kurse kommen aus data/kurse/<TICKER>.csv (datum,open,high,low,close; Tageskerzen).
Picks werden nie geloescht. Nur das Feld "ergebnis" wird aus den Kursen neu berechnet,
damit die Buchung jederzeit reproduzierbar ist.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGELN = ROOT / "config" / "regeln.json"
PICKS = ROOT / "data" / "picks.jsonl"
KURSE = ROOT / "data" / "kurse"


def lade_regeln(pfad: Path = REGELN) -> dict:
    return json.loads(pfad.read_text(encoding="utf-8"))


def lade_kurse(ticker: str, ordner: Path = KURSE) -> list[dict]:
    pfad = ordner / f"{ticker}.csv"
    if not pfad.exists():
        return []
    with pfad.open(encoding="utf-8") as f:
        rows = [
            {"datum": r["datum"], **{k: float(r[k]) for k in ("open", "high", "low", "close")}}
            for r in csv.DictReader(f)
        ]
    return sorted(rows, key=lambda r: r["datum"])


def _pct(a: float, b: float) -> float:
    return round((b / a - 1) * 100, 2)


def buche(pick: dict, bars: list[dict], regeln: dict) -> dict:
    """Berechnet das Ergebnis eines Picks aus Tageskerzen. Reine Funktion."""
    b = regeln["buchung"]
    ein = pick["einstieg"]
    stop = float(pick["stop"])
    ziel = float(pick["ziel"][0] if b.get("ziel_trigger") == "untere_grenze_zielzone" else pick["ziel"][-1])
    zeitstopp = int(b["zeitstopp_handelstage"])

    if not bars:
        return {"status": "keine_kurse"}

    # --- Einstieg ---
    i_start = None
    if ein["typ"] == "markt":
        preis = float(ein["preis"])
        tag = pick["datum"]
        # Bewertung ab dem ersten Handelstag NACH dem Pick-Datum (Kerze des Pick-Tags ist nur teilweise bekannt)
        i_start = next((i for i, r in enumerate(bars) if r["datum"] > tag), None)
        einstieg_datum, einstieg_preis, i_eval = tag, preis, i_start
        if i_eval is None:
            return {"status": "offen", "einstieg_datum": einstieg_datum, "einstieg_preis": einstieg_preis,
                    "letzter_kurs": bars[-1]["close"], "stand": bars[-1]["datum"]}
    elif ein["typ"] == "limit":
        limit = float(ein["zone"][1])
        gueltig = int(regeln["setup"]["einstieg_gueltig_handelstage"])
        kandidaten = [i for i, r in enumerate(bars) if r["datum"] >= pick["datum"]][:gueltig]
        gefuellt = None
        for i in kandidaten:
            r = bars[i]
            if r["open"] <= limit:
                gefuellt = (i, r["open"])
                break
            if r["low"] <= limit:
                gefuellt = (i, limit)
                break
        if gefuellt is None:
            if len(kandidaten) < gueltig:
                return {"status": "wartet_auf_einstieg", "stand": bars[-1]["datum"],
                        "letzter_kurs": bars[-1]["close"]}
            return {"status": "nicht_ausgeloest", "verfallen_am": bars[kandidaten[-1]]["datum"]}
        i_fill, einstieg_preis = gefuellt
        einstieg_datum = bars[i_fill]["datum"]
        # Am Fuelltag: nur der Stop zaehlt (Reihenfolge innerhalb der Kerze unbekannt -> konservativ)
        if bars[i_fill]["low"] <= stop:
            return _ergebnis("stop_erreicht", einstieg_datum, einstieg_preis, einstieg_datum, stop, 0,
                             bars[i_fill]["high"], bars[i_fill]["low"])
        i_eval = i_fill + 1
    else:
        raise ValueError(f"unbekannter Einstiegstyp {ein['typ']}")

    hoch, tief = einstieg_preis, einstieg_preis
    tage = 0
    for r in bars[i_eval:]:
        tage += 1
        # Stop zuerst (konservativ, falls Stop und Ziel am selben Tag)
        if r["open"] <= stop:
            return _ergebnis("stop_erreicht", einstieg_datum, einstieg_preis, r["datum"], r["open"], tage,
                             max(hoch, r["high"]), min(tief, r["low"]), luecke=True)
        if r["low"] <= stop:
            return _ergebnis("stop_erreicht", einstieg_datum, einstieg_preis, r["datum"], stop, tage,
                             max(hoch, r["high"]), min(tief, r["low"]))
        if r["open"] >= ziel:
            return _ergebnis("ziel_erreicht", einstieg_datum, einstieg_preis, r["datum"], r["open"], tage,
                             max(hoch, r["high"]), min(tief, r["low"]), luecke=True)
        if r["high"] >= ziel:
            return _ergebnis("ziel_erreicht", einstieg_datum, einstieg_preis, r["datum"], ziel, tage,
                             max(hoch, r["high"]), min(tief, r["low"]))
        hoch, tief = max(hoch, r["high"]), min(tief, r["low"])
        if tage >= zeitstopp:
            return _ergebnis("zeitstopp", einstieg_datum, einstieg_preis, r["datum"], r["close"], tage, hoch, tief)

    letzter = bars[-1]
    return {
        "status": "offen", "einstieg_datum": einstieg_datum, "einstieg_preis": round(einstieg_preis, 4),
        "handelstage": tage, "stand": letzter["datum"], "letzter_kurs": letzter["close"],
        "bewegung_bisher_pct": _pct(einstieg_preis, letzter["close"]),
        "mfe_pct": _pct(einstieg_preis, hoch), "mae_pct": _pct(einstieg_preis, tief),
    }


def _ergebnis(status, e_datum, e_preis, a_datum, a_preis, tage, hoch, tief, luecke=False):
    out = {
        "status": status, "einstieg_datum": e_datum, "einstieg_preis": round(e_preis, 4),
        "ausstieg_datum": a_datum, "ausstieg_preis": round(a_preis, 4), "handelstage": tage,
        "bewegung_pct": _pct(e_preis, a_preis),
        "mfe_pct": _pct(e_preis, hoch), "mae_pct": _pct(e_preis, tief),
    }
    if luecke:
        out["kursluecke"] = True
    return out


def main(argv: list[str]) -> int:
    regeln = lade_regeln()
    picks = [json.loads(z) for z in PICKS.read_text(encoding="utf-8").splitlines() if z.strip()]
    for p in picks:
        if p.get("einstieg", {}).get("typ") in ("markt", "limit"):
            p["ergebnis"] = buche(p, lade_kurse(p["ticker"]), regeln)
            p["ergebnis"]["regeln_version"] = regeln["version"]
    for p in picks:
        e = p.get("ergebnis", {})
        print(f"{p['pick_id']:<22} {e.get('status', '-'):<20} {e.get('bewegung_pct', e.get('bewegung_bisher_pct', ''))}")
    if "--pruefen" not in argv:
        PICKS.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in picks), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
