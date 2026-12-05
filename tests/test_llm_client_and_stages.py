import json
import pandas as pd
import pytest
from datetime import timedelta
from pipeline.evidence import Evidence, decision_timestamp
from pipeline.llm_client import LLMClient
from pipeline.stages import DecisionContext, run_llm_decision
from pipeline.schemas import DECISION_SCHEMA


class Stub(LLMClient):
    def __init__(self, cfg, tmp, answers):
        cfg = {**cfg, "llm": {**cfg["llm"], "log_path": str(tmp / "log.jsonl")}}
        super().__init__(cfg, tmp / "log.jsonl")
        self.answers, self.calls = list(answers), []

    def _post(self, payload):
        self.calls.append(payload)
        a = self.answers.pop(0)
        return {"choices": [{"message": {"content": a if isinstance(a, str) else json.dumps(a),
                                          "reasoning_content": "thinking"}}], "usage": {"total_tokens": 1}}


GOOD = {"ticker": "NVDA", "decision_date": "2025-06-06", "action": "BUY", "confidence": 0.7,
        "rationale": "x" * 30, "evidence_ids": ["IND-2025-06-06"], "risks": ["r"]}


def validator(o):
    from pipeline.schemas import validate_decision
    return validate_decision(o, "NVDA", "2025-06-06", {"IND-2025-06-06"})


def test_retry_then_success_and_log(cfg, tmp_path):
    bad = {**GOOD, "ticker": "AMD"}
    c = Stub(cfg, tmp_path, [bad, GOOD])
    obj, errs = c.call_json("decision", "t", "2025-06-06", "sys", "usr", DECISION_SCHEMA, validator)
    assert obj["ticker"] == "NVDA" and errs == [] and len(c.calls) == 2
    assert "rejected by the validator" in c.calls[1]["messages"][1]["content"]
    log = [json.loads(l) for l in (tmp_path / "log.jsonl").read_text().splitlines()]
    assert [r["valid"] for r in log] == [False, True]
    assert log[0]["params"]["temperature"] == 0.0 and log[0]["params"]["seed"] == 42 and log[0]["reasoning_content"]


def test_cache_hit_makes_no_new_call(cfg, tmp_path):
    c = Stub(cfg, tmp_path, [GOOD])
    c.call_json("decision", "t", "2025-06-06", "sys", "usr", DECISION_SCHEMA, validator)
    c2 = Stub(cfg, tmp_path, [])        # fresh client re-reads the log
    obj, _ = c2.call_json("decision", "t", "2025-06-06", "sys", "usr", DECISION_SCHEMA, validator)
    assert obj and c2.calls == []


def test_invalid_json_exhausts_retries(cfg, tmp_path):
    c = Stub(cfg, tmp_path, ["not json"] * 3)
    obj, errs = c.call_json("decision", "t", "2025-06-06", "s", "u", DECISION_SCHEMA, validator)
    assert obj is None and errs and len(c.calls) == 3


ROW = pd.Series({"open": 99.0, "high": 101.0, "low": 98.0, "close": 100.0, "sma50": 95.0, "sma200": 90.0,
                 "rsi14": 55.0, "atr14": 3.0, "ret_5d": 0.02, "ret_20d": 0.05})
TECH = {"ticker": "NVDA", "trend": "uptrend", "momentum": "neutral", "volatility": "normal",
        "technical_bias": "bullish", "notes": "n", "evidence_ids": ["IND-2025-06-06"]}


def test_pipeline_no_trade_branch_on_invalid_output(cfg, tmp_path):
    c = Stub(cfg, tmp_path, ["garbage"] * 3)     # technical stage never validates (llm_no_text skips extraction)
    ctx = DecisionContext("2025-06-06", ROW, [], [])
    d = run_llm_decision(c, cfg, ctx, "llm_no_text")
    assert d["action"] == "NO_TRADE" and d["veto_applied"] == "R7_invalid_output"


