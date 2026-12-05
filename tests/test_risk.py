import pandas as pd
import pytest
from pipeline.risk import (apply_veto, days_to_next_earnings, invalid_output_decision, position_size,
                           technical_rule)

ROW = pd.Series({"close": 100.0, "sma50": 95.0, "sma200": 90.0, "rsi14": 55.0, "atr14": 3.0})


def dec(action="BUY", conf=0.8):
    return {"ticker": "NVDA", "decision_date": "2025-06-06", "action": action, "confidence": conf,
            "rationale": "x" * 30, "evidence_ids": ["a"], "risks": ["r"], "veto_applied": None}


def v(d, cfg, row=ROW, age=1.0, d2e=30, text=True):
    return apply_veto(d, row=row, newest_evidence_age_days=age, d2e=d2e, cfg=cfg, uses_text=text)


def test_pass_through(cfg):
    out = v(dec(), cfg)
    assert out["action"] == "BUY" and out["veto_applied"] is None


def test_stale_evidence_veto(cfg):
    out = v(dec(), cfg, age=cfg["risk"]["stale_evidence_max_age_days"] + 0.1)
    assert out["action"] == "NO_TRADE" and out["veto_applied"] == "R1_stale_evidence" and out["original_action"] == "BUY"
    assert v(dec(), cfg, age=cfg["risk"]["stale_evidence_max_age_days"])["action"] == "BUY"


def test_no_evidence_at_all_is_stale(cfg):
    assert v(dec(), cfg, age=None)["veto_applied"] == "R1_stale_evidence"
    assert v(dec(), cfg, age=None, text=False)["action"] == "BUY"   # no-text ablation: R1 not applicable


def test_low_confidence_veto(cfg):
    assert v(dec(conf=0.54), cfg)["veto_applied"] == "R2_low_confidence"
    assert v(dec(conf=0.55), cfg)["action"] == "BUY"


def test_earnings_blackout(cfg):
    assert v(dec("SELL"), cfg, d2e=2)["veto_applied"] == "R3_earnings_blackout"
    assert v(dec("SELL"), cfg, d2e=0)["veto_applied"] == "R3_earnings_blackout"
    assert v(dec("SELL"), cfg, d2e=4)["action"] == "SELL"
    assert v(dec("SELL"), cfg, d2e=None)["action"] == "SELL"


def test_missing_indicator_data_veto(cfg):
    row = ROW.copy(); row["sma200"] = float("nan")
    out = v(dec("HOLD"), cfg, row=row)
    assert out["veto_applied"] == "R6_insufficient_data" and out["action"] == "NO_TRADE"


def test_hold_and_no_trade_not_vetoed_by_confidence(cfg):
    assert v(dec("HOLD", 0.1), cfg)["action"] == "HOLD"
    out = v(dec("NO_TRADE", 0.0), cfg, age=99)
    assert out["action"] == "NO_TRADE" and out["veto_applied"] is None


def test_veto_priority_blackout_before_stale(cfg):
    assert v(dec(), cfg, age=99, d2e=1)["veto_applied"] == "R3_earnings_blackout"


def test_invalid_output_is_no_trade():
    d = invalid_output_decision("NVDA", "2025-06-06", ["schema: boom"])
    assert d["action"] == "NO_TRADE" and d["veto_applied"] == "R7_invalid_output"


def test_position_size_atr_and_cap(cfg):
    # stop distance = 2*3/100 = 6% -> 2%/6% = 0.333
    assert position_size(100, 3, cfg) == pytest.approx(0.02 / 0.06)
    assert position_size(100, 0.1, cfg) == cfg["risk"]["max_position"]


def test_days_to_next_earnings():
    assert days_to_next_earnings("2025-08-25", ["2025-05-28", "2025-08-27"]) == 2
    assert days_to_next_earnings("2025-08-28", ["2025-08-27"]) is None


def test_technical_rule():
    assert technical_rule(ROW) == "BUY"
    assert technical_rule(pd.Series({**ROW, "rsi14": 80})) == "HOLD"
    assert technical_rule(pd.Series({"close": 80.0, "sma50": 90.0, "sma200": 95.0, "rsi14": 45.0})) == "SELL"
