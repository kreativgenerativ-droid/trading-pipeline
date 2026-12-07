"""Auswertung von data/backtest/ergebnis/*.jsonl -> zusammenfassung.json + Ausgabe."""
from __future__ import annotations
import json, statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import sys
E = ROOT / "data" / "backtest" / (sys.argv[1] if len(sys.argv) > 1 else "ergebnis")
FERTIG = {"ziel_erreicht", "stop_erreicht", "zeitstopp"}


def lade():
    laeufe = [json.loads(z) for z in (E / "laeufe.jsonl").open()]
    titel = [json.loads(z) for z in (E / "alle_titel.jsonl").open()]
    return laeufe, titel


def kennzahlen(trades, var):
    b = [t["buchung"][var] for t in trades if t.get("buchung") and t["buchung"][var].get("status") in FERTIG]
    if not b:
        return {"n": 0}
    r = [x["r"] for x in b if x.get("r") is not None]
    bew = [x["bewegung_pct"] for x in b]
    heb = [x["hebel_pct"] for x in b]
    gew = sum(1 for x in bew if x > 0)
    ziel = sum(1 for x in b if x["status"] == "ziel_erreicht")
    stop = sum(1 for x in b if x["status"] == "stop_erreicht")
    pos = sum(h for h in heb if h > 0); neg = -sum(h for h in heb if h < 0)
    return {"n": len(b), "ziel_pct": round(100 * ziel / len(b), 1), "stop_pct": round(100 * stop / len(b), 1),
            "zeitstopp_pct": round(100 * (len(b) - ziel - stop) / len(b), 1),
            "gewinner_pct": round(100 * gew / len(b), 1),
            "avg_r": round(st.mean(r), 3) if r else None, "median_r": round(st.median(r), 3) if r else None,
            "avg_bewegung_pct": round(st.mean(bew), 2), "avg_hebel_pct": round(st.mean(heb), 2),
            "median_hebel_pct": round(st.median(heb), 2),
            "profit_faktor": round(pos / neg, 2) if neg else None,
            "avg_tage": round(st.mean(x["handelstage"] for x in b), 1)}


def fuellquote(trades, var="halten_20"):
    b = [t["buchung"][var]["status"] for t in trades if t.get("buchung")]
    if not b:
        return None
    return round(100 * sum(1 for s in b if s in FERTIG or s == "offen") / len(b), 1)


def equity(trades, var, einsatz=500.0):
    """P&L in EUR je Trade (Einsatz 500), nach Ausstiegsdatum kumuliert. Max. Drawdown in EUR."""
    ev = []
    for t in trades:
        x = t.get("buchung", {}).get(var, {})
        if x.get("status") in FERTIG:
            ev.append((x["ausstieg_datum"], einsatz * x["hebel_pct"] / 100))
    ev.sort()
    kum = spitze = dd = 0.0
    kurve = []
    for d, p in ev:
        kum += p; spitze = max(spitze, kum); dd = min(dd, kum - spitze)
        kurve.append((d, round(kum, 2)))
    # Verlustserie
    serie = maxserie = 0
    for _, p in ev:
        serie = serie + 1 if p < 0 else 0; maxserie = max(maxserie, serie)
    return {"summe_eur": round(kum, 0), "max_drawdown_eur": round(dd, 0), "laengste_verlustserie": maxserie, "kurve": kurve}


