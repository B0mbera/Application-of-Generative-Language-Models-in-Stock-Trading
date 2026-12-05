import numpy as np
import pandas as pd
from pipeline.indicators import atr_wilder, compute_indicators, rsi_wilder, sma


def test_sma_hand_computed():
    s = pd.Series([1, 2, 3, 4, 5], dtype=float)
    assert sma(s, 3).tolist()[2:] == [2.0, 3.0, 4.0] and sma(s, 3).iloc[:2].isna().all()


def test_rsi_hand_computed():
    # n=2, closes 10,11,10,12 -> first RSI (idx2): avg gain .5, avg loss .5 -> 50 ; idx3: g=1.25, l=.25 -> 100-100/6
    r = rsi_wilder(pd.Series([10, 11, 10, 12], dtype=float), 2)
    assert r.iloc[:2].isna().all()
    assert abs(r.iloc[2] - 50.0) < 1e-9
    assert abs(r.iloc[3] - (100 - 100 / 6)) < 1e-9


def test_atr_hand_computed():
    h = pd.Series([11, 13, 12, 16], dtype=float); l = pd.Series([9, 10, 11, 12], dtype=float)
    c = pd.Series([10, 12, 11, 15], dtype=float)
    a = atr_wilder(h, l, c, 2)   # TR = [-,3,1,5]; ATR2 = (3+1)/2 = 2 ; ATR3 = (2*1+5)/2 = 3.5
    assert abs(a.iloc[2] - 2.0) < 1e-9 and abs(a.iloc[3] - 3.5) < 1e-9


def test_rsi_extremes():
    assert rsi_wilder(pd.Series(range(1, 40), dtype=float), 14).iloc[-1] == 100.0


def _naive_rsi(c, n):
    out = [np.nan] * len(c)
    d = np.diff(c)
    g = np.maximum(d, 0); l = np.maximum(-d, 0)
    ag, al = g[:n].mean(), l[:n].mean()
    out[n] = 100 - 100 / (1 + ag / al)
    for i in range(n, len(d)):
        ag = (ag * (n - 1) + g[i]) / n; al = (al * (n - 1) + l[i]) / n
        out[i + 1] = 100 - 100 / (1 + ag / al)
    return out


def test_rsi_matches_independent_reference():
    rng = np.random.default_rng(0)
    c = 100 + np.cumsum(rng.normal(0, 1, 120))
    ours = rsi_wilder(pd.Series(c), 14).to_numpy()
    assert np.allclose(ours[14:], _naive_rsi(c, 14)[14:])


def test_indicators_are_causal(px):
    full = compute_indicators(px)
    cut = compute_indicators(px.iloc[:20])
    pd.testing.assert_frame_equal(full.iloc[:20], cut, check_exact=False)
