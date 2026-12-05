"""Walk-forward trade simulation, baselines and metrics.

Convention: decision at the close of day t (entry price = close_t). Exit at close of t+H, or earlier if the
ATR stop is touched on the daily low (long) / high (short). Gaps through the stop fill at the open. Costs: cost_bps
per side on traded notional (= position size), i.e. 2*cost per round trip.
"""
from __future__ import annotations
from math import comb

import numpy as np
import pandas as pd

from .risk import position_size


def simulate_trade(px: pd.DataFrame, date: str, action: str, atr: float, cfg: dict,
                   size: float | None = None, use_stop: bool = True) -> dict:
    """px indexed by date with open/high/low/close. Returns trade dict (size 0 for flat)."""
    H = cfg["horizon_trading_days"]
    i = px.index.get_loc(pd.Timestamp(date))
    if i + H >= len(px):
        raise ValueError(f"no outcome window for {date}")
    entry = float(px["close"].iloc[i])
    base = {"date": date, "action": action, "entry": entry}
    if action not in ("BUY", "SELL"):
        return {**base, "side": 0, "size": 0.0, "exit": entry, "exit_day": 0, "stopped": False,
                "gross": 0.0, "net": 0.0, "buyhold_5d": float(px["close"].iloc[i + H] / entry - 1)}
    side = 1 if action == "BUY" else -1
    size = position_size(entry, atr, cfg) if size is None else size
    m = cfg["risk"]["atr_stop_multiple"]
    stop = entry - side * m * atr
    exit_px, exit_day, stopped = float(px["close"].iloc[i + H]), H, False
    for k in range(1, H + 1):
        if not use_stop:
            break
        lo, hi, op = (float(px[c].iloc[i + k]) for c in ("low", "high", "open"))
        if side == 1 and lo <= stop:
            exit_px, exit_day, stopped = min(stop, op), k, True
            break
        if side == -1 and hi >= stop:
            exit_px, exit_day, stopped = max(stop, op), k, True
            break
    gross = side * (exit_px / entry - 1)
    cost = 2 * cfg["backtest"]["cost_bps_per_side"] / 1e4
    net = size * (gross - cost)
    return {**base, "side": side, "size": size, "exit": exit_px, "exit_day": exit_day, "stopped": stopped,
            "gross": size * gross, "net": net, "buyhold_5d": float(px["close"].iloc[i + H] / entry - 1)}


def equity_stats(returns: list[float]) -> dict:
    eq = np.cumprod(1.0 + np.array(returns)) if len(returns) else np.array([1.0])
    eq = np.concatenate([[1.0], eq])
    peak = np.maximum.accumulate(eq)
    return {"total_return": float(eq[-1] - 1), "max_drawdown": float((eq / peak - 1).min())}


def sign_test_p(k: int, n: int) -> float | None:
    """Two-sided exact binomial (sign) test of k successes in n trials against p=0.5."""
    if n == 0:
        return None
    tail = sum(comb(n, i) for i in range(0, min(k, n - k) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def summarize(trades: list[dict]) -> dict:
    """Metrics over a variant's trade list (flat decisions included, with 0 return)."""
    taken = [t for t in trades if t["side"] != 0]
    s = equity_stats([t["net"] for t in sorted(trades, key=lambda t: t["date"])])
    dir_correct = [t["gross"] > 0 for t in taken]
    net_pos = [t["net"] > 0 for t in taken]
    s.update({
        "n_decisions": len(trades), "n_trades": len(taken),
        "hit_rate_gross": float(np.mean(dir_correct)) if taken else None,   # direction correct before costs
        "hit_rate_net": float(np.mean(net_pos)) if taken else None,
        "exposure": len(taken) / len(trades) if trades else 0.0,
        "avg_size": float(np.mean([t["size"] for t in taken])) if taken else 0.0,
        "n_stopped": int(sum(t["stopped"] for t in taken)),
        "mean_net_per_trade": float(np.mean([t["net"] for t in taken])) if taken else 0.0,
        "hit_rate_p_value": sign_test_p(int(sum(dir_correct)), len(dir_correct)),
    })
    return s


def buy_and_hold(px: pd.DataFrame, first: str, last_exit_date: pd.Timestamp, cfg: dict) -> dict:
    """Continuous long from the first decision close to the last outcome close; one round trip of costs."""
    seg = px.loc[pd.Timestamp(first):last_exit_date, "close"]
    cost = 2 * cfg["backtest"]["cost_bps_per_side"] / 1e4
    daily = seg.pct_change().dropna()
    eq = (1 + daily).cumprod() * (1 - cost / 2)
    eq = pd.concat([pd.Series([1 - cost / 2], index=[seg.index[0]]), eq])
    peak = eq.cummax()
    return {"total_return": float(eq.iloc[-1] * (1 - cost / 2) - 1), "max_drawdown": float((eq / peak - 1).min()),
            "n_decisions": 1, "n_trades": 1, "hit_rate_gross": float(seg.iloc[-1] > seg.iloc[0]),
            "hit_rate_net": None, "exposure": 1.0, "avg_size": 1.0, "n_stopped": 0, "mean_net_per_trade": None,
            "start": str(seg.index[0].date()), "end": str(seg.index[-1].date())}
