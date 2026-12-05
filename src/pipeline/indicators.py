"""Technical indicators. All are causal: value at row t uses rows <= t only."""
from __future__ import annotations
import numpy as np
import pandas as pd


def sma(close: pd.Series, n: int) -> pd.Series:
    return close.rolling(n, min_periods=n).mean()


def rsi_wilder(close: pd.Series, n: int = 14) -> pd.Series:
    """Wilder's RSI: first average = simple mean of first n changes, then recursive smoothing."""
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    out = pd.Series(np.nan, index=close.index)
    if len(close) <= n:
        return out
    avg_g = gain.iloc[1 : n + 1].mean()
    avg_l = loss.iloc[1 : n + 1].mean()
    out.iloc[n] = _rsi(avg_g, avg_l)
    for i in range(n + 1, len(close)):
        avg_g = (avg_g * (n - 1) + gain.iloc[i]) / n
        avg_l = (avg_l * (n - 1) + loss.iloc[i]) / n
        out.iloc[i] = _rsi(avg_g, avg_l)
    return out


def _rsi(avg_g: float, avg_l: float) -> float:
    if avg_l == 0:
        return 100.0 if avg_g > 0 else 50.0
    rs = avg_g / avg_l
    return 100.0 - 100.0 / (1.0 + rs)


def atr_wilder(high: pd.Series, low: pd.Series, close: pd.Series, n: int = 14) -> pd.Series:
    """Wilder's ATR: TR_t = max(H-L, |H-Cprev|, |L-Cprev|); first ATR = mean of first n TRs, then smoothing."""
    prev = close.shift(1)
    tr = pd.concat([(high - low), (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    tr.iloc[0] = high.iloc[0] - low.iloc[0]
    out = pd.Series(np.nan, index=close.index)
    if len(close) < n:
        return out
    a = tr.iloc[1 : n + 1].mean() if len(close) > n else np.nan
    if len(close) > n:
        out.iloc[n] = a
        for i in range(n + 1, len(close)):
            a = (a * (n - 1) + tr.iloc[i]) / n
            out.iloc[i] = a
    return out


def compute_indicators(px: pd.DataFrame) -> pd.DataFrame:
    """px: index=date, columns open/high/low/close (split-adjusted, NOT dividend-adjusted so levels match quotes)."""
    df = px.copy()
    df["sma50"] = sma(df["close"], 50)
    df["sma200"] = sma(df["close"], 200)
    df["rsi14"] = rsi_wilder(df["close"], 14)
    df["atr14"] = atr_wilder(df["high"], df["low"], df["close"], 14)
    df["ret_5d"] = df["close"].pct_change(5)
    df["ret_20d"] = df["close"].pct_change(20)
    return df
