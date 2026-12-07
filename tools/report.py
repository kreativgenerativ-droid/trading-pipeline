"""Wochenreport (Schritt 7) und Eintrag der Kandidaten ins Ergebnis-Log.

Aufruf:
  python tools/report.py [--stichtag D] [--eintragen] [--test]

Liest data/laeufe/<stichtag>/:
  screening.json   von tools/screening.py (Pflicht)
  produkte.json    von Claude: {TICKER: {"gefunden": bool, "wkn", "emittent", "barriere", "hebel", "spread_pct",
                                "quelle", "hinweis"}}
  sentiment.json   von Claude: {TICKER: {"lage": "positiv|neutral|negativ", "kurz": "...", "quelle": "..."}}
  kontext.json     von Claude: {TICKER: {"ausloeser": "...", "eps_revision": "...", "quelle": "..."}}
Schreibt report.md in denselben Ordner. --eintragen haengt die Kandidaten an data/picks.jsonl an
(nie doppelt, nie loeschen). --test markiert sie mit "zaehlt": false.
"""
from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

from bilanz import bilanz
from buchen import PICKS, buche, lade_kurse, lade_regeln

ROOT = Path(__file__).resolve().parent.parent
LAEUFE = ROOT / "data" / "laeufe"
STATUS_TEXT = {
    "wartet_auf_einstieg": "wartet auf Einstieg", "nicht_ausgeloest": "nicht ausgelöst", "offen": "offen",
    "ziel_erreicht": "Ziel erreicht", "stop_erreicht": "Stop erreicht", "zeitstopp": "Zeitstopp",
}


def de(x, nk=2):
    if x is None:
        return "–"
    return f"{x:,.{nk}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def lauftag(stichtag: str) -> str:
    """Erster Werktag nach dem Stichtag (Montag nach Freitags-Schluss)."""
    d = date.fromisoformat(stichtag) + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()


def lade_json(pfad: Path) -> dict:
    return json.loads(pfad.read_text(encoding="utf-8")) if pfad.exists() else {}


def spy_bewegung(von: str, bis: str) -> float | None:
    spy = lade_kurse("SPY")
    a = [b for b in spy if b["datum"] <= von]
    z = [b for b in spy if b["datum"] <= bis]
    if not a or not z:
        return None
    return round((z[-1]["close"] / a[-1]["close"] - 1) * 100, 2)


def pick_aus_kandidat(e: dict, datum: str, produkt: dict, test: bool, regeln: dict) -> dict:
    s = e["setup"]
    return {
        "pick_id": f"{datum}-{e['ticker']}", "datum": datum, "quelle": "pipeline_v2", "zaehlt": not test,
        "ticker": e["ticker"], "name": e["name"], "sektor": e["sektor"], "pool": e["pool"],
        "einstieg": s["einstieg"], "ziel": s["ziel"], "stop": s["stop"],
        "hebel_vorschlag": [s["hebel"], s["hebel"]], "crv": s["crv"], "stufe": e.get("stufe"), "punkte": e.get("punkte"),
        "indikatoren": {k: e["werte"][k] for k in ("rsi14", "adx14", "atr_pct", "bb_breite_pct", "atr_abstand_swing_tief")},
        "produkt": produkt or {"gefunden": False},
        "earnings": e.get("earnings"),
        "regeln_version": regeln["version"],
    }


