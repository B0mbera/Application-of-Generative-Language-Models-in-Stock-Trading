"""Deterministic risk layer. Never calls an LLM. Every veto is recorded with its rule id."""
from __future__ import annotations
import math
from datetime import date

INDICATOR_COLS = ["sma50", "sma200", "rsi14", "atr14"]


def invalid_output_decision(ticker: str, decision_date: str, errors: list[str]) -> dict:
    """R7: LLM output failed validation after retries -> NO_TRADE."""
    return {"ticker": ticker, "decision_date": decision_date, "action": "NO_TRADE", "confidence": 0.0,
            "rationale": "LLM output invalid after retries: " + "; ".join(errors[:3]), "evidence_ids": [],
            "risks": ["pipeline: invalid model output"], "veto_applied": "R7_invalid_output"}


def data_ok(row) -> bool:
    return all(c in row and row[c] is not None and not (isinstance(row[c], float) and math.isnan(row[c]))
               for c in INDICATOR_COLS + ["close"])


def days_to_next_earnings(decision_date: str, earnings_dates: list[str]) -> int | None:
    d = date.fromisoformat(decision_date)
    future = [(date.fromisoformat(e) - d).days for e in earnings_dates if date.fromisoformat(e) >= d]
    return min(future) if future else None


def position_size(close: float, atr: float, cfg: dict) -> float:
    """R5: size so that a stop-out at atr_stop_multiple x ATR loses at most risk_per_trade; capped."""
    r = cfg["risk"]
    stop_pct = r["atr_stop_multiple"] * atr / close
    if stop_pct <= 0:
        return 0.0
    return float(min(r["max_position"], r["risk_per_trade"] / stop_pct))


def apply_veto(decision: dict, *, row, newest_evidence_age_days: float | None, d2e: int | None,
               cfg: dict, uses_text: bool = True) -> dict:
    """Return a copy of the decision with veto applied if any rule fires (checked in fixed order)."""
    r = cfg["risk"]
    out = dict(decision)
    out.setdefault("veto_applied", None)
    rule = None
    if not data_ok(row):
        rule = "R6_insufficient_data"
    elif decision["action"] in ("BUY", "SELL"):
        if d2e is not None and 0 <= d2e <= r["earnings_blackout_days"]:
            rule = "R3_earnings_blackout"
        elif uses_text and (newest_evidence_age_days is None or newest_evidence_age_days > r["stale_evidence_max_age_days"]):
            rule = "R1_stale_evidence"
        elif decision["confidence"] < r["min_confidence"]:
            rule = "R2_low_confidence"
    if rule:
        out["original_action"] = decision["action"]
        out["action"] = "NO_TRADE"
        out["veto_applied"] = rule
    return out


def technical_rule(row) -> str:
    """LLM-free baseline: trend-following with RSI filter."""
    c, s50, s200, rsi = row["close"], row["sma50"], row["sma200"], row["rsi14"]
    if c > s50 > s200 and rsi < 70:
        return "BUY"
    if c < s50 < s200 and rsi > 30:
        return "SELL"
    return "HOLD"
