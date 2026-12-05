# DEVLOG — development prompts, corrections and observed failures

Coding agent: Claude Code (Sonnet; Opus for the pre-submission audit in §7). Pipeline LLM: local Qwen via llama.cpp (not the coding agent).
Entries are chronological; "Check" = what I verified myself instead of trusting generated code.

## 1. Planning
- **Prompt:** "Build the whole Pathway C project for NVDA (assignment PDF + feladat.md); Qwen server at the Tailscale address."
- **Decisions:** ticker NVDA; horizon 5 trading days; walk-forward over a pre-registered date list; five variants
  (buy-and-hold, rule-based technical, LLM full / masked / no-text); deterministic risk layer; CLAUDE.md written first.
- **Check:** probed the Qwen server (`/v1/models`, JSON-schema constrained call) before designing around it.
  Finding: the server is **llama.cpp, not vLLM**; the model is a *reasoning* model (separate `reasoning_content`); its
  self-reported knowledge cutoff is "early 2025" (unverified, treated as a claim, not a fact).

## 2. Data sources — failures and corrections
- Stooq (planned second price source) now serves a JavaScript proof-of-work page → unusable by scripts.
  **Correction:** independent verification replaced by (a) split/dividend reconciliation of Yahoo raw vs adjusted
  close (`validate_prices`), (b) re-computation of indicators by a separate implementation. *Limitation stated in report.*
- SEC `www.sec.gov` rejected the first generic User-Agent ("Undeclared Automated Tool"); SEC requires a contact in the UA.
  A placeholder contact is configured; real contact via `SEC_USER_AGENT` env var (no personal data committed).
- First exhibit selector returned XBRL `R1.htm` instead of the press release. **Fix:** exclude `R\d+.htm`, prefer
  `*pr*.htm`/`ex99*`. Re-fetched all filings.
- Validator flagged a genuine +31.5% day (2026-11-23) as an error. **Correction:** only *split-like ratios without a split
  event* are errors; large genuine moves are warnings.
- Validator flagged weekend filings as "acceptance earlier than filing date" (accepted Friday night, filed Monday).
  **Correction:** tolerance of 4 days; later-than-filing-date still an error.
- GDELT rate limit (1 request / 5 s, then long throttling): first design (82 weekly windows) was impractical.
  **Redesign:** one query per decision date, with `enddatetime` = decision moment (22 requests) — this also makes the
  fetch itself point-in-time bounded. Headline lookback fixed at 14 days.

## 3. Point-in-time
- Initial plan used a fixed 21:00 UTC decision time. **Caught before use:** in summer the NYSE close is 20:00 UTC and
  NVDA's earnings 8-K is accepted ~20:20 UTC, i.e. 21:00 UTC would have leaked the earnings release into the same-day
  decision. **Fix:** DST-aware close (`America/New_York` 16:00). Test `test_after_close_filing_same_day_not_visible_*`.
- Decision calendar generated from rules and **committed before the first LLM call** (git history).
  Earnings follow-up dates take precedence over regular dates within 5 trading days (no overlapping outcome windows);
  an earlier version contained 27 dates incl. near-duplicates and one date (2025-05-29) too close to the assumed cutoff.

## 4. Tests written by me / bugs they caught
- Indicators: hand-computed tiny cases (SMA3, RSI n=2 → 50 and 83.33, ATR n=2 → 2 and 3.5), naive reference
  implementation on a random walk, causality (truncation) test. Two real-data values (SMA50, RSI14 on 2025-08-28)
  re-computed with a plain-Python loop: `scripts/check_indicators.py` (equal to 1e-9).
- Test `test_no_outcome_window_raises` initially failed — the test, not the code, was wrong (off-by-one in fixture length).
- First `long_every_window` baseline reused the ATR stop with ATR≈0 (immediate stop-out). **Fix:** explicit
  `use_stop=False, size=1.0` for the sampled buy-and-hold baseline.

## 5. LLM stages — observed behaviour
- JSON-schema constrained decoding worked from the first call; reasoning tokens are logged but not used for decisions.
- Extraction stage requires a *verbatim quote* per fact; validator rejects facts whose quote is not found in the cited
  document (hallucination guard) and unknown evidence ids; invalid outputs are re-asked with the validator message,
  then become NO_TRADE (R7).
