"""JSON schemas (used for constrained decoding) + semantic validators (ticker, evidence ids, quotes)."""
from __future__ import annotations
import re
from jsonschema import Draft202012Validator

EVENT_TYPES = ["earnings", "guidance", "management_change", "legal_regulatory", "product_demand",
               "macro_geopolitics", "capital_return", "other"]
ACTIONS = ["BUY", "SELL", "HOLD", "NO_TRADE"]

EXTRACTION_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["ticker", "facts", "summary"],
    "properties": {
        "ticker": {"type": "string"},
        "summary": {"type": "string"},
        "facts": {"type": "array", "maxItems": 8, "items": {
            "type": "object", "additionalProperties": False,
            "required": ["evidence_id", "event_type", "claim", "direction", "magnitude", "quote"],
            "properties": {
                "evidence_id": {"type": "string"},
                "event_type": {"type": "string", "enum": EVENT_TYPES},
                "claim": {"type": "string"},
                "direction": {"type": "string", "enum": ["positive", "negative", "neutral", "mixed"]},
                "magnitude": {"type": "string", "enum": ["low", "medium", "high"]},
                "quote": {"type": "string"},
            }}},
    },
}

TECHNICAL_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["ticker", "trend", "momentum", "volatility", "technical_bias", "notes", "evidence_ids"],
    "properties": {
        "ticker": {"type": "string"},
        "trend": {"type": "string", "enum": ["uptrend", "downtrend", "sideways"]},
        "momentum": {"type": "string", "enum": ["overbought", "oversold", "neutral"]},
        "volatility": {"type": "string", "enum": ["low", "normal", "high"]},
        "technical_bias": {"type": "string", "enum": ["bullish", "bearish", "neutral"]},
        "notes": {"type": "string"},
        "evidence_ids": {"type": "array", "items": {"type": "string"}},
    },
}

DECISION_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["ticker", "decision_date", "action", "confidence", "rationale", "evidence_ids", "risks"],
    "properties": {
        "ticker": {"type": "string"},
        "decision_date": {"type": "string"},
        "action": {"type": "string", "enum": ACTIONS},
        "confidence": {"type": "number"},
        "rationale": {"type": "string"},
        "evidence_ids": {"type": "array", "items": {"type": "string"}},
        "risks": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
    },
}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[“”\"']", "", s)).strip().lower()


def _schema_errors(obj, schema) -> list[str]:
    return [f"schema: {'/'.join(map(str, e.path))}: {e.message}" for e in Draft202012Validator(schema).iter_errors(obj)]


def validate_extraction(obj: dict, ticker_label: str, docs: dict[str, str]) -> list[str]:
    """docs: evidence_id -> source text. Every fact must cite a provided doc and quote it verbatim."""
    errs = _schema_errors(obj, EXTRACTION_SCHEMA)
    if errs:
        return errs
    if obj["ticker"] != ticker_label:
        errs.append(f"ticker '{obj['ticker']}' != '{ticker_label}'")
    for i, f in enumerate(obj["facts"]):
        if f["evidence_id"] not in docs:
            errs.append(f"facts[{i}]: unknown evidence_id {f['evidence_id']}")
        elif _norm(f["quote"]) not in _norm(docs[f["evidence_id"]]):
            errs.append(f"facts[{i}]: quote not found verbatim in {f['evidence_id']}")
    return errs


def validate_technical(obj: dict, ticker_label: str, ind_id: str) -> list[str]:
    errs = _schema_errors(obj, TECHNICAL_SCHEMA)
    if errs:
        return errs
    if obj["ticker"] != ticker_label:
        errs.append(f"ticker '{obj['ticker']}' != '{ticker_label}'")
    if ind_id not in obj["evidence_ids"]:
        errs.append(f"must cite {ind_id}")
    return errs


def validate_decision(obj: dict, ticker_label: str, decision_date: str, allowed_ids: set[str]) -> list[str]:
    errs = _schema_errors(obj, DECISION_SCHEMA)
    if errs:
        return errs
    if obj["ticker"] != ticker_label:
        errs.append(f"ticker '{obj['ticker']}' != '{ticker_label}'")
    if obj["decision_date"] != decision_date:
        errs.append(f"decision_date '{obj['decision_date']}' != '{decision_date}'")
    if not 0.0 <= obj["confidence"] <= 1.0:
        errs.append("confidence outside [0,1]")
    bad = [e for e in obj["evidence_ids"] if e not in allowed_ids]
    if bad:
        errs.append(f"evidence_ids not in allowed list: {bad}")
    if obj["action"] != "NO_TRADE" and not obj["evidence_ids"]:
        errs.append("non-NO_TRADE action must cite evidence_ids")
    if len(obj["rationale"].strip()) < 20:
        errs.append("rationale too short")
    return errs