def kandidat_block(e: dict, produkt: dict, sentiment: dict, kontext: dict, regeln: dict) -> list[str]:
    s, w = e["setup"], e["werte"]
    stufe_text = {"A": "Stufe A (alle Kernkriterien)", "B": "Stufe B (solide, kleine Abstriche)",
                  "C": "Stufe C (Auffüller, deutliche Abstriche)"}.get(e.get("stufe"), "")
    z = [f"### {e['name']}, {e['ticker']} ({e['sektor']}, Pool {e['pool']}) · {stufe_text} · {de(e.get('punkte'), 1)} Punkte", ""]
    z.append("| Einstieg (Limit) | Ziel | Stop | CRV | Hebel | Verlust am Stop | Gewinn am Ziel |")
    z.append("| --- | --- | --- | --- | --- | --- | --- |")
    ex = s["beispiel_eur"]
    z.append(f"| {de(s['einstieg']['zone'][0])}–{de(s['einstieg']['zone'][1])} | {de(s['ziel'][0])}–{de(s['ziel'][1])} "
             f"({'Widerstand' if s['ziel_quelle'].startswith('level_historie') else 'Measured Move'}{', gedeckelt' if s['ziel_quelle'].endswith('gedeckelt') else ''}) | {de(s['stop'])} "
             f"(−{de(s['risiko_pct'], 1)} %) | {de(s['crv'], 1)} | {s['hebel']}x | {de(ex['verlust_am_stop'])} € | {de(ex['gewinn_am_ziel'])} € |")
    z.append("")
    z.append(f"Beispiel mit {ex['einsatz']} € Einsatz, nach {regeln['produkt']['gebuehr_pro_order_eur']:.0f} € Gebühr je Order, "
             "ohne Spread. Limit gilt "
             f"{regeln['setup']['einstieg_gueltig_handelstage']} Handelstage.")
    z.append("")
    if produkt and produkt.get("gefunden"):
        z.append(f"- **Knock-out:** {produkt.get('emittent')} WKN {produkt.get('wkn')}, Barriere {de(produkt.get('barriere'))}, "
                 f"Hebel {de(produkt.get('hebel'), 1)}, Spread {de(produkt.get('spread_pct'), 1)} % ({produkt.get('quelle', '')})")
    else:
        hinweis = (produkt or {}).get("hinweis", "kein Produkt geprüft")
        z.append(f"- **Knock-out:** in der App wählen: Long, Emittent {', '.join(regeln['produkt']['emittenten'])}, "
                 f"Hebel um {s['hebel']}x, Barriere höchstens {de(s['knockout']['barriere_hoechstens'])} "
                 f"(bei {s['hebel']}x etwa {de(s['knockout']['barriere_bei_hebel'])}). {hinweis}")
    z.append(f"- **Technik:** RSI {de(w['rsi14'], 1)}, ADX {de(w['adx14'], 1)}, ATR {de(w['atr_pct'], 1)} %, "
             f"Kurs {de(w['close'])} über SMA20 {de(w['sma20'])}, Trendlinie {w['trendlinie']['art']}")
    fehlt = [k for k in e.get("fehlende_kriterien", [])]
    if fehlt:
        from screening import AUSLOESER
        z.append(f"- **Abstriche:** {'; '.join(AUSLOESER.get(k, k) for k in fehlt)} – nicht erfüllt")
    if s.get("huerden"):
        z.append(f"- **Hürden vor dem Ziel:** {', '.join(de(x) for x in s['huerden'])}")
    if s.get("woche_1sigma_pct") is not None:
        z.append(f"- **Typische Wochenspanne (1 Sigma aus ATR):** ±{de(s['woche_1sigma_pct'], 1)} % im Basiswert, "
                 f"mit {s['hebel']}x Hebel etwa ±{de(s['woche_1sigma_pct'] * s['hebel'], 0)} %")
    ea = e.get("earnings") or {}
    if ea.get("status") == "hinweis":
        z.append(f"- **Earnings:** {ea['termin']} (in {ea['tage']} Tagen), Position vorher schließen oder Hebel senken")
    elif ea.get("status") == "unbekannt":
        z.append("- **Earnings:** Termin nicht geprüft")
    if kontext:
        z.append(f"- **Auslöser:** {kontext.get('ausloeser', '–')}" + (f"; EPS-Revision: {kontext['eps_revision']}" if kontext.get("eps_revision") else ""))
    if sentiment:
        z.append(f"- **Sentiment ([Bigdata.com](https://bigdata.com)):** {sentiment.get('lage', '–')}. {sentiment.get('kurz', '')}")
    for h in s.get("hinweise", []):
        z.append(f"- **Hinweis:** {h}")
    z.append("")
    return z


