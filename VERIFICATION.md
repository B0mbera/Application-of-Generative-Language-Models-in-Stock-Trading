# Verification notes

What I checked independently instead of trusting the generated code or the model. Every check can be re-run:
`notebooks/walkthrough.ipynb` (offline) or the commands given below. Magyar változat: [VERIFICATION.hu.md](VERIFICATION.hu.md).

| # | Check | Method | Result |
|---|---|---|---|
| V1 | SMA50 on 2025-08-28 | plain-Python re-computation (no pandas), `scripts/check_indicators.py`; Excel recipe below | 169.948000 = pipeline (abs. diff < 1e-9) |
| V2 | RSI14 (Wilder) on 2025-08-28 | same, independent loop | 57.579100 = pipeline (abs. diff < 1e-9) |
| V3 | Company identity | SEC submissions: name/CIK/tickers vs config; Yahoo `symbol` | NVIDIA CORP, CIK 0001045810, NVDA ✓ |
| V4 | Timestamps / point-in-time | acceptance vs filing date; DST-aware close; tests inject future and after-close filings | earnings 8-K accepted 2025-08-27 20:22 UTC invisible at that day's close (20:00 UTC), visible next day ✓; 301 of 5,500 GDELT articles returned for windows ending at the decision moment had `seendate` after it and were dropped ✓ |
| V5 | Output format | JSON-schema constrained decoding + semantic validator (ticker, date, enums, ranges, ids) | all 132 stage outputs of the two text variants (22 dates × 3 stages × 2) valid; 6 attempts rejected (non-verbatim quotes) and fixed by one retry; 0 R7. Identical requests are answered from the cache (llm_full's technical prompt equals llm_no_text's) |
| V6 | Evidence references and quotes | `scripts/check_rationales.py` re-checks every logged quote against the cited document | llm_full 169/169, llm_masked 170/170 quotes verbatim ✓ |
| V7 | Numbers in rationales | every number in every rationale looked up in the inputs the model saw (exact or rounded) | 538 numbers (llm_full): 531 found; 7 reviewed by hand → all derived or model forecasts, none invented (table below) |
| V8 | Price data | raw vs adjusted reconciliation (factor changes only on ex-dividend dates), split continuity (10:1 on 2024-06-10), OHLC bounds, gaps | pass; one genuine +31.5 % day (2026-11-23) flagged. No second vendor (Stooq blocks scripts) — limitation |
| V9 | Masking (look-ahead ablation) | regex scan of all masked prompts for name, ticker, CIK, CEO/CFO, HQ, product names | 0 of 67 masked calls contain any of them ✓ (an audit found leaks in run 2 → fixed, see DEVLOG §7) |
| V10 | Reproducibility | all 22 `llm_full` decisions recomputed with the network disabled (cache replay) | 22/22 identical (notebook §7) |
| V11 | Pre-registration | `git log -- outputs/decision_dates.json`, `prompts/`, risk parameters | dates and prompts unchanged since the first commit (before any LLM call) ✓ |
| V12 | Test suite | `python -m pytest -q` | 64 passed |

## V1–V2: Excel recipe (data: `outputs/indicator_check.csv`)
* `SMA50 = AVERAGE(last 50 values of close)` up to 2025-08-28.
* RSI14 (Wilder): change = close − previous close; gain = MAX(change,0), loss = MAX(−change,0);
  first average gain/loss = AVERAGE of the first 14 changes; afterwards `avg = (previous_avg*13 + current)/14`;
  `RSI = 100 − 100/(1 + avg_gain/avg_loss)`.

## V7: manual review of the numbers not literally present in the inputs (llm_full)
| Date | Number in rationale | Verdict |
|---|---|---|
| 2025-10-24 | "drift of roughly 1.5–3 %" | model's own forecast (interpretation), not a fact |
| 2026-02-26 | "~14.5 % sequential growth" | derived: 78.0 / 68.1 − 1 = 14.5 % ✓ |
| 2026-05-08 | "50" | false positive ("50-day") |
| 2026-06-05 | "~4.4 % intraday reversal" | derived: 205.10 / 214.53 − 1 = −4.4 % ✓ |
| 2026-07-02 | "1.5–2.5 % five-day move" | model's own forecast (interpretation) |
| 2026-08-27 | "Confidence is held at 0.6" | the model's own confidence value |
| (masked) 2025-11-20 | "~14 % sequential", "0.6" | derived 65.0 / 57.0 − 1 = 14.0 % ✓; own confidence |

## Source facts vs. model interpretation
* **Verified source facts**: the extracted facts (`claim` + verbatim `quote` + `evidence_id`), checked by code at run
  time and again from the log (V6); prices and indicators (V1–V2, V8).
* **Model interpretation**: direction/magnitude labels, the technical read, the rationale, the confidence and the
  action. They are logged verbatim and never treated as facts.

## Development-side verification
Corrections of AI-generated code found by these checks (timestamp leak via a fixed UTC hour, wrong exhibit selection,
GDELT coverage, masking leaks, 8-K text duplication, cache gap, mislabelled baseline rows) are listed in `DEVLOG.md`.
