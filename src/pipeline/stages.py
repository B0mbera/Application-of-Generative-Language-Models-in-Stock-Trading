"""The three LLM stages (analyst -> technical analyst -> decision maker) + orchestration per decision date."""
from __future__ import annotations
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd

from .config import abspath
from .evidence import Evidence, decision_timestamp, select_for_prompt, visible_evidence
from .llm_client import LLMClient
from .masking import mask_text
from .risk import apply_veto, data_ok, days_to_next_earnings, invalid_output_decision
from .schemas import (DECISION_SCHEMA, EXTRACTION_SCHEMA, TECHNICAL_SCHEMA, validate_decision,
                      validate_extraction, validate_technical)

LLM_VARIANTS = ("llm_full", "llm_masked", "llm_no_text")


def load_prompt(cfg: dict, name: str, version: str = "v1") -> tuple[str, str]:
    t = abspath(cfg, f"prompts/{name}_{version}.md").read_text(encoding="utf-8")
    sys_part, user_part = t.split("### USER")
    return sys_part.replace("### SYSTEM", "").strip(), user_part.strip()


def fill(tpl: str, **kw) -> str:
    for k, v in kw.items():
        tpl = tpl.replace("{{" + k + "}}", str(v))
    return tpl


def snapshot_text(row: pd.Series, masked: bool) -> tuple[str, str]:
    """Returns (indicator snapshot, price snapshot). Masked variant exposes scale-free ratios only."""
    atr_pct = row["atr14"] / row["close"] * 100
    if masked:
        ind = (f"Close / SMA50 = {row['close'] / row['sma50']:.3f}; Close / SMA200 = {row['close'] / row['sma200']:.3f}; "
               f"SMA50 / SMA200 = {row['sma50'] / row['sma200']:.3f}; RSI14 = {row['rsi14']:.1f}; "
               f"ATR14 = {atr_pct:.2f}% of close")
        px = f"5-day return {row['ret_5d'] * 100:+.1f}%; 20-day return {row['ret_20d'] * 100:+.1f}%"
    else:
        ind = (f"Close = {row['close']:.2f} USD; SMA50 = {row['sma50']:.2f}; SMA200 = {row['sma200']:.2f}; "
               f"RSI14 = {row['rsi14']:.1f}; ATR14 = {row['atr14']:.2f} ({atr_pct:.2f}% of close)")
        px = (f"Close {row['close']:.2f} USD; open {row['open']:.2f}, high {row['high']:.2f}, low {row['low']:.2f}; "
              f"5-day return {row['ret_5d'] * 100:+.1f}%; 20-day return {row['ret_20d'] * 100:+.1f}%")
    return ind, px


def alias_ids(evs: list[Evidence], masked: bool) -> dict[str, str]:
    """real id -> id shown to the model. Masked runs get opaque ids (EDGAR accession numbers embed the CIK)."""
    return {e.id: (f"DOC-{i + 1:02d}" if masked else e.id) for i, e in enumerate(evs)}


def render_documents(evs: list[Evidence], masked: bool, ids: dict[str, str] | None = None) -> tuple[str, dict[str, str]]:
    ids = ids or {e.id: e.id for e in evs}
    parts, texts = [], {}
    for e in evs:
        txt = mask_text(e.text) if masked else e.text
        title = mask_text(e.title) if masked else e.title
        texts[ids[e.id]] = txt
        parts.append(f"[{ids[e.id]}] source={e.source}; available_at={e.available_at:%Y-%m-%d %H:%M} UTC; "
                     f"timestamp_quality={e.quality}; title={title}\n{txt}")
    return "\n\n".join(parts) if parts else "(no documents available)", texts


@dataclass
class DecisionContext:
    decision_date: str
    row: pd.Series
    evidence_all: list[Evidence]
    earnings_dates: list[str]
    trace: dict = field(default_factory=dict)


