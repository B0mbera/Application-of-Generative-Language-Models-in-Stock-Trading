from pipeline.schemas import validate_decision, validate_extraction, validate_technical

DOCS = {"EDGAR-8K-1": "Revenue of $46.7 billion, up 56% from a year ago."}


def good_dec(**kw):
    d = {"ticker": "NVDA", "decision_date": "2025-06-06", "action": "BUY", "confidence": 0.7,
         "rationale": "Strong results and an uptrend support a long position.", "evidence_ids": ["EDGAR-8K-1"],
         "risks": ["valuation"]}
    d.update(kw)
    return d


ALLOWED = {"EDGAR-8K-1", "IND-2025-06-06", "PX-2025-06-06"}


def test_valid_decision_passes():
    assert validate_decision(good_dec(), "NVDA", "2025-06-06", ALLOWED) == []


def test_wrong_ticker_rejected():
    assert validate_decision(good_dec(ticker="AMD"), "NVDA", "2025-06-06", ALLOWED)


def test_nonexistent_evidence_rejected():
    errs = validate_decision(good_dec(evidence_ids=["EDGAR-8K-999"]), "NVDA", "2025-06-06", ALLOWED)
    assert any("not in allowed" in e for e in errs)


def test_trade_without_evidence_rejected_but_no_trade_ok():
    assert validate_decision(good_dec(evidence_ids=[]), "NVDA", "2025-06-06", ALLOWED)
    assert validate_decision(good_dec(evidence_ids=[], action="NO_TRADE"), "NVDA", "2025-06-06", ALLOWED) == []


def test_bad_enum_confidence_and_date():
    assert validate_decision(good_dec(action="MAYBE"), "NVDA", "2025-06-06", ALLOWED)
    assert validate_decision(good_dec(confidence=1.4), "NVDA", "2025-06-06", ALLOWED)
    assert validate_decision(good_dec(decision_date="2025-06-07"), "NVDA", "2025-06-06", ALLOWED)
    assert validate_decision({"ticker": "NVDA"}, "NVDA", "2025-06-06", ALLOWED)


def fact(**kw):
    f = {"evidence_id": "EDGAR-8K-1", "event_type": "earnings", "claim": "c", "direction": "positive",
         "magnitude": "high", "quote": "up 56% from a year ago"}
    f.update(kw)
    return f


def test_extraction_quote_must_be_verbatim_and_id_real():
    ok = {"ticker": "NVDA", "summary": "s", "facts": [fact()]}
    assert validate_extraction(ok, "NVDA", DOCS) == []
    assert validate_extraction({**ok, "facts": [fact(quote="record profit of $90B")]}, "NVDA", DOCS)
    assert validate_extraction({**ok, "facts": [fact(evidence_id="EDGAR-8K-2")]}, "NVDA", DOCS)
    assert validate_extraction({**ok, "ticker": "XXXX"}, "NVDA", DOCS)


def test_technical_must_cite_snapshot():
    t = {"ticker": "NVDA", "trend": "uptrend", "momentum": "neutral", "volatility": "normal",
         "technical_bias": "bullish", "notes": "n", "evidence_ids": ["IND-1"]}
    assert validate_technical(t, "NVDA", "IND-1") == []
    assert validate_technical(t, "NVDA", "IND-2")
