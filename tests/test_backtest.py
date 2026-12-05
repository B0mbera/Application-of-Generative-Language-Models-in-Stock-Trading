import pandas as pd
import pytest
from pipeline.backtest import equity_stats, simulate_trade, summarize


def mk(closes, lows=None, highs=None, opens=None):
    idx = pd.bdate_range("2025-01-06", periods=len(closes))
    c = pd.Series(closes, dtype=float, index=idx)
    return pd.DataFrame({"open": opens or closes, "high": highs or [x + 0.5 for x in closes],
                         "low": lows or [x - 0.5 for x in closes], "close": c})


def test_flat_decisions_cost_nothing(cfg):
    px = mk([100] * 10)
    for a in ("HOLD", "NO_TRADE"):
        t = simulate_trade(px, "2025-01-06", a, 1.0, cfg)
        assert t["net"] == 0.0 and t["size"] == 0.0


def test_long_cost_arithmetic(cfg):
    px = mk([100, 100, 100, 100, 100, 110, 110])
    t = simulate_trade(px, "2025-01-06", "BUY", 0.0001, cfg, size=1.0, use_stop=False)
    assert t["gross"] == pytest.approx(0.10) and t["net"] == pytest.approx(0.10 - 0.0020)   # 2 x 10 bps


def test_size_scales_costs(cfg):
    px = mk([100, 100, 100, 100, 100, 110, 110])
    t = simulate_trade(px, "2025-01-06", "BUY", 2.0, cfg)       # size = .02/(2*2/100) = .5
    assert t["size"] == pytest.approx(0.5) and t["net"] == pytest.approx(0.5 * (0.10 - 0.002))


def test_short_profit(cfg):
    px = mk([100, 100, 100, 100, 100, 90, 90])
    t = simulate_trade(px, "2025-01-06", "SELL", 0.0001, cfg, size=1.0, use_stop=False)
    assert t["gross"] == pytest.approx(0.10)


def test_long_stop_triggers_at_stop_price(cfg):
    # ATR 2 -> stop 96. day 2 low 95 touches it; opens at 99 so fill at the stop 96
    px = mk([100, 100, 99, 99, 99, 120, 120], lows=[99.5, 99.5, 95, 98, 98, 119, 119], opens=[100, 100, 99, 99, 99, 120, 120])
    t = simulate_trade(px, "2025-01-06", "BUY", 2.0, cfg)
    assert t["stopped"] and t["exit"] == 96.0 and t["exit_day"] == 2
    assert t["gross"] == pytest.approx(t["size"] * -0.04)


def test_gap_through_stop_fills_at_open(cfg):
    px = mk([100, 100, 90, 90, 90, 90, 90], lows=[99.5, 99.5, 89, 89, 89, 89, 89], opens=[100, 100, 91, 90, 90, 90, 90])
    t = simulate_trade(px, "2025-01-06", "BUY", 2.0, cfg)
    assert t["exit"] == 91.0


def test_short_stop(cfg):
    px = mk([100, 100, 103, 103, 103, 103, 103], highs=[100.5, 100.5, 105, 103, 103, 103, 103])
    t = simulate_trade(px, "2025-01-06", "SELL", 2.0, cfg)    # stop 104
    assert t["stopped"] and t["exit"] == 104.0


def test_no_outcome_window_raises(cfg):
    with pytest.raises(ValueError):
        simulate_trade(mk([100] * 5), "2025-01-06", "BUY", 1.0, cfg)


def test_equity_stats_and_summary():
    s = equity_stats([0.10, -0.20, 0.05])
    assert s["total_return"] == pytest.approx(1.1 * 0.8 * 1.05 - 1)
    assert s["max_drawdown"] == pytest.approx(-0.20)
    tr = [{"date": "a", "side": 1, "net": 0.1, "gross": 0.1, "size": 1, "stopped": False},
          {"date": "b", "side": 0, "net": 0.0, "gross": 0.0, "size": 0, "stopped": False}]
    m = summarize(tr)
    assert m["n_trades"] == 1 and m["exposure"] == 0.5 and m["hit_rate_gross"] == 1.0


def test_sign_test():
    from pipeline.backtest import sign_test_p
    assert sign_test_p(5, 10) == 1.0
    assert sign_test_p(10, 10) == pytest.approx(2 / 1024)
    assert sign_test_p(0, 0) is None
