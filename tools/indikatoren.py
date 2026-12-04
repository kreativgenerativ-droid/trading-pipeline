"""Technische Indikatoren aus Tageskerzen. Reine Funktionen auf Listen, keine externen Bibliotheken.

Alle Funktionen nehmen Listen in zeitlicher Reihenfolge (alt -> neu) und liefern Listen gleicher Laenge.
Werte, die mangels Historie nicht berechenbar sind, sind None.
Konventionen wie bei Twelve Data / TradingView: RSI, ATR und ADX mit Wilder-Glaettung, MACD 12/26/9 auf EMA.
"""
from __future__ import annotations

from typing import Optional

Num = Optional[float]


def sma(werte: list[float], n: int) -> list[Num]:
    out: list[Num] = [None] * len(werte)
    s = 0.0
    for i, v in enumerate(werte):
        s += v
        if i >= n:
            s -= werte[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def ema(werte: list[Num], n: int) -> list[Num]:
    """EMA, gestartet mit dem SMA der ersten n gueltigen Werte."""
    out: list[Num] = [None] * len(werte)
    k = 2 / (n + 1)
    puffer: list[float] = []
    prev: Num = None
    for i, v in enumerate(werte):
        if v is None:
            continue
        if prev is None:
            puffer.append(v)
            if len(puffer) == n:
                prev = sum(puffer) / n
                out[i] = prev
            continue
        prev = v * k + prev * (1 - k)
        out[i] = prev
    return out


def wilder(werte: list[Num], n: int) -> list[Num]:
    """Wilder-Glaettung (RMA), gestartet mit dem Mittel der ersten n gueltigen Werte."""
    out: list[Num] = [None] * len(werte)
    puffer: list[float] = []
    prev: Num = None
    for i, v in enumerate(werte):
        if v is None:
            continue
        if prev is None:
            puffer.append(v)
            if len(puffer) == n:
                prev = sum(puffer) / n
                out[i] = prev
            continue
        prev = (prev * (n - 1) + v) / n
        out[i] = prev
    return out


def rsi(close: list[float], n: int = 14) -> list[Num]:
    gew: list[Num] = [None]
    verl: list[Num] = [None]
    for i in range(1, len(close)):
        d = close[i] - close[i - 1]
        gew.append(max(d, 0.0))
        verl.append(max(-d, 0.0))
    ag, av = wilder(gew, n), wilder(verl, n)
    out: list[Num] = []
    for g, v in zip(ag, av):
        if g is None or v is None:
            out.append(None)
        elif v == 0:
            out.append(100.0)
        else:
            out.append(100 - 100 / (1 + g / v))
    return out


def macd(close: list[float], schnell: int = 12, langsam: int = 26, signal: int = 9):
    e1, e2 = ema(close, schnell), ema(close, langsam)
    linie: list[Num] = [a - b if a is not None and b is not None else None for a, b in zip(e1, e2)]
    sig = ema(linie, signal)
    hist: list[Num] = [a - b if a is not None and b is not None else None for a, b in zip(linie, sig)]
    return linie, sig, hist


def true_range(high: list[float], low: list[float], close: list[float]) -> list[float]:
    tr = [high[0] - low[0]]
    for i in range(1, len(close)):
        tr.append(max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1])))
    return tr


def atr(high, low, close, n: int = 14) -> list[Num]:
    return wilder(true_range(high, low, close), n)


def adx(high, low, close, n: int = 14):
    """Liefert (adx, plus_di, minus_di)."""
    pdm: list[Num] = [None]
    mdm: list[Num] = [None]
    for i in range(1, len(close)):
        up, down = high[i] - high[i - 1], low[i - 1] - low[i]
        pdm.append(up if up > down and up > 0 else 0.0)
        mdm.append(down if down > up and down > 0 else 0.0)
    tr: list[Num] = [None] + true_range(high, low, close)[1:]
    atr_w, p_w, m_w = wilder(tr, n), wilder(pdm, n), wilder(mdm, n)
    pdi: list[Num] = []
    mdi: list[Num] = []
    dx: list[Num] = []
    for a, p, m in zip(atr_w, p_w, m_w):
        if a is None or p is None or m is None or a == 0:
            pdi.append(None)
            mdi.append(None)
            dx.append(None)
            continue
        pv, mv = 100 * p / a, 100 * m / a
        pdi.append(pv)
        mdi.append(mv)
        dx.append(0.0 if pv + mv == 0 else 100 * abs(pv - mv) / (pv + mv))
    return wilder(dx, n), pdi, mdi


def bollinger_breite(close: list[float], n: int = 20, k: float = 2.0) -> list[Num]:
    """(oberes - unteres Band) / Mittellinie in %."""
    mid = sma(close, n)
    out: list[Num] = []
    for i, m in enumerate(mid):
        if m is None:
            out.append(None)
            continue
        fenster = close[i - n + 1:i + 1]
        var = sum((x - m) ** 2 for x in fenster) / n
        out.append(2 * k * var ** 0.5 / m * 100)
    return out


def pivots(werte: list[float], fenster: int, art: str) -> list[int]:
    """Indizes lokaler Minima ('tief') bzw. Maxima ('hoch') in einem +-fenster-Tage-Fenster.
    Die letzten `fenster` Tage koennen noch kein bestaetigter Pivot sein."""
    idx = []
    for i in range(fenster, len(werte) - fenster):
        nachbarn = werte[i - fenster:i] + werte[i + 1:i + fenster + 1]
        if art == "tief" and all(werte[i] < x for x in nachbarn):
            idx.append(i)
        if art == "hoch" and all(werte[i] > x for x in nachbarn):
            idx.append(i)
    return idx


def steigend(werte: list[Num], tage: int) -> bool:
    """True, wenn die letzten `tage` Werte jeweils hoeher sind als der Vortag."""
    rest = werte[-(tage + 1):]
    if len(rest) < tage + 1 or any(v is None for v in rest):
        return False
    return all(rest[i] > rest[i - 1] for i in range(1, len(rest)))
