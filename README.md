# NVDA — LLM-assisted, point-in-time-safe trading-analysis pipeline

Course project (Óbuda University, *Generative Language Models in Stock Trading*), **Pathway C – programming**.
Author: **Bence Bombera** (Neptun code: PL5SYE) · Repository: https://github.com/B0mbera/Application-of-Generative-Language-Models-in-Stock-Trading
Magyar változat: [README.hu.md](README.hu.md). Full write-up: [`report/report_en.pdf`](report/report_en.pdf) (3 pages; Hungarian: [`report/report_hu.pdf`](report/report_hu.pdf)).

The system produces BUY / SELL / HOLD / NO_TRADE recommendations for NVIDIA (NVDA) on pre-registered historical dates,
using only information available at each decision time, and evaluates them walk-forward against baselines.
It is a methodology study, **not** investment advice and not a profit claim.

```
ingest → validate → indicators → evidence (available_at gate) → LLM: analyst → LLM: technical → LLM: decision
       → output validation → deterministic risk veto (R1–R7) → walk-forward backtest (10 bps/side) + ablation
```

## Layout
| path | content |
|---|---|
| `CLAUDE.md` | functional specification (modules, schema, point-in-time rule, risk rules, tests) |
| `config.yaml` | every parameter (ticker, calendar, LLM endpoint, risk, costs) |
| `src/pipeline/` | `ingest, validate, indicators, evidence, masking, llm_client, schemas, stages, risk, backtest, run, assets` |
| `prompts/` | versioned prompts (`extraction_v1`, `technical_v1`, `decision_v1`) |
| `tests/` | 64 pytest tests (indicators, point-in-time leakage, validation, schemas, risk/NO_TRADE, backtest, client) |
| `data/raw/` | cached raw inputs (Yahoo chart JSON, EDGAR submissions + 8-K text, GDELT) → offline reproducible |
| `outputs/` | `decision_dates.json` (pre-registered), `decisions_*.jsonl`, `llm_log.jsonl`, `results.json`, `trades.csv`, `summary.json`, `evidence_register.csv`, `prompt_pack.md`, `examples.json`, `validation_report.json`, `decision_log.csv` (dated decision log with outcomes), `run1_datedesc/` + `run2_pre_audit/` (archived earlier runs, see DEVLOG) |
| `report/` | Typst sources of the EN and HU reports, figures |
| `notebooks/walkthrough.ipynb` | bilingual (EN/HU) offline walkthrough + verification notes, executed with outputs |
| `VERIFICATION.md` / `VERIFICATION.hu.md` | independent checks (indicator values, identity, timestamps, quotes, rationale numbers, offline replay) |
| `SUBMISSION_CHECKLIST.md` | every assignment requirement mapped to where it is met |
| `DEVLOG.md` | development prompts, corrections, failures |

## Setup
```bash
python -m venv .venv && source .venv/bin/activate      # Python 3.11+
pip install -r requirements.txt
export SEC_USER_AGENT="YourUniversityProject your.name@university.example"   # SEC requires a contact; do not commit it
```

## Reproduce
```bash
python -m pytest -q                                    # 64 tests, no network, no LLM needed
PYTHONPATH=src python scripts/fetch_all.py             # (optional) refresh the raw cache; cache is already committed
PYTHONPATH=src python scripts/make_decision_dates.py   # (already committed, regenerates the same list)
PYTHONPATH=src python scripts/check_indicators.py      # independent SMA50/RSI14 re-computation
PYTHONPATH=src python -m pipeline.run validate
PYTHONPATH=src python -m pipeline.run decide           # needs the LLM endpoint in config.yaml (llm.base_url / llm.model)
PYTHONPATH=src python -m pipeline.run backtest
PYTHONPATH=src python -m pipeline.assets               # figures, evidence register, prompt pack, examples
PYTHONPATH=src python scripts/check_rationales.py llm_full   # quote + rationale-number check
jupyter nbconvert --to notebook --execute --inplace notebooks/walkthrough.ipynb
python report/build.py                                 # compiles report_en.pdf and report_hu.pdf (pip package `typst`)
```
**Reproducing without the Qwen server:** every LLM call is cached by content hash in `outputs/llm_log.jsonl`;
`decide` re-reads the log and returns identical outputs without calling any endpoint.

## LLM interface
OpenAI-compatible `/v1/chat/completions`; swap model with `llm.base_url` + `llm.model` in `config.yaml`.
Used here: Qwen (35B-A3B MoE, BF16 GGUF) on a local llama.cpp server, temperature 0, seed 42, JSON-schema constrained
decoding. Reasoning tokens are logged but never used. All calls: `outputs/llm_log.jsonl` (prompt, response, params, timestamp, usage).

## Data sources and provenance
* Prices: Yahoo Finance chart API (raw split-adjusted OHLC + adjusted close, split/dividend events).
* Filings: SEC EDGAR submissions API; `acceptanceDateTime` → `available_at` (exact). 8-K text incl. exhibit 99.
* News: GDELT DOC 2.0 headlines; `seendate` (first crawl) → `available_at`, flagged `approximate`.

**Redistribution of the cached data.** SEC EDGAR filings are public U.S. government records and GDELT is an open
dataset (attribution: The GDELT Project). Yahoo Finance prices are subject to Yahoo's terms of use; the small cached
file `data/raw/yahoo_NVDA.json` is included solely so that this course project can be reproduced offline. It can be
deleted and re-downloaded with `scripts/fetch_all.py`.

## Known limitations (see report)
Single stock, 22 decisions → no statistical power; the model's knowledge cutoff is self-reported and the weight hash
was not recorded; anonymisation cannot hide reported figures or the fiscal calendar; headlines' true publication time
is not provable; second price source unavailable (Stooq blocked); the earnings calendar for R3 is derived from the 8-Ks.