def run_llm_decision(client: LLMClient, cfg: dict, ctx: DecisionContext, variant: str) -> dict:
    """Run the 3 stages for one variant; apply deterministic veto; return the final decision dict."""
    assert variant in LLM_VARIANTS
    masked = variant == "llm_masked"
    use_text = variant != "llm_no_text"
    d = ctx.decision_date
    t_ticker = "XXXX" if masked else cfg["ticker"]
    company = "Company X" if masked else cfg["company_name"]
    ts = decision_timestamp(d, cfg["decision_time_local"])
    vis = visible_evidence(ctx.evidence_all, ts, cfg["evidence"]["lookback_days"],
                            cfg["evidence"]["headline_lookback_days"])   # <- point-in-time gate
    chosen = select_for_prompt(vis, cfg) if use_text else []
    ind_id, px_id = f"IND-{d}", f"PX-{d}"
    ind_txt, px_txt = snapshot_text(ctx.row, masked)
    ids = alias_ids(chosen, masked)
    back = {v: k for k, v in ids.items()}
    docs_txt, texts = render_documents(chosen, masked, ids)
    newest_age = (ts - vis[0].available_at).total_seconds() / 86400 if vis else None
    trace = {"variant": variant, "n_visible": len(vis), "n_prompt_docs": len(chosen),
             "evidence_ids_in_prompt": [e.id for e in chosen]}

    # ---- stage 1: evidence analyst
    facts: list[dict] = []
    if use_text:
        s, u = load_prompt(cfg, "extraction")
        ex_id = ids[chosen[0].id] if chosen else "EDGAR-8K-0000000000-00-000000"
        sys_p = fill(s, company_label=company, ticker_label=t_ticker, decision_date=d)
        usr_p = fill(u, decision_date=d, example_id=ex_id, documents=docs_txt)
        ex, errs = client.call_json("extraction", variant, d, sys_p, usr_p, EXTRACTION_SCHEMA,
                                    lambda o: validate_extraction(o, t_ticker, texts))
        if ex is None:
            trace["failed_stage"] = "extraction"
            return _finish(invalid_output_decision(cfg["ticker"], d, errs), ctx, trace, newest_age, cfg, use_text)
        facts = ex["facts"]
        trace["extraction_summary"] = ex["summary"]
    # ---- stage 2: technical analyst
    s, u = load_prompt(cfg, "technical")
    sys_p = fill(s, company_label=company, ticker_label=t_ticker, decision_date=d)
    usr_p = fill(u, ind_id=ind_id, snapshot=ind_txt)
    tech, errs = client.call_json("technical", variant, d, sys_p, usr_p, TECHNICAL_SCHEMA,
                                  lambda o: validate_technical(o, t_ticker, ind_id))
    if tech is None:
        trace["failed_stage"] = "technical"
        return _finish(invalid_output_decision(cfg["ticker"], d, errs), ctx, trace, newest_age, cfg, use_text)
    trace["technical"] = tech
    # ---- stage 3: decision maker
    allowed = {ind_id, px_id} | set(ids.values())
    s, u = load_prompt(cfg, "decision")
    facts_txt = json.dumps(facts, ensure_ascii=False, indent=1) if use_text else \
        "NONE - text evidence deliberately withheld in this ablation; decide from technical/price data only."
    sys_p = fill(s, company_label=company, ticker_label=t_ticker, decision_date=d)
    usr_p = fill(u, allowed_ids=", ".join(sorted(allowed)), facts=facts_txt,
                 technical=json.dumps(tech, ensure_ascii=False, indent=1), ind_id=ind_id, px_id=px_id, px=px_txt)
    dec, errs = client.call_json("decision", variant, d, sys_p, usr_p, DECISION_SCHEMA,
                                 lambda o: validate_decision(o, t_ticker, d, allowed))
    if dec is None:
        trace["failed_stage"] = "decision"
        return _finish(invalid_output_decision(cfg["ticker"], d, errs), ctx, trace, newest_age, cfg, use_text)
    dec["ticker"] = cfg["ticker"]           # map anonymised label back to the real ticker
    dec["evidence_ids"] = [back.get(i, i) for i in dec["evidence_ids"]]   # ...and aliases back to real ids
    dec["veto_applied"] = None
    return _finish(dec, ctx, trace, newest_age, cfg, use_text)


def _finish(dec: dict, ctx: DecisionContext, trace: dict, newest_age, cfg: dict, use_text: bool) -> dict:
    d2e = days_to_next_earnings(ctx.decision_date, ctx.earnings_dates)
    final = apply_veto(dec, row=ctx.row, newest_evidence_age_days=newest_age, d2e=d2e, cfg=cfg, uses_text=use_text)
    final["trace"] = {**trace, "newest_evidence_age_days": None if newest_age is None else round(newest_age, 2),
                      "days_to_next_earnings": d2e}
    return final