def test_pipeline_applies_veto_and_no_future_text_in_prompt(cfg, tmp_path):
    ts = decision_timestamp("2025-06-06")
    future = Evidence("EDGAR-8K-FUTURE", "EDGAR-8K", ts + timedelta(hours=1), "future", "SECRET_FUTURE_TEXT", "exact")
    old = Evidence("EDGAR-8K-OLD", "EDGAR-8K", ts - timedelta(days=20), "old", "Revenue grew strongly.", "exact")
    ex = {"ticker": "NVDA", "summary": "s", "facts": [{"evidence_id": "EDGAR-8K-OLD", "event_type": "earnings",
          "claim": "c", "direction": "positive", "magnitude": "high", "quote": "Revenue grew strongly."}]}
    dec = {**GOOD, "evidence_ids": ["EDGAR-8K-OLD"], "confidence": 0.9}
    c = Stub(cfg, tmp_path, [ex, TECH, dec])
    out = run_llm_decision(c, cfg, DecisionContext("2025-06-06", ROW, [future, old], []), "llm_full")
    assert all("SECRET_FUTURE_TEXT" not in p["messages"][1]["content"] and "EDGAR-8K-FUTURE" not in json.dumps(p)
               for p in c.calls)
    assert out["action"] == "NO_TRADE" and out["veto_applied"] == "R1_stale_evidence"   # 20 days > 14 limit


def test_masked_variant_leaks_no_identity(cfg, tmp_path):
    ts = decision_timestamp("2025-06-06")
    real_id = "EDGAR-8K-0001045810-25-000115"          # accession numbers embed the CIK
    doc = Evidence(real_id, "EDGAR-8K", ts - timedelta(days=2), "NVIDIA 8-K",
                   "NVIDIA Corporation (NVDA), CIK 0001045810, Santa Clara. Jensen Huang and Colette Kress said "
                   "Blackwell and H20 demand grew; Huang added more.", "exact")
    ex = {"ticker": "XXXX", "summary": "s", "facts": []}
    tech = {**TECH, "ticker": "XXXX"}
    dec = {**GOOD, "ticker": "XXXX", "evidence_ids": ["DOC-01"], "confidence": 0.8}
    c = Stub(cfg, tmp_path, [ex, tech, dec])
    out = run_llm_decision(c, cfg, DecisionContext("2025-06-06", ROW, [doc], []), "llm_masked")
    blob = json.dumps(c.calls).lower()
    for w in ("nvidia", "nvda", "1045810", "huang", "kress", "santa clara", "blackwell", "h20"):
        assert w not in blob, w
    assert "doc-01" in blob
    assert out["ticker"] == "NVDA" and out["action"] == "BUY" and out["evidence_ids"] == [real_id]


def test_replay_of_retried_call_needs_no_endpoint(cfg, tmp_path):
    """A call that needed a retry (invalid first answer) must also replay offline from the log."""
    c = Stub(cfg, tmp_path, [{**GOOD, "ticker": "AMD"}, GOOD])
    c.call_json("decision", "t", "2025-06-06", "s", "u", DECISION_SCHEMA, validator)
    c2 = Stub(cfg, tmp_path, [])
    def boom(payload): raise AssertionError("endpoint must not be called")
    c2._post = boom
    obj, errs = c2.call_json("decision", "t", "2025-06-06", "s", "u", DECISION_SCHEMA, validator)
    assert obj["ticker"] == "NVDA" and errs == []


def test_unreachable_endpoint_aborts_instead_of_fake_decision(cfg, tmp_path, monkeypatch):
    import time
    monkeypatch.setattr(time, "sleep", lambda s: None)
    c = Stub(cfg, tmp_path, [])
    def boom(payload): raise OSError("unreachable")
    c._post = boom
    with pytest.raises(ConnectionError):
        c.call_json("decision", "t", "2025-06-06", "s", "u", DECISION_SCHEMA, validator)