def main():
    laeufe, titel = lade()
    kand = [t for t in titel if t["status"] == "kandidat"]
    beob = [t for t in titel if t["status"] == "beobachtung"]
    out = {"laeufe": len(laeufe),
           "laeufe_unter_3": sum(1 for l in laeufe if len(l["kandidaten"]) < 3),
           "laeufe_0": sum(1 for l in laeufe if not l["kandidaten"]),
           "kandidaten_gesamt": len(kand),
           "fuellquote_pct": fuellquote(kand)}
    for var in ("halten_5", "halten_10", "halten_20"):
        out[var] = kennzahlen(kand, var)
        eq = equity(kand, var)
        out[var].update({k: v for k, v in eq.items() if k != "kurve"})
        out[var + "_kurve"] = eq["kurve"]
    var = "halten_20"
    out["je_stufe"] = {s: kennzahlen([t for t in kand if t["stufe"] == s], var) for s in "ABC"}
    out["beobachtung"] = kennzahlen(beob, var)
    unges = [t for t in titel if not t["gesperrt"]]
    out["alle_ungesperrten"] = kennzahlen(unges, var)
    out["alle_titel_im_pool"] = kennzahlen(titel, var)
    out["gesperrte"] = kennzahlen([t for t in titel if t["gesperrt"]], var)
    # Sperren einzeln
    def sperrgrund(t):
        g = " ".join(t["gruende"])
        if "Earnings" in g: return "earnings"
        if "Hebel" in g: return "hebel_zu_klein"
        if "ADX" in g and "ATR" in g: return "adx_niedrig_atr_hoch"
        if "RSI" in g and "über" in g: return "rsi_ueber_75"
        if "weder MACD" in g: return "weder_macd_noch_sma20"
        return "sonst"
    sp = defaultdict(list)
    for t in titel:
        if t["gesperrt"]: sp[sperrgrund(t)].append(t)
    out["je_sperre"] = {k: kennzahlen(v, var) for k, v in sp.items()}
    # Kriterien: unter allen ungesperrten Titeln (Setup gueltig) Kriterium ja vs nein
    krit = {}
    for k in unges[0]["kriterien"]:
        krit[k] = {"ja": kennzahlen([t for t in unges if t["kriterien"][k]], var),
                   "nein": kennzahlen([t for t in unges if not t["kriterien"][k]], var)}
    out["kriterien"] = krit
    out["technik_erfuellt"] = {n: kennzahlen([t for t in unges if t["erfuellt"] == n], var) for n in range(0, 6)}
    def crv_band(c):
        return "<1.2" if c < 1.2 else "1.2-1.5" if c < 1.5 else "1.5-2" if c < 2 else "2-3" if c < 3 else ">=3"
    out["crv"] = {b: kennzahlen([t for t in unges if crv_band(t["setup"]["crv"]) == b], var) for b in ("<1.2", "1.2-1.5", "1.5-2", "2-3", ">=3")}
    def adx_band(t):
        a = t["werte"]["adx14"] or 0; pos = (t["werte"]["plus_di"] or 0) > (t["werte"]["minus_di"] or 0)
        return "<20" if a < 20 else "20-25" if a < 25 else ">=25 +DI" if pos else ">=25 -DI"
    out["adx"] = {b: kennzahlen([t for t in unges if adx_band(t) == b], var) for b in ("<20", "20-25", ">=25 +DI", ">=25 -DI")}
    def rsi_band(t):
        r = t["werte"]["rsi14"] or 0
        return "<45" if r < 45 else "45-55" if r < 55 else "55-65" if r < 65 else "65-70" if r < 70 else ">=70"
    out["rsi"] = {b: kennzahlen([t for t in unges if rsi_band(t) == b], var) for b in ("<45", "45-55", "55-65", "65-70", ">=70")}
    out["pool"] = {p: kennzahlen([t for t in unges if t["pool"] == p], var) for p in "AB"}
    out["ziel_quelle"] = {q: kennzahlen([t for t in unges if t["setup"]["ziel_quelle"].startswith(q)], var) for q in ("level_historie", "measured_move")}
    out["ziel_gedeckelt"] = {q: kennzahlen([t for t in unges if t["setup"]["ziel_quelle"].endswith("gedeckelt") == (q == "ja")], var) for q in ("ja", "nein")}
    # Punkte-Quintile unter ungesperrten
    srt = sorted(unges, key=lambda t: t["punkte"])
    q = len(srt) // 5
    out["punkte_quintile"] = {f"Q{i+1} ({srt[i*q]['punkte']}-{srt[min(len(srt)-1,(i+1)*q-1)]['punkte']})": kennzahlen(srt[i*q:(i+1)*q] if i < 4 else srt[4*q:], var) for i in range(5)}
    # je Jahr
    out["je_jahr"] = {y: kennzahlen([t for t in kand if t["stichtag"].startswith(y)], var) for y in ("2022", "2023", "2024", "2025", "2026")}
    out["je_jahr_ungesperrt"] = {y: kennzahlen([t for t in unges if t["stichtag"].startswith(y)], var) for y in ("2022", "2023", "2024", "2025", "2026")}
    # Markt-Regime: SPY ueber/unter SMA200? ueber pool-Sektoren nicht noetig
    out["je_sektor"] = {s: kennzahlen([t for t in kand if t["sektor"] == s], var) for s in sorted({t["sektor"] for t in kand})}
    out["haeufigste_titel"] = sorted(((tk, sum(1 for t in kand if t["ticker"] == tk)) for tk in {t["ticker"] for t in kand}), key=lambda x: -x[1])[:12]
    (E / "zusammenfassung.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for k, v in out.items():
        if k.endswith("_kurve"): continue
        print(k, json.dumps(v, ensure_ascii=False))

if __name__ == "__main__":
    main()
