# CLAUDE.md — Functional specification

Course project (Óbuda University, *Generative Language Models in Stock Trading*), **Pathway C**.
Goal: a repeatable, point-in-time-safe, LLM-assisted analysis workflow for **NVDA** producing
BUY / SELL / HOLD / NO_TRADE decisions, evaluated walk-forward against baselines. Profit is NOT the goal;
methodological honesty is. Negative results are reported as they are.

## Two kinds of "agents" — do not confuse them
* The *coding agent* (Claude Code) writes the code. Logged in DEVLOG.md.
* The *pipeline agents* (analyst / technical analyst / decision maker) are Qwen calls at run time. Risk veto is
  deterministic code, never an LLM.

## Pipeline
`ingest → validate → indicators → evidence (point-in-time) → LLM extraction → LLM technical read → LLM decision
→ output validation → risk veto → backtest (walk-forward, costs, baselines, ablation)`

## Modules (src/pipeline)
| module | responsibility |
|---|---|
| config.py | load config.yaml |
| ingest.py | Yahoo chart API prices (raw + adjusted + split/dividend events), SEC EDGAR submissions + 8-K documents (acceptanceDateTime → available_at), GDELT headlines (seendate → available_at). Raw JSON cached under data/raw |
| validate.py | price sanity (duplicates, gaps, OHLC bounds, split continuity, adj/raw reconciliation), ticker/CIK identity, timestamp checks |
| indicators.py | RSI(14, Wilder), SMA50/SMA200, ATR(14, Wilder). Uses data up to and including day t only |
| evidence.py | `Evidence` records (id, source, available_at, text, quality flag) and `visible_evidence(decision_ts)`; the ONLY gate to LLM input. 8-K text = item text (no cover/signature) + exhibit 99.x, each once |
| masking.py | anonymisation for the look-ahead ablation: company, ticker, CIK, executives, HQ address, flagship product names; masked runs also get opaque evidence ids (DOC-01…) |
| llm_client.py | OpenAI-compatible client (base_url+model from config), JSON-schema constrained decoding, retry, JSONL log of every call, content-hash cache |
| schemas.py | JSON schemas + semantic validator (ticker, evidence ids ⊆ provided, enums, ranges) |
| stages.py | the three LLM stages and orchestration per decision date and variant |
| risk.py | deterministic veto rules + ATR position sizing |
| backtest.py | trade simulation (5-day horizon, ATR stop, 10 bps/side), baselines, metrics |
| run.py | CLI: `python -m pipeline.run {ingest,decide,backtest,all}` |

## Point-in-time rule (hard)
No datum with `available_at > decision_ts` may reach any prompt, indicator or rule. Decision time = close of the
decision day: 16:00 America/New_York, DST-aware (20:00 UTC in summer, 21:00 UTC in winter). Prices of day t are available at close of t. An earnings 8-K filed after the close on day t
is NOT visible on day t. News whose publication time cannot be proven is flagged `availability=approximate`
(GDELT seendate = first crawl time, an upper bound on the true publication time → safe direction).
Enforced in `evidence.visible_evidence`, covered by tests that inject future documents.

## Decision schema
```json
{"ticker":"NVDA","decision_date":"2025-06-06","action":"BUY|SELL|HOLD|NO_TRADE","confidence":0.0,
 "rationale":"...","evidence_ids":["EDGAR-...","IND-2025-06-06"],"risks":["..."],"veto_applied":null}
```
Semantics: BUY = long, SELL = short, HOLD/NO_TRADE = flat for the horizon (HOLD = deliberate view, NO_TRADE = abstain /
vetoed). `veto_applied` is set only by risk.py (rule id) and then action is forced to NO_TRADE.

## Risk rules (risk.py, deterministic)
R1 stale evidence: newest visible evidence older than 14 days → NO_TRADE.
R2 low confidence (<0.55) → NO_TRADE.
R3 earnings blackout: decision within 3 calendar days before a known earnings release → NO_TRADE.
R4 ATR stop: 2×ATR(14) protective stop, evaluated on daily highs/lows during the holding window.
R5 position size: min(max_position, risk_per_trade / (stop distance %)).
R6 insufficient history / invalid data → NO_TRADE.
R7 invalid LLM output after retries → NO_TRADE (veto id `R7_invalid_output`).

## Evaluation
Walk-forward over the pre-registered date list (outputs/decision_dates.json, committed before the first LLM call).
Variants: buy_and_hold, technical_only (rule-based, no LLM), llm_full, llm_masked (anonymised), llm_no_text (prices+
indicators only). Cost 10 bps per side. Metrics: total return, max drawdown, hit rate, trades, exposure.

## Test expectations (pytest)
Indicators vs independent reference; point-in-time leakage; missing data; stale source; low confidence; blackout;
NO_TRADE branch; schema/evidence/ticker validation; masking; backtest cost arithmetic and stop logic.

## Conventions
Everything configurable lives in config.yaml. Temperature 0, seed 42. No secrets in the repo. Prompts are versioned
files in prompts/ and copied verbatim into the LLM log.
