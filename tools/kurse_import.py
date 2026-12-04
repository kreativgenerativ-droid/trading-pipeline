"""Uebernimmt Tageskerzen aus Twelve-Data-Abrufen nach data/kurse/<TICKER>.csv.

Claude ruft Kurse ueber das Twelve-Data-Werkzeug (get_time_series) ab. Die Antworten stehen im
Sitzungsprotokoll (~/.claude/projects/**/*.jsonl). Dieses Skript liest sie dort aus, damit keine Zahl
von Hand abgeschrieben wird.

Aufruf:
  python tools/kurse_import.py                 # neuestes Sitzungsprotokoll auswerten
  python tools/kurse_import.py --protokoll X   # bestimmtes Protokoll
  python tools/kurse_import.py --datei T=pfad  # Rohtext "datetime;open;high;low;close;volume" fuer Ticker T

Unvollstaendige Kerzen werden verworfen: Kerzen nach --bis (Default: letzter abgeschlossener US-Handelstag
aus Sicht von Berlin, d. h. heute erst ab 22:15 Uhr) werden nicht uebernommen.
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
KURSE = ROOT / "data" / "kurse"
FELDER = ("open", "high", "low", "close")


def letzter_abgeschlossener_tag(jetzt: datetime | None = None) -> str:
    jetzt = jetzt or datetime.now(ZoneInfo("Europe/Berlin"))
    tag = jetzt.date()
    if (jetzt.hour, jetzt.minute) < (22, 15):
        tag -= timedelta(days=1)
    while tag.weekday() >= 5:
        tag -= timedelta(days=1)
    return tag.isoformat()


def parse_rohtext(text: str) -> list[dict]:
    """Parst 'datetime;open;high;low;close;volume' (Twelve Data) oder JSON mit "result"."""
    text = text.strip()
    if text.startswith("{"):
        text = json.loads(text).get("result", "")
    zeilen = [z for z in text.splitlines() if z.strip()]
    if not zeilen or not zeilen[0].lower().startswith("datetime"):
        return []
    kopf = zeilen[0].split(";")
    out = []
    for z in zeilen[1:]:
        werte = dict(zip(kopf, z.split(";")))
        try:
            out.append({"datum": werte["datetime"][:10], **{k: float(werte[k]) for k in FELDER}})
        except (KeyError, ValueError):
            continue
    return out


def _text_aus_result(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text", "") for b in content if isinstance(b, dict))
    return ""


def abrufe_aus_protokoll(pfad: Path) -> list[tuple[str, list[dict]]]:
    """Liefert (ticker, kerzen) fuer jeden get_time_series-Abruf im Protokoll, in Aufrufreihenfolge."""
    aufrufe: dict[str, str] = {}
    out = []
    for zeile in pfad.open(encoding="utf-8"):
        try:
            d = json.loads(zeile)
        except json.JSONDecodeError:
            continue
        inhalt = (d.get("message") or {}).get("content")
        if not isinstance(inhalt, list):
            continue
        for b in inhalt:
            if b.get("type") == "tool_use" and b.get("name", "").endswith("get_time_series"):
                eingabe = b.get("input") or {}
                if eingabe.get("interval", "1day") == "1day" and eingabe.get("symbol"):
                    aufrufe[b["id"]] = eingabe["symbol"].upper()
            elif b.get("type") == "tool_result" and b.get("tool_use_id") in aufrufe:
                kerzen = parse_rohtext(_text_aus_result(b.get("content")))
                if kerzen:
                    out.append((aufrufe[b["tool_use_id"]], kerzen))
    return out


def neuestes_protokoll() -> Path | None:
    kandidaten = list((Path.home() / ".claude" / "projects").glob("**/*.jsonl"))
    return max(kandidaten, key=lambda p: p.stat().st_mtime) if kandidaten else None


def lade(ticker: str, ordner: Path = KURSE) -> dict[str, dict]:
    pfad = ordner / f"{ticker}.csv"
    if not pfad.exists():
        return {}
    with pfad.open(encoding="utf-8") as f:
        return {r["datum"]: {"datum": r["datum"], **{k: float(r[k]) for k in FELDER}} for r in csv.DictReader(f)}


def speichere(ticker: str, kerzen: list[dict], bis: str, ordner: Path = KURSE) -> int:
    """Fuehrt neue Kerzen mit dem Bestand zusammen (neue Werte gewinnen). Liefert die Zahl neuer Tage."""
    ordner.mkdir(parents=True, exist_ok=True)
    bestand = lade(ticker, ordner)
    vorher = len(bestand)
    for k in kerzen:
        if k["datum"] <= bis:
            bestand[k["datum"]] = k
    with (ordner / f"{ticker}.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(("datum",) + FELDER)
        for d in sorted(bestand):
            w.writerow([d] + [bestand[d][k] for k in FELDER])
    return len(bestand) - vorher


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--protokoll", type=Path)
    ap.add_argument("--datei", action="append", default=[], help="TICKER=pfad")
    ap.add_argument("--bis", default=None)
    a = ap.parse_args()
    bis = a.bis or letzter_abgeschlossener_tag()

    abrufe: list[tuple[str, list[dict]]] = []
    for eintrag in a.datei:
        t, p = eintrag.split("=", 1)
        abrufe.append((t.upper(), parse_rohtext(Path(p).read_text(encoding="utf-8"))))
    if not a.datei:
        prot = a.protokoll or neuestes_protokoll()
        if prot is None:
            raise SystemExit("Kein Sitzungsprotokoll gefunden.")
        abrufe = abrufe_aus_protokoll(prot)
        print(f"Protokoll: {prot}")

    for t, kerzen in abrufe:
        neu = speichere(t, kerzen, bis)
        print(f"{t}: {len(kerzen)} Kerzen gelesen, {neu} neue Tage (bis {bis})")


if __name__ == "__main__":
    main()
