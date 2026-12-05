"""Generate report assets: figures, evidence register, prompt pack, decision examples, summary json."""
from __future__ import annotations
import csv
import json
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from .config import abspath, load_config
from .run import _dec_path, build_world

COL = {"buy_and_hold": "#666666", "technical_only": "#1f77b4", "llm_full": "#d62728",
       "llm_masked": "#ff9896", "llm_no_text": "#9467bd", "long_every_window": "#bbbbbb"}


def pipeline_diagram(path):
    fig, ax = plt.subplots(figsize=(11, 2.3))
    ax.axis("off")
    boxes = [("Ingestion\nYahoo prices\nEDGAR 8-K\nGDELT news", "#e8eef7"), ("Validation\nOHLC/split/adj\nidentity\ntimestamps", "#e8eef7"),
             ("Indicators\nRSI14 SMA50/200\nATR14 (causal)", "#e8eef7"), ("Evidence store\navailable_at gate\navailable_at <= t", "#fff3cd"),
             ("LLM 1: Analyst\nfact extraction\nverbatim quotes", "#f8d7da"), ("LLM 2: Technical\nanalyst", "#f8d7da"),
             ("LLM 3: Decision\nmaker (JSON)", "#f8d7da"), ("Risk veto\nR1-R7 code\n(no LLM)", "#d4edda"),
             ("Walk-forward\nbacktest\n10 bps/side", "#e8eef7")]
    n = len(boxes)
    w, gap = 0.0925, 0.0195
    for i, (t, c) in enumerate(boxes):
        x = 0.005 + i * (w + gap)
        ax.add_patch(plt.Rectangle((x, 0.28), w, 0.5, transform=ax.transAxes, fc=c, ec="#333", lw=1))
        ax.text(x + w / 2, 0.53, t, transform=ax.transAxes, ha="center", va="center", fontsize=5.6)
        if i < n - 1:
            ax.annotate("", xy=(x + w + gap, 0.53), xytext=(x + w, 0.53), xycoords="axes fraction",
                        arrowprops=dict(arrowstyle="->", lw=1.1))
    ax.text(0.005, 0.12, "Blue = deterministic data/evaluation code   Yellow = point-in-time gate   "
            "Red = Qwen (local, temperature 0, seed 42, JSON-schema decoding)   Green = deterministic risk code",
            transform=ax.transAxes, fontsize=7.2, color="#333")
    fig.savefig(path, dpi=220, bbox_inches="tight")
    plt.close(fig)