def rueckschau(picks: list[dict], stichtag: str) -> list[str]:
    vor_7 = (date.fromisoformat(stichtag) - timedelta(days=7)).isoformat()
    zeilen = ["| Pick | Status | Einstieg | Stand / Ausstieg | Bewegung | SPY gleicher Zeitraum |", "| --- | --- | --- | --- | --- | --- |"]
    n = 0
    for p in picks:
        e = p.get("ergebnis", {})
        st = e.get("status")
        relevant = st in ("offen", "wartet_auf_einstieg") or (e.get("ausstieg_datum", "") > vor_7) or \
            (st == "nicht_ausgeloest" and e.get("verfallen_am", "") > vor_7)
        if not relevant:
            continue
        n += 1
        bis = e.get("ausstieg_datum") or e.get("stand") or stichtag
        bew = e.get("bewegung_pct", e.get("bewegung_bisher_pct"))
        spy = spy_bewegung(e["einstieg_datum"], bis) if e.get("einstieg_datum") else None
        zeilen.append(f"| {p.get('name', p['ticker'])}, {p['ticker']} ({p['datum']}) | {STATUS_TEXT.get(st, st)} | "
                      f"{de(e.get('einstieg_preis'))} | {bis} {de(e.get('ausstieg_preis', e.get('letzter_kurs')))} | "
                      f"{de(bew)} % | {de(spy)} % |")
    return zeilen if n else ["Keine offenen oder in der letzten Woche abgeschlossenen Picks."]


def kontrolle(scr: dict, regeln: dict, produkte: dict, sentiment: dict) -> list[str]:
    z = []
    kand = [e for e in scr["titel"] if e["ticker"] in scr["kandidaten"]]
    z.append(f"- Regeln-Version {regeln['version']}, Stichtag {scr['stichtag']}, {len(scr['titel'])} Titel geprüft, "
             f"{sum(1 for e in scr['titel'] if e['status'] == 'keine_daten')} ohne Daten.")
    for e in kand:
        s = e["setup"]
        probleme = []
        if s["crv"] < regeln["stufen"][e["stufe"]]["crv_min"]:
            probleme.append("CRV unter Minimum der Stufe")
        if not regeln["risiko"]["hebel_min"] <= s["hebel"] <= regeln["risiko"]["hebel_max"]:
            probleme.append("Hebel außerhalb der Grenzen")
        if s["risiko_pct"] * s["hebel"] > regeln["risiko"]["max_verlust_pct"] + 1e-9:
            probleme.append("Verlust am Stop über Maximum")
        p = produkte.get(e["ticker"], {})
        if p.get("gefunden") and p.get("barriere") is not None and p["barriere"] > s["knockout"]["barriere_hoechstens"]:
            probleme.append("Barriere zu nah am Stop")
        if p.get("gefunden") and p.get("spread_pct") is not None and p["spread_pct"] > regeln["produkt"]["spread_max_pct"]:
            probleme.append("Spread über Maximum")
        if e.get("earnings", {}).get("status") == "unbekannt":
            probleme.append("Earnings nicht geprüft")
        if e["ticker"] not in sentiment:
            probleme.append("kein Sentiment")
        z.append(f"- {e['ticker']}: " + ("alle Prüfungen bestanden" if not probleme else "; ".join(probleme)))
    return z


