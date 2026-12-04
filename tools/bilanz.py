"""Zeigt die Bilanz aller gebuchten Picks.

Aufruf: python tools/bilanz.py

Gezaehlt werden nur Picks mit "zaehlt": true und abgeschlossenem Ergebnis
(ziel_erreicht, stop_erreicht, zeitstopp). Die Hebel-Spalte ist eine Naeherung
(Bewegung x untere Hebel-Grenze, ohne Spread, Gebuehren und Finanzierung).
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ABGESCHLOSSEN = {"ziel_erreicht", "stop_erreicht", "zeitstopp"}


def lade(pfad: Path = ROOT / "data" / "picks.jsonl") -> list[dict]:
    return [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines() if z.strip()]


def bilanz(picks: list[dict]) -> dict:
    zu = [p for p in picks if p.get("zaehlt") and p.get("ergebnis", {}).get("status") in ABGESCHLOSSEN]
    bew = [p["ergebnis"]["bewegung_pct"] for p in zu]
    hebel = [max(-100.0, p["ergebnis"]["bewegung_pct"] * p["hebel_vorschlag"][0]) for p in zu]
    treffer = sum(1 for b in bew if b > 0)
    return {
        "abgeschlossen": len(zu),
        "treffer": treffer,
        "trefferquote_pct": round(100 * treffer / len(zu), 1) if zu else None,
        "bewegung_schnitt_pct": round(sum(bew) / len(bew), 2) if bew else None,
        "hebel_naeherung_schnitt_pct": round(sum(hebel) / len(hebel), 1) if hebel else None,
        "offen": [p["pick_id"] for p in picks if p.get("ergebnis", {}).get("status") in ("offen", "wartet_auf_einstieg")],
        "nicht_ausgeloest": [p["pick_id"] for p in picks if p.get("ergebnis", {}).get("status") == "nicht_ausgeloest"],
    }


if __name__ == "__main__":
    print(json.dumps(bilanz(lade()), ensure_ascii=False, indent=2))