- Smoke test on two dates (before final runs, separate log): decisions cite real ids; rationale numbers (revenue
  $46.7B, guidance $54.0B, RSI 57.6, SMA50 169.95) match the sources and the independent indicator check.
  Observation: with only one 8-K older than 14 days the veto R1 fired (no fresh evidence) — behaving as designed.
- Prompts were **not tuned on outcomes**; v1 prompts are the ones used for all reported runs.

## 6. Run 1 → Run 2: GDELT coverage bug found in the outputs
- **Observation (after the first full run):** 11 of 22 decision dates had 0–1 visible evidence items, producing 3 R1
  (stale evidence) vetoes for `llm_full`. Inspecting the raw cache: the GDELT query for window
  [decision−14d, decision] returned articles with `seendate` **after** the window end (the API's date bounds are not a
  reliable guarantee), and `sort=datedesc` + 100 records only covered the final day(s). The point-in-time gate therefore
  (correctly) discarded most of them — **a leak that the gate caught, and a coverage defect in my retrieval**.
- **Decision:** treat as a data-collection defect (independent of outcomes): query with `sort=hybridrel`, 250 records,
  rely on the code-level gate rather than on the API bounds. Run 1 artefacts kept in `outputs/run1_datedesc/`
  and the raw cache in `data/raw/gdelt_run1_datedesc/` for transparency; prompts, model, parameters, calendar and risk
  rules were NOT changed between runs. `technical_only` and `llm_no_text` do not use news and were not re-run.
- Added test `test_gdelt_article_seen_after_decision_is_dropped`.
- Quote validator caught 5 hallucinated/non-verbatim quotes in run 1 (all fixed by one retry).
- **Failure (run 2):** while the machine was on a VPN (Qwen unreachable on the tailnet), 14 `llm_full` decisions were
  written as `R7_invalid_output` — a *transport* failure recorded as a model failure. Deleted those files and log lines;
  **fix:** an unreachable endpoint now raises `ConnectionError` and aborts the run (test added). Lesson: distinguish
  infrastructure faults from model faults in the audit trail.

## 7. Audit before submission → Run 3 (final)
Systematic review of code, inputs and outputs (prompted: "check the whole process and the final product").
Findings and fixes — prompts, model, parameters, calendar and risk rules unchanged:
1. **Anonymisation leaked identity.** In 37 of 69 masked calls the evidence ids contained NVIDIA's CIK
   (`EDGAR-8K-0001045810-…`); the CFO's name (9 calls), a bare "Huang" (4), the HQ city (15) and product names
   (Blackwell 29, H20 9) survived. **Fix:** opaque aliases (`DOC-01`…) for every document in masked runs (mapped back to
   real ids in the output), masking of CIK/SEC file numbers, executives, HQ address and flagship product names.
   Tests extended (`test_masked_variant_leaks_no_identity`, `test_identifiers_and_products_masked`).
2. **8-K text composition bug.** Operator-precedence error (`a or b and c`) duplicated the item text of 7 filings
   without exhibits; for the June 2026 notes offering the item text was dropped and an underwriting agreement shown
   instead. **Fix:** `compose_8k_body` = item text (no cover/signature) + exhibit 99.x only, each once. Tests added.
3. **Offline reproducibility claim was false for retried calls.** Only valid answers were cached, so the 7 calls whose
   first answer was rejected would hit the server on a re-run. **Fix:** every answered call is replayable; validator
   re-applied on replay. Test `test_replay_of_retried_call_needs_no_endpoint`; the notebook replays all 22 decisions
   with the network disabled.
4. `trades.csv`: the 22 rows of the "long every window" baseline had no variant label. Fixed.
5. `CLAUDE.md` still described the old fixed 21:00 UTC decision time. Fixed.
- Run 2 artefacts archived in `outputs/run2_pre_audit/`; `llm_full` and `llm_masked` re-run (Run 3). `technical_only`
  and `llm_no_text` are unaffected (no text input) and were not re-run.
- Added for submission: `notebooks/walkthrough.ipynb` (bilingual, offline), `VERIFICATION.md`/`VERIFICATION.hu.md`,
  `SUBMISSION_CHECKLIST.md`, `outputs/decision_log.csv`, `scripts/check_rationales.py`.