def report(stichtag: str, eintragen: bool, test: bool) -> Path:
    regeln = lade_regeln()
    ordner = LAEUFE / stichtag
    scr = lade_json(ordner / "screening.json")
    sek = lade_json(ordner / "sektoren.json")
    produkte = lade_json(ordner / "produkte.json")
    sentiment = lade_json(ordner / "sentiment.json")
    kontext = lade_json(ordner / "kontext.json")
    datum = lauftag(stichtag)
    nach_ticker = {e["ticker"]: e for e in scr["titel"]}

    picks = [json.loads(z) for z in PICKS.read_text(encoding="utf-8").splitlines() if z.strip()]
    if eintragen:
        vorhanden = {p["pick_id"] for p in picks}
        for t in scr["kandidaten"]:
            neu = pick_aus_kandidat(nach_ticker[t], datum, produkte.get(t), test, regeln)
            if neu["pick_id"] not in vorhanden:
                picks.append(neu)
        for p in picks:
            if p.get("einstieg", {}).get("typ") in ("markt", "limit"):
                p["ergebnis"] = {**buche(p, lade_kurse(p["ticker"]), regeln), "regeln_version": regeln["version"]}
        PICKS.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in picks), encoding="utf-8")

    z = [f"# Long-Screening {date.fromisoformat(datum).strftime('%d.%m.%Y')}", "",
         f"Datenbasis: Schlusskurse vom {date.fromisoformat(stichtag).strftime('%d.%m.%Y')}. "
         "Keine Kaufempfehlung, die Entscheidung liegt bei Flo.", ""]
    z += ["## Kandidaten", ""]
    if not scr["kandidaten"]:
        z += ["Kein Titel erreicht Stufe C (Technik mind. 3/5 und CRV mind. 1,2 ohne Sperre). Die Sperren bleiben.", ""]
    else:
        st = scr.get("stufen", {})
        z += [f"Stufen: A = Technik ≥ 4/5 und CRV ≥ 2, B = Technik ≥ 3/5 und CRV ≥ 1,5, C = Auffüller (CRV ≥ 1,2). "
              f"Diese Woche: {', '.join(f'{t} ({st.get(t)})' for t in scr['kandidaten'])}.", ""]
    for t in scr["kandidaten"]:
        z += kandidat_block(nach_ticker[t], produkte.get(t), sentiment.get(t), kontext.get(t), regeln)

    z += ["## Beobachtungsliste (nicht handelbar)", ""]
    if scr["beobachtung"]:
        z += ["| Titel | Sektor | was fehlt | Technik | CRV heute | Punkte |", "| --- | --- | --- | --- | --- | --- |"]
        for t in scr["beobachtung"]:
            e = nach_ticker[t]
            z.append(f"| {e['name']}, {t} | {e['sektor']} | {e['ausloeser']} | {e['erfuellt']}/5 | {de(e['setup']['crv'], 1)} | {de(e['punkte'], 1)} |")
    else:
        z.append("Keine weiteren ungesperrten Titel.")
    z.append("")

    if sek:
        z += ["## Sektoren", "", f"| Sektor | ETF | relativ zu SPY {regeln['pool']['rs_kurz_tage']} Tage | "
              f"{regeln['pool']['rs_lang_tage']} Tage | Pool |", "| --- | --- | --- | --- | --- |"]
        for s in sorted([s for s in sek["sektoren"] if not s.get("fehlt")], key=lambda s: -s["rs_lang"]):
            z.append(f"| {s['sektor']} | {s['etf']} | {de(s['rs_kurz'])} % | {de(s['rs_lang'])} % | {s.get('pool') or ''} |")
        z.append("")

    z += ["## Alle geprüften Titel", "", "| Titel | Pool | Status | Stufe | Punkte | Kriterien | CRV | Grund |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for e in scr["titel"]:
        z.append(f"| {e['name']}, {e['ticker']} | {e['pool']} | {e['status']} | {e.get('stufe') or '–'} | {de(e.get('punkte'), 1)} | {e.get('erfuellt', '–')}/5 | "
                 f"{de(e.get('setup', {}).get('crv'), 1)} | {'; '.join(e.get('gruende', [])) or e.get('grund', '')} |")
    z.append("")

    z += ["## Rückschau", ""] + rueckschau(picks, stichtag) + [""]
    b = bilanz(picks)
    z += [f"**Bilanz:** {b['abgeschlossen']} abgeschlossene, zählende Picks, {b['treffer']} Treffer "
          f"({de(b['trefferquote_pct'], 1)} %), Schnitt {de(b['bewegung_schnitt_pct'])} % Kursbewegung je Trade. "
          f"Auswertung ab {regeln['auswertung']['start_ab_abgeschlossenen_picks']} Picks.", ""]
    z += ["## Kontrolle", ""] + kontrolle(scr, regeln, produkte, sentiment) + [""]

    out = ordner / "report.md"
    out.write_text("\n".join(z), encoding="utf-8")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stichtag")
    ap.add_argument("--eintragen", action="store_true")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()
    stichtag = a.stichtag or sorted(p.name for p in LAEUFE.iterdir() if (p / "screening.json").exists())[-1]
    print(report(stichtag, a.eintragen, a.test))


if __name__ == "__main__":
    main()
