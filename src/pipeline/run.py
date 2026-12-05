"""CLI: python -m pipeline.run {validate,decide,backtest} [--variants ...] [--limit N]"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import pandas as pd

from .backtest import buy_and_hold, simulate_trade, summarize
from .config import abspath, load_config
from .evidence import build_edgar_evidence, build_gdelt_evidence, decision_timestamp
from .indicators import compute_indicators
from .ingest import fetch_filing_list, fetch_gdelt_for_decision, fetch_prices_raw, parse_prices
from .llm_client import LLMClient
from .risk import apply_veto, data_ok, days_to_next_earnings, technical_rule
from .stages import LLM_VARIANTS, DecisionContext, run_llm_decision
from .validate import validate_identity, validate_prices, validate_timestamps
from datetime import datetime, timezone


def build_world(cfg: dict, with_evidence: bool = True) -> dict:
    px, events = parse_prices(fetch_prices_raw(cfg))
    px_ind = compute_indicators(px)
    filings = fetch_filing_list(cfg)
    cal = json.loads(abspath(cfg, "outputs/decision_dates.json").read_text(encoding="utf-8"))
    ev: list = []
    if with_evidence:
        ev = build_edgar_evidence(cfg, filings)
        arts: list = []
        for x in cal["decisions"]:
            arts += fetch_gdelt_for_decision(cfg, decision_timestamp(x["date"], cfg["decision_time_local"]))
        ev += build_gdelt_evidence(arts)
    return {"px": px_ind, "events": events, "filings": filings, "evidence": ev, "calendar": cal}


def cmd_validate(cfg: dict) -> dict:
    w = build_world(cfg, with_evidence=False)
    rep = {"prices": validate_prices(w["px"][["open", "high", "low", "close", "adjclose"]], w["events"]),
           "identity": validate_identity(w["filings"], cfg), "timestamps": validate_timestamps(w["filings"])}
    out = abspath(cfg, "outputs/validation_report.json")
    out.write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    print(json.dumps(rep, indent=1, default=str))
    return rep


def _dec_path(cfg: dict, variant: str) -> Path:
    return abspath(cfg, f"outputs/decisions_{variant}.jsonl")


def cmd_decide(cfg: dict, variants: list[str], limit: int | None) -> None:
    w = build_world(cfg, with_evidence=any(v in ("llm_full", "llm_masked") for v in variants))
    client = LLMClient(cfg)
    dates = [x["date"] for x in w["calendar"]["decisions"]][:limit]
    earn = w["calendar"]["earnings_release_dates"]
    for v in variants:
        done = {}
        p = _dec_path(cfg, v)
        if p.exists():
            done = {json.loads(l)["decision_date"]: 1 for l in p.read_text(encoding="utf-8").splitlines()}
        for d in dates:
            if d in done:
                continue
            row = w["px"].loc[pd.Timestamp(d)]
            if v == "technical_only":
                act = technical_rule(row) if data_ok(row) else "NO_TRADE"
                dec = {"ticker": cfg["ticker"], "decision_date": d, "action": act, "confidence": 1.0,
                       "rationale": "Rule: BUY if close>SMA50>SMA200 and RSI<70; SELL if close<SMA50<SMA200 and RSI>30; else HOLD.",
                       "evidence_ids": [f"IND-{d}"], "risks": [], "veto_applied": None}
                dec = apply_veto(dec, row=row, newest_evidence_age_days=0, d2e=None, cfg=cfg, uses_text=False)
            else:
                ctx = DecisionContext(d, row, w["evidence"], earn)
                dec = run_llm_decision(client, cfg, ctx, v)
            with open(p, "a", encoding="utf-8") as f:
                f.write(json.dumps(dec, ensure_ascii=False) + "\n")
            print(v, d, dec["action"], dec.get("confidence"), dec.get("veto_applied"), flush=True)


def cmd_backtest(cfg: dict) -> dict:
    w = build_world(cfg, with_evidence=False)
    px = w["px"]
    H = cfg["horizon_trading_days"]
    results, all_trades = {}, {}
    variants = [v for v in cfg["backtest"]["variants"] if v != "buy_and_hold"]
    for v in variants:
        p = _dec_path(cfg, v)
        if not p.exists():
            continue
        trades = []
        for line in p.read_text(encoding="utf-8").splitlines():
            dec = json.loads(line)
            row = px.loc[pd.Timestamp(dec["decision_date"])]
            t = simulate_trade(px, dec["decision_date"], dec["action"], float(row["atr14"]), cfg)
            t.update({"variant": v, "veto": dec.get("veto_applied"), "confidence": dec.get("confidence")})
            trades.append(t)
        all_trades[v] = trades
        results[v] = summarize(trades)
    dates = [x["date"] for x in w["calendar"]["decisions"]]
    # always-long over the same windows (sampled buy-and-hold), size 1, same costs
    bh_win = []
    for d in dates:
        t = simulate_trade(px, d, "BUY", 0.0, cfg, size=1.0, use_stop=False)
        t.update({"variant": "long_every_window", "veto": None, "confidence": None})
        bh_win.append(t)
    results["long_every_window"] = summarize(bh_win)
    all_trades["long_every_window"] = bh_win
    first = dates[0]
    last_i = px.index.get_loc(pd.Timestamp(dates[-1])) + H
    results["buy_and_hold"] = buy_and_hold(px, first, px.index[last_i], cfg)
    outp = abspath(cfg, "outputs")
    (outp / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    flat = [t for v in all_trades.values() for t in v]
    pd.DataFrame(flat).to_csv(outp / "trades.csv", index=False)
    print(pd.DataFrame(results).T.round(4).to_string())
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["validate", "decide", "backtest"])
    ap.add_argument("--variants", nargs="*", default=["technical_only", *LLM_VARIANTS])
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    cfg = load_config()
    if a.cmd == "validate":
        cmd_validate(cfg)
    elif a.cmd == "decide":
        cmd_decide(cfg, a.variants, a.limit)
    else:
        cmd_backtest(cfg)


if __name__ == "__main__":
    main()
