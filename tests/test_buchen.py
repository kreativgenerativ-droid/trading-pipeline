import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from buchen import buche, lade_regeln, lade_kurse  # noqa: E402

R = lade_regeln()


def bar(d, o, h, l, c):
    return {"datum": d, "open": o, "high": h, "low": l, "close": c}


def pick(**k):
    base = {"pick_id": "t", "datum": "2026-01-05", "ticker": "X", "ziel": [110, 110], "stop": 95,
            "einstieg": {"typ": "markt", "preis": 100}}
    base.update(k)
    return base


def test_stop_intraday():
    e = buche(pick(), [bar("2026-01-05", 100, 101, 99, 100), bar("2026-01-06", 99, 100, 94, 96)], R)
    assert e["status"] == "stop_erreicht" and e["ausstieg_preis"] == 95 and e["ausstieg_datum"] == "2026-01-06"


def test_stop_luecke_zum_eroeffnungskurs():
    e = buche(pick(), [bar("2026-01-06", 90, 92, 89, 91)], R)
    assert e["status"] == "stop_erreicht" and e["ausstieg_preis"] == 90 and e["kursluecke"]


def test_stop_und_ziel_am_selben_tag_zaehlt_als_stop():
    e = buche(pick(), [bar("2026-01-06", 100, 111, 94, 105)], R)
    assert e["status"] == "stop_erreicht"


def test_ziel_intraday():
    e = buche(pick(), [bar("2026-01-06", 100, 111, 99, 105)], R)
    assert e["status"] == "ziel_erreicht" and e["bewegung_pct"] == 10.0


def test_limit_nicht_ausgeloest_nach_gueltigkeit():
    p = pick(einstieg={"typ": "limit", "zone": [97, 98]})
    bars = [bar(f"2026-01-0{i}", 100, 101, 99, 100) for i in range(5, 10)]
    assert buche(p, bars, R)["status"] == "nicht_ausgeloest"


def test_limit_wartet_noch():
    p = pick(einstieg={"typ": "limit", "zone": [97, 98]})
    assert buche(p, [bar("2026-01-05", 100, 101, 99, 100)], R)["status"] == "wartet_auf_einstieg"


def test_limit_fuellung_mit_stop_am_selben_tag():
    p = pick(einstieg={"typ": "limit", "zone": [97, 98]})
    e = buche(p, [bar("2026-01-05", 100, 100, 94, 95)], R)
    assert e["status"] == "stop_erreicht" and e["einstieg_preis"] == 98


def test_zeitstopp():
    bars = [bar(f"2026-02-{i:02d}", 100, 101, 99, 100.5) for i in range(1, 25)]
    e = buche(pick(datum="2026-01-31"), bars, R)
    assert e["status"] == "zeitstopp" and e["handelstage"] == R["buchung"]["zeitstopp_handelstage"]


def test_echter_fall_mo():
    p = {"pick_id": "MO", "datum": "2026-11-17", "ticker": "MO", "einstieg": {"typ": "limit", "zone": [76.5, 77.5]},
         "ziel": [82, 82], "stop": 74.5}
    e = buche(p, lade_kurse("MO"), R)
    assert (e["status"], e["einstieg_datum"], e["ausstieg_datum"]) == ("stop_erreicht", "2026-11-17", "2026-11-19")
