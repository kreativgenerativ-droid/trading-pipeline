"""Woechentliches Screening, Schritte 1, 3 und 4 aus SPEC.md. Alle Zahlen aus config/regeln.json.

Aufruf (Reihenfolge im Wochenlauf):
  python tools/screening.py abrufplan              # welche Ticker mit welcher outputsize abzurufen sind (Sektor-ETFs + SPY)
  python tools/screening.py sektoren               # Sektor-Ranking, Pool A/B, danach Abrufplan fuer die Pool-Titel
  python tools/screening.py titel [--earnings f]   # Technik, Setup, Hebel -> data/laeufe/<stichtag>/screening.json

--stichtag JJJJ-MM-TT: letzter vollstaendiger Handelstag (Default: letzte Kerze von SPY).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import date
from pathlib import Path

import indikatoren as ind
from buchen import lade_kurse, lade_regeln

ROOT = Path(__file__).resolve().parent.parent
LAEUFE = ROOT / "data" / "laeufe"


# ---------------------------------------------------------------- Hilfen

def lade_universum(regeln: dict) -> list[dict]:
    with (ROOT / regeln["universum"]["datei"]).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def bis_stichtag(bars: list[dict], stichtag: str) -> list[dict]:
    return [b for b in bars if b["datum"] <= stichtag]


def rendite(bars: list[dict], tage: int) -> float | None:
    if len(bars) <= tage:
        return None
    return (bars[-1]["close"] / bars[-1 - tage]["close"] - 1) * 100


def r2(x):
    return None if x is None else round(x, 2)


def handelstage_fehlen(ticker: str, stichtag: str, soll: int) -> int:
    """Wie viele Kerzen fuer `ticker` abzurufen sind, damit `soll` Tage bis zum Stichtag vorliegen."""
    bars = lade_kurse(ticker)
    if len(bars) < soll:
        return soll
    letzte = bars[-1]["datum"]
    if letzte >= stichtag:
        return 0
    werktage = sum(1 for o in range(date.fromisoformat(letzte).toordinal() + 1, date.fromisoformat(stichtag).toordinal() + 1)
                   if date.fromordinal(o).weekday() < 5)
    return min(soll, werktage + 3)


def abrufplan(ticker: list[str], stichtag: str, soll: int) -> list[dict]:
    plan = []
    for t in ticker:
        n = handelstage_fehlen(t, stichtag, soll)
        if n:
            plan.append({"symbol": t, "outputsize": n})
    return plan


def lauf_ordner(stichtag: str) -> Path:
    p = LAEUFE / stichtag
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------- Schritt 1: Sektoren und Pool

def sektoren(regeln: dict, stichtag: str) -> dict:
    u, pool = regeln["universum"], regeln["pool"]
    spy = bis_stichtag(lade_kurse(u["benchmark"]), stichtag)
    zeilen = []
    for sektor, etf in u["sektor_etfs"].items():
        bars = bis_stichtag(lade_kurse(etf), stichtag)
        if not bars or bars[-1]["datum"] != stichtag:
            zeilen.append({"sektor": sektor, "etf": etf, "fehlt": True})
            continue
        k, l = pool["rs_kurz_tage"], pool["rs_lang_tage"]
        zeilen.append({
            "sektor": sektor, "etf": etf,
            "rs_kurz": r2(rendite(bars, k) - rendite(spy, k)),
            "rs_lang": r2(rendite(bars, l) - rendite(spy, l)),
        })
    ok = [z for z in zeilen if not z.get("fehlt")]
    a = sorted([z for z in ok if z["rs_lang"] > 0], key=lambda z: -z["rs_lang"])[:pool["sektoren_pool_a"]]
    b = sorted([z for z in ok if z["rs_lang"] <= 0 and z["rs_kurz"] > 0], key=lambda z: -z["rs_kurz"])[:pool["sektoren_pool_b"]]
    for z in zeilen:
        z["pool"] = "A" if z in a else "B" if z in b else None
    uni = lade_universum(regeln)
    titel = []
    for z in a + b:
        for row in [r for r in uni if r["sektor"] == z["sektor"]][:pool["titel_pro_sektor"]]:
            titel.append({**row, "pool": z["pool"]})
    return {"stichtag": stichtag, "sektoren": zeilen, "pool_titel": titel,
            "abrufplan": abrufplan([t["ticker"] for t in titel], stichtag, pool["historie_handelstage"])}


# ---------------------------------------------------------------- Schritt 3: Technik

def trendlinie(close: list[float], fenster: int, lookback: int) -> dict:
    """Aufwaertstrendlinie durch die letzten zwei Pivot-Tiefs; fallen diese, Ausbruch ueber die
    fallende Linie durch die letzten zwei Pivot-Hochs. Nur Orientierung (2-Punkte-Methode)."""
    start = max(0, len(close) - lookback)
    teil = close[start:]
    tiefs = ind.pivots(teil, fenster, "tief")
    hochs = ind.pivots(teil, fenster, "hoch")
    jetzt = len(teil) - 1

    def linie(i1, i2):
        return teil[i2] + (teil[i2] - teil[i1]) / (i2 - i1) * (jetzt - i2)

    if len(tiefs) >= 2 and teil[tiefs[-1]] > teil[tiefs[-2]]:
        wert = linie(tiefs[-2], tiefs[-1])
        return {"art": "aufwaerts", "wert": r2(wert), "ok": teil[-1] >= wert}
    if len(hochs) >= 2 and teil[hochs[-1]] < teil[hochs[-2]]:
        wert = linie(hochs[-2], hochs[-1])
        return {"art": "ausbruch_fallend", "wert": r2(wert), "ok": teil[-1] > wert}
    return {"art": "keine", "wert": None, "ok": False}


def level_historie(bars: list[dict], atr_wert: float, s: dict) -> list[float]:
    """Widerstaende: Pivot-Hochs der letzten level_lookback_tage, innerhalb level_toleranz_atr gebuendelt."""
    teil = bars[-s["level_lookback_tage"]:]
    hochs = [teil[i]["high"] for i in ind.pivots([b["high"] for b in teil], s["level_pivot_fenster_tage"], "hoch")]
    level: list[list[float]] = []
    for h in sorted(hochs):
        if level and h - level[-1][-1] <= s["level_toleranz_atr"] * atr_wert:
            level[-1].append(h)
        else:
            level.append([h])
    return [max(g) for g in level]


def technik(bars: list[dict], regeln: dict, pool: str) -> dict:
    t, ip = regeln["technik"], regeln["indikatoren"]
    c = [b["close"] for b in bars]
    h = [b["high"] for b in bars]
    lo = [b["low"] for b in bars]
    linie, sig, hist = ind.macd(c, *ip["macd"])
    rsi = ind.rsi(c, ip["rsi"])
    sma20 = ind.sma(c, ip["sma"])
    atr = ind.atr(h, lo, c, ip["atr"])
    adx, pdi, mdi = ind.adx(h, lo, c, ip["adx"])
    bb = ind.bollinger_breite(c, *ip["bollinger"])
    tl = trendlinie(c, t["trendlinie"]["pivot_fenster_tage"], t["trendlinie"]["lookback_tage"])

    krit = {
        "macd_ueber_signal": linie[-1] is not None and sig[-1] is not None and linie[-1] > sig[-1],
        "macd_hist_steigend": ind.steigend(hist, t["macd_hist_steigend_tage"]),
        "rsi_steigend": ind.steigend(rsi, t["rsi_steigend_tage"]),
        "kurs_ueber_sma20": sma20[-1] is not None and (c[-1] > sma20[-1] if pool == "B" and t["pool_b_muss_ueber_sma20_schliessen"] else c[-1] >= sma20[-1]),
        "trendlinie": tl["ok"],
    }
    tiefs = ind.pivots(c[-45:], 2, "tief")
    return {
        "kriterien": krit,
        "erfuellt": sum(krit.values()),
        "werte": {
            "close": c[-1], "sma20": r2(sma20[-1]), "rsi14": r2(rsi[-1]), "macd": r2(linie[-1]), "macd_signal": r2(sig[-1]),
            "macd_hist": r2(hist[-1]), "atr14": r2(atr[-1]), "atr_pct": r2(atr[-1] / c[-1] * 100) if atr[-1] else None,
            "adx14": r2(adx[-1]), "plus_di": r2(pdi[-1]), "minus_di": r2(mdi[-1]), "bb_breite_pct": r2(bb[-1]),
            "trendlinie": tl,
            "atr_abstand_swing_tief": r2((c[-1] - c[-45:][tiefs[-1]]) / atr[-1]) if tiefs and atr[-1] else None,
        },
    }


# ---------------------------------------------------------------- Schritt 4: Setup und Hebel

def setup(bars: list[dict], werte: dict, regeln: dict) -> dict:
    s, r, p = regeln["setup"], regeln["risiko"], regeln["produkt"]
    c, a = werte["close"], werte["atr14"]
    zone = [round(c - s["zone_unten_atr"] * a, 2), round(c - s["zone_oben_atr"] * a, 2)]
    einstieg = zone[1]

    # Stop: unter dem naechsten Support (hoechstes Pivot-Tief unter dem Einstieg) und mind. x ATR unter Einstieg
    teil = bars[-s["support_lookback_tage"]:]
    tiefs = [teil[i]["low"] for i in ind.pivots([b["low"] for b in teil], s["level_pivot_fenster_tage"], "tief")]
    supports = [x for x in tiefs if x < einstieg]
    support = max(supports) if supports else None
    stop_kandidaten = [einstieg - s["stop_min_atr_unter_einstieg"] * a]
    if support is not None:
        stop_kandidaten.append(support - s["stop_puffer_unter_support_atr"] * a)
    stop = round(min(stop_kandidaten), 2)

    # Ziel: naechster Widerstand ueber dem Einstieg, sonst Measured Move
    # Nur Widerstaende ueber dem aktuellen Kurs; ein Level zwischen Einstieg und Kurs ist schon ueberwunden
    level = [x for x in level_historie(bars, a, s) if x > max(c, einstieg + s["zielzone_breite_atr"] * a)]
    if level:
        oben = min(level)
        quelle = "level_historie"
    else:
        mm = bars[-s["measured_move_lookback_tage"]:]
        hoch, tief = max(b["high"] for b in mm), min(b["low"] for b in mm)
        oben = hoch + (hoch - tief) * s["measured_move_faktor"]
        quelle = "measured_move"
    ziel = [round(oben - s["zielzone_breite_atr"] * a, 2), round(oben, 2)]

    risiko_pct = (einstieg - stop) / einstieg * 100
    chance_pct = (ziel[0] - einstieg) / einstieg * 100
    crv = chance_pct / risiko_pct if risiko_pct > 0 else 0.0

    hebel = math.floor(r["max_verlust_pct"] / risiko_pct) if risiko_pct > 0 else 0
    hebel = min(hebel, r["hebel_max"])
    hinweise = []
    adx, atr_pct = werte["adx14"], werte["atr_pct"]
    kein_trade = None
    if adx is not None and adx < 20:
        if atr_pct is not None and atr_pct >= r["adx_unter_20_und_atr_pct_ab"]:
            kein_trade = f"ADX {adx} unter 20 bei ATR {atr_pct} %"
        hebel = min(hebel, r["adx_unter_20_hebel_max"])
        hinweise.append("ADX unter 20: Trend noch nicht etabliert, Hebel gedeckelt")
    if hebel < r["hebel_min"]:
        kein_trade = kein_trade or f"Hebel {hebel} unter Minimum {r['hebel_min']} (Stop {risiko_pct:.1f} % entfernt)"

    # Knock-out: Barriere grob = Einstieg * (1 - 1/Hebel); muss mind. x ATR unter dem Stop liegen
    barriere_max = round(stop - p["barriere_min_atr_unter_stop"] * a, 2)
    barriere_typisch = round(einstieg * (1 - 1 / hebel), 2) if hebel else None
    einsatz, geb = p["beispiel_einsatz_eur"], p["gebuehr_pro_order_eur"]
    return {
        "einstieg": {"typ": "limit", "zone": zone},
        "ziel": ziel, "ziel_quelle": quelle, "stop": stop, "support": r2(support),
        "risiko_pct": r2(risiko_pct), "chance_pct": r2(chance_pct), "crv": r2(crv),
        "hebel": hebel, "kein_trade": kein_trade, "hinweise": hinweise,
        "knockout": {"barriere_hoechstens": barriere_max, "barriere_bei_hebel": barriere_typisch},
        "beispiel_eur": {
            "einsatz": einsatz,
            "gewinn_am_ziel": round(einsatz * hebel * chance_pct / 100 - 2 * geb, 2),
            "verlust_am_stop": round(-einsatz * hebel * risiko_pct / 100 - 2 * geb, 2),
            "hinweis": "ohne Spread und Aufgeld; Spread kommt aus dem Produkt-Check",
        },
    }


def earnings_pruefung(ticker: str, earnings: dict, stichtag: str, regeln: dict) -> dict:
    e = regeln["earnings"]
    termin = earnings.get(ticker)
    if termin is None:
        return {"termin": None, "status": "unbekannt"}
    if termin == "keiner":
        return {"termin": None, "status": "keiner_im_fenster"}
    tage = (date.fromisoformat(termin) - date.fromisoformat(stichtag)).days
    if 0 <= tage < e["hart_ausschliessen_unter_tagen"]:
        status = "ausschluss"
    elif e["hinweis_tage_von"] <= tage <= e["hinweis_tage_bis"]:
        status = "hinweis"
    else:
        status = "ok"
    return {"termin": termin, "tage": tage, "status": status}


AUSLOESER = {
    "macd_ueber_signal": "MACD kreuzt über die Signallinie",
    "macd_hist_steigend": "MACD-Histogramm steigt 3 Tage in Folge",
    "rsi_steigend": "RSI steigt 3 Tage in Folge",
    "kurs_ueber_sma20": "Kurs schließt über SMA20",
    "trendlinie": "Kurs schließt über der Trendlinie",
}


def titel(regeln: dict, stichtag: str, pool_titel: list[dict], earnings: dict) -> dict:
    aus = regeln["ausgabe"]
    ergebnisse = []
    for t in pool_titel:
        bars = bis_stichtag(lade_kurse(t["ticker"]), stichtag)
        eintrag = {"ticker": t["ticker"], "name": t["name"], "sektor": t["sektor"], "pool": t["pool"]}
        if len(bars) < regeln["pool"]["min_kerzen"] or bars[-1]["datum"] != stichtag:
            ergebnisse.append({**eintrag, "status": "keine_daten", "grund": f"{len(bars)} Kerzen, letzte {bars[-1]['datum'] if bars else '-'}"})
            continue
        tech = technik(bars, regeln, t["pool"])
        st = setup(bars, tech["werte"], regeln)
        ea = earnings_pruefung(t["ticker"], earnings, stichtag, regeln)
        fehlend = [k for k, v in tech["kriterien"].items() if not v]
        gruende = [AUSLOESER[k] + " (fehlt)" for k in fehlend]
        if ea["status"] == "ausschluss":
            gruende.append(f"Earnings am {ea['termin']} (in {ea['tage']} Tagen)")
        if st["crv"] is None or st["crv"] < regeln["setup"]["crv_min"]:
            gruende.append(f"CRV {st['crv']} unter {regeln['setup']['crv_min']}")
        if st["kein_trade"]:
            gruende.append(st["kein_trade"])
        status = "kandidat" if not gruende else "abgelehnt"
        ergebnisse.append({**eintrag, "status": status, "gruende": gruende, "fehlende_kriterien": fehlend,
                           "earnings": ea, **tech, "setup": st})

    # Kandidaten nach CRV, hoechstens einer je Sektor
    kandidaten, sektoren_belegt = [], set()
    for e in sorted([e for e in ergebnisse if e["status"] == "kandidat"], key=lambda e: -e["setup"]["crv"]):
        if len(kandidaten) >= aus["max_kandidaten"]:
            e["status"] = "reserve"
            continue
        if e["sektor"] in sektoren_belegt and len([k for k in kandidaten if k["sektor"] == e["sektor"]]) >= aus["max_kandidaten_pro_sektor"]:
            e["status"] = "reserve"
            e["gruende"] = [f"Sektor {e['sektor']} schon belegt"]
            continue
        kandidaten.append(e)
        sektoren_belegt.add(e["sektor"])

    # Beobachtungsliste: genau ein fehlender Ausloeser, sonst alles erfuellt
    beobachtung = []
    if len(kandidaten) < aus["beobachtungsliste_auffuellen_bis"]:
        nahe = [e for e in ergebnisse if e["status"] in ("abgelehnt", "reserve") and len(e.get("gruende", [])) == 1]
        nahe.sort(key=lambda e: (-(e["setup"]["crv"] or 0)))
        for e in nahe[: aus["beobachtungsliste_auffuellen_bis"] - len(kandidaten)]:
            e["status"] = "beobachtung"
            e["ausloeser"] = e["gruende"][0].replace(" (fehlt)", "")
            beobachtung.append(e)

    return {"stichtag": stichtag, "regeln_version": regeln["version"],
            "kandidaten": [e["ticker"] for e in kandidaten],
            "beobachtung": [e["ticker"] for e in beobachtung],
            "titel": ergebnisse}


# ---------------------------------------------------------------- CLI

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("schritt", choices=["abrufplan", "sektoren", "titel"])
    ap.add_argument("--stichtag")
    ap.add_argument("--earnings", type=Path, help="JSON {ticker: 'JJJJ-MM-TT' | 'keiner'}")
    a = ap.parse_args()
    regeln = lade_regeln()
    u = regeln["universum"]
    basis = [u["benchmark"]] + list(u["sektor_etfs"].values())

    if a.schritt == "abrufplan":
        stichtag = a.stichtag or ""
        if not stichtag:
            from kurse_import import letzter_abgeschlossener_tag
            stichtag = letzter_abgeschlossener_tag()
        print(json.dumps({"stichtag": stichtag, "abrufplan": abrufplan(basis, stichtag, regeln["pool"]["rs_lang_tage"] + 5)}, indent=1))
        return

    stichtag = a.stichtag or lade_kurse(u["benchmark"])[-1]["datum"]
    ordner = lauf_ordner(stichtag)
    if a.schritt == "sektoren":
        erg = sektoren(regeln, stichtag)
        (ordner / "sektoren.json").write_text(json.dumps(erg, ensure_ascii=False, indent=1), encoding="utf-8")
        for z in sorted(erg["sektoren"], key=lambda z: -(z.get("rs_lang") or -999)):
            print(f"{z['etf']:5} {z['sektor']:24} rs{regeln['pool']['rs_kurz_tage']}={z.get('rs_kurz')} rs{regeln['pool']['rs_lang_tage']}={z.get('rs_lang')} pool={z.get('pool')}")
        print(json.dumps({"abrufplan": erg["abrufplan"]}, indent=1))
        return

    sek = json.loads((ordner / "sektoren.json").read_text(encoding="utf-8"))
    earnings = json.loads(a.earnings.read_text(encoding="utf-8")) if a.earnings else {}
    erg = titel(regeln, stichtag, sek["pool_titel"], earnings)
    (ordner / "screening.json").write_text(json.dumps(erg, ensure_ascii=False, indent=1), encoding="utf-8")
    for e in erg["titel"]:
        crv = e.get("setup", {}).get("crv")
        print(f"{e['ticker']:6} {e['status']:12} krit={e.get('erfuellt')} crv={crv} {'; '.join(e.get('gruende', []) or [e.get('grund', '')])}")
    print(f"Kandidaten: {erg['kandidaten']}  Beobachtung: {erg['beobachtung']}")


if __name__ == "__main__":
    main()
