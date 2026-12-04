import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import indikatoren as ind  # noqa: E402
import screening as scr  # noqa: E402
from buchen import lade_kurse, lade_regeln  # noqa: E402
from kurse_import import parse_rohtext, letzter_abgeschlossener_tag  # noqa: E402

R = lade_regeln()


def test_indikatoren_wie_twelve_data():
    """Referenz: Twelve Data RSI/MACD/ATR/ADX fuer XLI am 03.12.2026 (abgerufen 04.12.2026)."""
    bars = scr.bis_stichtag(lade_kurse("XLI"), "2026-12-03")
    c = [b["close"] for b in bars]
    h = [b["high"] for b in bars]
    lo = [b["low"] for b in bars]
    assert round(ind.rsi(c)[-1], 3) == 60.120
    linie, sig, hist = ind.macd(c)
    assert (round(linie[-1], 4), round(sig[-1], 4), round(hist[-1], 4)) == (0.2815, -0.7900, 1.0715)
    assert round(ind.atr(h, lo, c)[-1], 4) == 3.4402
    assert round(ind.adx(h, lo, c)[0][-1], 3) == 20.194


def test_steigend():
    assert ind.steigend([1, 2, 3, 4], 3)
    assert not ind.steigend([1, 2, 2, 4], 3)
    assert not ind.steigend([None, 2, 3, 4], 3)


def test_pivots():
    werte = [5, 4, 3, 4, 5, 6, 5, 4, 5, 6, 7]
    assert ind.pivots(werte, 2, "tief") == [2, 7]
    assert ind.pivots(werte, 2, "hoch") == [5]


def test_parse_rohtext_und_json():
    roh = "datetime;open;high;low;close;volume\n2026-12-03;1;2;0.5;1.5;100\n"
    assert parse_rohtext(roh) == [{"datum": "2026-12-03", "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5}]
    assert parse_rohtext('{"result": "' + roh.replace("\n", "\\n") + '"}')[0]["close"] == 1.5
    assert parse_rohtext('{"result": "Error: You have run out of API credits"}') == []


def test_letzter_abgeschlossener_tag():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("Europe/Berlin")
    assert letzter_abgeschlossener_tag(datetime(2026, 12, 7, 7, 0, tzinfo=tz)) == "2026-12-04"  # Montag frueh -> Freitag
    assert letzter_abgeschlossener_tag(datetime(2026, 12, 4, 18, 0, tzinfo=tz)) == "2026-12-03"
    assert letzter_abgeschlossener_tag(datetime(2026, 12, 4, 23, 0, tzinfo=tz)) == "2026-12-04"


def _bars(closes, spanne=1.0):
    return [{"datum": f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}", "open": c, "high": c + spanne, "low": c - spanne, "close": c}
            for i, c in enumerate(closes)]


def test_setup_hebel_und_crv():
    # gleichmaessiger Aufwaertstrend mit Widerstand weit oben
    closes = [100 + 0.3 * i for i in range(120)]
    bars = _bars(closes)
    bars[30]["high"] = 160  # Level aus der Historie
    werte = {"close": closes[-1], "atr14": 2.0, "atr_pct": 2.0 / closes[-1] * 100, "adx14": 30}
    st = scr.setup(bars, werte, R)
    assert st["einstieg"]["zone"] == [round(closes[-1] - 2.0, 2), round(closes[-1] - 1.0, 2)]
    assert st["stop"] <= st["einstieg"]["zone"][1] - R["setup"]["stop_min_atr_unter_einstieg"] * 2.0
    assert st["ziel_quelle"] == "level_historie" and st["ziel"][1] == 160
    assert st["hebel"] == min(R["risiko"]["hebel_max"], int(R["risiko"]["max_verlust_pct"] // st["risiko_pct"]))
    assert st["knockout"]["barriere_bei_hebel"] < st["knockout"]["barriere_hoechstens"]


def test_adx_unter_20_mit_hoher_atr_kein_trade():
    closes = [100 + 0.3 * i for i in range(120)]
    werte = {"close": closes[-1], "atr14": 5.0, "atr_pct": 3.5, "adx14": 15}
    st = scr.setup(_bars(closes), werte, R)
    assert st["kein_trade"] and "ADX" in st["kein_trade"]


def test_earnings_regel():
    e = {"A": "2026-12-08", "B": "2026-12-20", "C": "keiner"}
    assert scr.earnings_pruefung("A", e, "2026-12-04", R)["status"] == "ausschluss"
    assert scr.earnings_pruefung("B", e, "2026-12-04", R)["status"] == "hinweis"
    assert scr.earnings_pruefung("C", e, "2026-12-04", R)["status"] == "keiner_im_fenster"
    assert scr.earnings_pruefung("D", e, "2026-12-04", R)["status"] == "unbekannt"