def load_decisions(cfg, v):
    p = _dec_path(cfg, v)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def main():
    cfg = load_config()
    out = abspath(cfg, "outputs")
    rep = abspath(cfg, "report/fig")
    rep.mkdir(parents=True, exist_ok=True)
    w = build_world(cfg, with_evidence=True)
    px = w["px"]
    results = json.loads((out / "results.json").read_text(encoding="utf-8"))
    trades = pd.read_csv(out / "trades.csv")
    pipeline_diagram(rep / "pipeline.png")

    # --- equity curves (trade-by-trade, ordered by decision date)
    fig, ax = plt.subplots(figsize=(7.2, 2.7))
    dates = sorted(trades["date"].unique())
    x = pd.to_datetime(dates)
    for v, g in trades.groupby("variant"):
        if v == "long_every_window":   # not comparable (see report); kept in the table only
            continue
        g = g.sort_values("date")
        eq = (1 + g["net"]).cumprod().tolist()
        ax.step(pd.to_datetime(g["date"]), eq, where="post", label=v, color=COL.get(v), lw=1.6 if v.startswith("llm") else 1.2)
    bh = px["close"].reindex(pd.to_datetime(dates)) / px["close"].loc[pd.Timestamp(dates[0])]
    ax.plot(bh.index, bh.values, color=COL["buy_and_hold"], lw=1.2, ls="--", label="buy_and_hold (price)")
    ax.axhline(1, color="k", lw=0.5)
    ax.set_ylabel("equity (start = 1)")
    ax.legend(fontsize=6.5, ncol=3, frameon=False)
    ax.grid(alpha=0.25)
    ax.tick_params(labelsize=7)
    fig.autofmt_xdate()
    fig.savefig(rep / "equity.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    # --- agreement between variants & action distribution
    decs = {v: {d["decision_date"]: d for d in load_decisions(cfg, v)} for v in
            ["technical_only", "llm_full", "llm_masked", "llm_no_text"]}
    summary = {"results": results, "action_counts": {}, "veto_counts": {}, "agreement": {}}
    for v, dd in decs.items():
        summary["action_counts"][v] = dict(Counter(d["action"] for d in dd.values()))
        summary["veto_counts"][v] = dict(Counter(d.get("veto_applied") or "none" for d in dd.values()))
    def agree(a, b, key="action"):
        common = [d for d in decs[a] if d in decs[b]]
        return {"n": len(common), "same_action": sum(decs[a][d][key] == decs[b][d][key] for d in common) if common else 0}
    summary["agreement"] = {"full_vs_masked": agree("llm_full", "llm_masked"),
                            "full_vs_no_text": agree("llm_full", "llm_no_text"),
                            "full_vs_technical": agree("llm_full", "technical_only")}
    # raw (pre-veto) action agreement full vs masked
    def raw(d): return d.get("original_action", d["action"])
    common = [d for d in decs["llm_full"] if d in decs["llm_masked"]]
    summary["agreement"]["full_vs_masked_pre_veto"] = {
        "n": len(common), "same_action": sum(raw(decs["llm_full"][d]) == raw(decs["llm_masked"][d]) for d in common)}
    # GDELT raw coverage: articles whose seendate is later than the decision moment (dropped by the gate)
    from datetime import timedelta, datetime, timezone
    from .evidence import decision_timestamp
    g_total = g_future = g_title = 0
    for x in w["calendar"]["decisions"]:
        ts = decision_timestamp(x["date"], cfg["decision_time_local"])
        key = f"{ts - timedelta(days=cfg['evidence']['headline_lookback_days']):%Y%m%d%H%M%S}_{ts:%Y%m%d%H%M%S}"
        f = abspath(cfg, cfg["data"]["cache_dir"]) / "gdelt" / f"{key}.json"
        for a in json.loads(f.read_text(encoding="utf-8")):
            g_total += 1
            g_future += datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc) > ts
    summary["gdelt_raw"] = {"articles": g_total, "seen_after_decision": g_future}
    # LLM-call stats
    log = [json.loads(l) for l in (out / "llm_log.jsonl").read_text(encoding="utf-8").splitlines()] if (out / "llm_log.jsonl").exists() else []
    summary["llm_calls"] = {"total": len(log), "invalid_attempts": sum(not r["valid"] for r in log),
                            "completion_tokens": sum((r.get("usage") or {}).get("completion_tokens", 0) for r in log),
                            "prompt_tokens": sum((r.get("usage") or {}).get("prompt_tokens", 0) for r in log),
                            "by_stage": dict(Counter(r["stage"] for r in log))}

    # --- examples (selected by fixed rule, not by outcome)
    tr = trades.set_index(["variant", "date"])
    full = load_decisions(cfg, "llm_full")
    kinds = {x["date"]: x["kind"] for x in w["calendar"]["decisions"]}
    def ex(d, label):
        t = tr.loc[("llm_full", d["decision_date"])]
        return {"label": label, "date": d["decision_date"], "kind": kinds[d["decision_date"]], "action": d["action"],
                "original_action": d.get("original_action"), "confidence": d["confidence"], "veto": d.get("veto_applied"),
                "evidence_ids": d["evidence_ids"], "rationale": d["rationale"], "risks": d["risks"],
                "net_return": float(t["net"]), "ret_5d_stock": float(t["buyhold_5d"]), "size": float(t["size"]),
                "stopped": bool(t["stopped"]), "trace": d.get("trace", {})}
    examples = []
    a = next((d for d in full if kinds[d["decision_date"]] == "earnings_followup" and d["action"] in ("BUY", "SELL")), None)
    b = next((d for d in full if d.get("veto_applied") and d["veto_applied"] != "R7_invalid_output"), None)
    c = next((d for d in full if kinds[d["decision_date"]] == "regular" and d["action"] in ("BUY", "SELL")), None)
    for d, lab in ((a, "first earnings follow-up trade"), (b, "first vetoed decision"), (c, "first regular-date trade")):
        if d:
            examples.append(ex(d, lab))
    if b is None:   # no veto fired in the final run: show the first veto of the archived run 1 (clearly labelled)
        r1 = abspath(cfg, "outputs/run1_datedesc/decisions_llm_full.jsonl")
        if r1.exists():
            d = next((json.loads(l) for l in r1.read_text(encoding="utf-8").splitlines()
                      if json.loads(l).get("veto_applied") and json.loads(l)["veto_applied"] != "R7_invalid_output"), None)
            if d:
                i = px.index.get_loc(pd.Timestamp(d["decision_date"]))
                examples.append({"label": "first vetoed decision (run 1)", "date": d["decision_date"],
                                 "kind": kinds[d["decision_date"]], "action": d["action"],
                                 "original_action": d.get("original_action"), "confidence": d["confidence"],
                                 "veto": d["veto_applied"], "evidence_ids": d["evidence_ids"], "rationale": d["rationale"],
                                 "risks": d["risks"], "net_return": 0.0,
                                 "ret_5d_stock": float(px["close"].iloc[i + cfg["horizon_trading_days"]] / px["close"].iloc[i] - 1),
                                 "size": 0.0, "stopped": False, "trace": d.get("trace", {})})
    (out / "examples.json").write_text(json.dumps(examples, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")

    # --- dated decision log: every variant, every date, with the later outcome (spreadsheet-friendly)
    rows = []
    for v in ("technical_only", "llm_no_text", "llm_masked", "llm_full"):
        for d in load_decisions(cfg, v):
            t = tr.loc[(v, d["decision_date"])]
            rows.append({"decision_date": d["decision_date"], "kind": kinds[d["decision_date"]], "variant": v,
                         "action": d["action"], "llm_action_before_veto": d.get("original_action", d["action"]),
                         "confidence": d.get("confidence"), "veto": d.get("veto_applied"),
                         "evidence_ids": ";".join(d.get("evidence_ids", [])),
                         "close_t": round(float(t["entry"]), 4), "position_size": round(float(t["size"]), 4),
                         "stock_return_5d": round(float(t["buyhold_5d"]), 6), "stopped": bool(t["stopped"]),
                         "net_return": round(float(t["net"]), 6)})
    pd.DataFrame(rows).sort_values(["decision_date", "variant"]).to_csv(out / "decision_log.csv", index=False)

    # --- evidence register
    used = {}
    for v in ("llm_full", "llm_masked"):
        for d in load_decisions(cfg, v):
            for i in d.get("trace", {}).get("evidence_ids_in_prompt", []):
                used.setdefault(i, set()).add(d["decision_date"])
    with open(out / "evidence_register.csv", "w", newline="", encoding="utf-8") as f:
        cw = csv.writer(f)
        cw.writerow(["id", "source", "available_at_utc", "timestamp_quality", "title", "url", "n_decisions_used_in", "first_used", "last_used"])
        for e in sorted(w["evidence"], key=lambda e: e.available_at):
            u = sorted(used.get(e.id, []))
            if u:
                cw.writerow([e.id, e.source, e.available_at.isoformat(), e.quality, e.title, e.url, len(u), u[0], u[-1]])

    # --- prompt pack
    pp = ["# Prompt pack (verbatim)\n"]
    for name in ("extraction", "technical", "decision"):
        pp.append(f"\n## {name}_v1.md\n\n```\n{(abspath(cfg, f'prompts/{name}_v1.md')).read_text(encoding='utf-8')}\n```\n")
    pp.append("\n## Model / parameters\n\n"
              f"- model: `{cfg['llm']['model']}` served by llama.cpp (OpenAI-compatible `/v1/chat/completions`)\n"
              f"- temperature {cfg['llm']['temperature']}, seed {cfg['llm']['seed']}, max_tokens {cfg['llm']['max_tokens']}, "
              "response_format = json_schema (strict)\n- every call (prompt, response, reasoning, usage, timestamp): `outputs/llm_log.jsonl`\n")
    # representative logged input/output: the first valid call of each stage for the full variant
    pp.append("\n## Representative logged calls (verbatim from `outputs/llm_log.jsonl`, user prompt truncated)\n")
    shown = set()
    for r in log:
        key = r["stage"]
        if r.get("valid") and r["variant"] == "llm_full" and key not in shown:
            shown.add(key)
            u = r["user"] if len(r["user"]) < 2500 else r["user"][:2500] + "\n[... truncated ...]"
            pp.append(f"\n### {key} — decision date {r['decision_date']}, attempt {r['attempt']}, "
                      f"latency {r.get('latency_s')} s, usage {r.get('usage')}\n\n**User prompt:**\n\n```\n{u}\n```\n\n"
                      f"**Model output (JSON):**\n\n```json\n{r['response_content']}\n```\n")
    (out / "prompt_pack.md").write_text("".join(pp), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
