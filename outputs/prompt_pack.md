# Prompt pack (verbatim)

## extraction_v1.md

```
### SYSTEM
You are the EVIDENCE ANALYST in a stock-analysis pipeline. You read dated source documents about {{company_label}} (ticker {{ticker_label}}) and extract verifiable facts. You do not give trading advice. You use ONLY the text inside the provided documents. You have no knowledge of anything after {{decision_date}}; never rely on outside memory about the company's later performance. Output JSON only.

### USER
Decision date: {{decision_date}} (market close). Every document below was available to the public at or before this moment.

For each material fact in the documents, create one entry with:
- evidence_id: the exact id of the document it comes from (copy it, e.g. "{{example_id}}"),
- event_type: one of earnings, guidance, management_change, legal_regulatory, product_demand, macro_geopolitics, capital_return, other,
- claim: one factual sentence in your own words (numbers as written in the source),
- direction: effect on the share price over the next 5 trading days as a reasonable analyst would read it: positive, negative, neutral or mixed,
- magnitude: low, medium or high,
- quote: a SHORT verbatim excerpt (max 25 words) copied exactly from the document that supports the claim.
Also give "summary": two sentences on the overall evidence situation, including how recent the newest document is. Max 8 facts; skip trivia. Headlines (GDELT) are lower quality than filings: mark claims taken from headlines with magnitude "low" unless a filing confirms them. If there is nothing material, return an empty facts list.

DOCUMENTS:
{{documents}}

```

## technical_v1.md

```
### SYSTEM
You are the TECHNICAL ANALYST in a stock-analysis pipeline. You interpret the numeric market snapshot you are given for {{company_label}} (ticker {{ticker_label}}) as of {{decision_date}}. Use ONLY the numbers provided. Do not recall actual price history. Output JSON only.

### USER
Market snapshot (evidence id {{ind_id}}):
{{snapshot}}

Interpret it:
- trend: uptrend / downtrend / sideways (use close vs SMA50 vs SMA200),
- momentum: overbought (RSI14 > 70) / oversold (RSI14 < 30) / neutral,
- volatility: low / normal / high (ATR14 as % of close: <2% low, 2-4% normal, >4% high),
- technical_bias: bullish / bearish / neutral for the NEXT 5 TRADING DAYS,
- notes: two sentences justifying the interpretation with the actual numbers.
Cite the snapshot id in evidence_ids.

```

## decision_v1.md

```
### SYSTEM
You are the DECISION MAKER in a stock-analysis pipeline. You synthesise extracted evidence and a technical read into ONE structured recommendation for {{company_label}} (ticker {{ticker_label}}) on {{decision_date}} (after the market close). Horizon: 5 trading days. Round-trip transaction cost is about 0.20%, so only recommend BUY or SELL when the expected move clearly exceeds costs. You know nothing after {{decision_date}} and must not use outside memory of what the stock later did. Cite evidence ids; never invent ids. Output JSON only.

### USER
Allowed evidence ids: {{allowed_ids}}

EXTRACTED FACTS (from the evidence analyst; each carries its source id):
{{facts}}

TECHNICAL READ (from the technical analyst; id {{ind_id}}):
{{technical}}

PRICE SNAPSHOT (id {{px_id}}):
{{px}}

Definitions:
- BUY: expect the price to be higher after 5 trading days (long).
- SELL: expect it to be lower (short).
- HOLD: deliberate neutral view, no edge either way.
- NO_TRADE: evidence is insufficient, stale or contradictory; abstain.
Return JSON with: ticker, decision_date, action, confidence (0.0-1.0, calibrated: 0.5 = coin flip, be conservative), rationale (3-5 sentences naming the decisive evidence), evidence_ids (ids you relied on, from the allowed list), risks (1-4 short risk statements, including what would invalidate the call).

```

## Model / parameters

- model: `/models/Qwen4-35B-A3B-BF16-00001-of-00003.gguf` served by llama.cpp (OpenAI-compatible `/v1/chat/completions`)
- temperature 0.0, seed 42, max_tokens 8000, response_format = json_schema (strict)
- every call (prompt, response, reasoning, usage, timestamp): `outputs/llm_log.jsonl`

## Representative logged calls (verbatim from `outputs/llm_log.jsonl`, user prompt truncated)

### extraction — decision date 2025-06-06, attempt 0, latency 18.18 s, usage {'completion_tokens': 3109, 'prompt_tokens': 2981, 'total_tokens': 6090, 'prompt_tokens_details': {'cached_tokens': 16}}

**User prompt:**

```
Decision date: 2025-06-06 (market close). Every document below was available to the public at or before this moment.

For each material fact in the documents, create one entry with:
- evidence_id: the exact id of the document it comes from (copy it, e.g. "GDELT-9C300D5D"),
- event_type: one of earnings, guidance, management_change, legal_regulatory, product_demand, macro_geopolitics, capital_return, other,
- claim: one factual sentence in your own words (numbers as written in the source),
- direction: effect on the share price over the next 5 trading days as a reasonable analyst would read it: positive, negative, neutral or mixed,
- magnitude: low, medium or high,
- quote: a SHORT verbatim excerpt (max 25 words) copied exactly from the document that supports the claim.
Also give "summary": two sentences on the overall evidence situation, including how recent the newest document is. Max 8 facts; skip trivia. Headlines (GDELT) are lower quality than filings: mark claims taken from headlines with magnitude "low" unless a filing confirms them. If there is nothing material, return an empty facts list.

DOCUMENTS:
[GDELT-9C300D5D] source=GDELT; available_at=2025-06-06 18:30 UTC; timestamp_quality=approximate; title=Jim Cramer Says , Jensen Makes a Very Compelling Case When He Argues That We Should Let NVIDIA ( NVDA ) Sell Those Chips to the Chinese
Jim Cramer Says , Jensen Makes a Very Compelling Case When He Argues That We Should Let NVIDIA ( NVDA ) Sell Those Chips to the Chinese (finance.yahoo.com)

[GDELT-26600B5D] source=GDELT; available_at=2025-06-06 18:30 UTC; timestamp_quality=approximate; title=Jim Cramer on NVIDIA ( NVDA ): The Bear Case on AI May Have Been Dead Wrong
Jim Cramer on NVIDIA ( NVDA ): The Bear Case on AI May Have Been Dead Wrong (finance.yahoo.com)

[GDELT-4BCB9D34] source=GDELT; available_at=2025-06-06 18:30 UTC; timestamp_quality=approximate; title=Nvidia CEO Jensen Huang success secret revealed by his biographer : He is powered by fear of failing and that why he never slows down |
Nvidia CEO Jensen Huang success secret revealed by his biographer : He is powered by fear of failing and that why he never slows down | (timesofindia.indiatimes.com)

[GDELT-C7692BAE] source=GDELT; available_at=2025-06-06 18:30 UTC; timestamp_quality=approximate; title=Analysts Add NVIDIA ( NVDA ) to Top Buy List , Cite AI Strength and Blackwell Chip Upside
Analysts Add NVIDIA ( NVDA ) to Top Buy List , Cite AI Strength and Blackwell Chip Upside (finance.yaho
[... truncated ...]
```

**Model output (JSON):**

```json
{
  "ticker": "NVDA",
  "summary": "The only substantive, verifiable evidence is NVIDIA's Form 8-K from 2025-05-28 reporting Q1 FY2026 revenue of $44.1 billion (+69% y/y) alongside a $4.5 billion H20 export-related charge and Q2 guidance of $45.0 billion that embeds roughly $8.0 billion of lost H20 revenue, so the quarter shows strong underlying demand offset by a material China regulatory hit. The newest documents are the GDELT headlines timestamped 2025-06-06 (the decision date itself), but they are commentary/opinion pieces with no filing confirmation, so they carry low evidentiary weight.",
  "facts": [
    {
      "evidence_id": "EDGAR-8K-0001045810-25-000115",
      "event_type": "earnings",
      "claim": "NVIDIA reported first-quarter fiscal 2026 revenue of $44.1 billion, up 12% from the prior quarter and up 69% from a year ago, with Data Center revenue of $39.1 billion.",
      "direction": "positive",
      "magnitude": "medium",
      "quote": "Revenue of $44.1 billion, up 12% from Q4 and up 69% from a year ago"
    },
    {
      "evidence_id": "EDGAR-8K-0001045810-25-000115",
      "event_type": "earnings",
      "claim": "GAAP and non-GAAP diluted EPS were $0.76 and $0.81 respectively, and would have been $0.96 excluding the H20 charge and related tax impact.",
      "direction": "mixed",
      "magnitude": "low",
      "quote": "first quarter non-GAAP diluted earnings per share would have been $0.96"
    },
    {
      "evidence_id": "EDGAR-8K-0001045810-25-000115",
      "event_type": "legal_regulatory",
      "claim": "After being informed on April 9, 2025 that a U.S. license is required to export H20 products to China, NVIDIA took a $4.5 billion charge for H20 excess inventory and purchase obligations and could not ship an additional $2.5 billion of H20 revenue in the quarter.",
      "direction": "negative",
      "magnitude": "high",
      "quote": "NVIDIA incurred a $4.5 billion charge in the first quarter of fiscal 2026 associated with H20 excess inventory"
    },
    {
      "evidence_id": "EDGAR-8K-0001045810-25-000115",
      "event_type": "guidance",
      "claim": "NVIDIA guided second-quarter fiscal 2026 revenue to $45.0 billion plus or minus 2%, an outlook that reflects an approximately $8.0 billion loss of H20 revenue from the export controls.",
      "direction": "mixed",
      "magnitude": "high",
      "quote": "Revenue is expected to be $45.0 billion, plus or minus 2%. This outlook reflects a loss in H20 revenue of approximately $8.0 billion"
    },
    {
      "evidence_id": "EDGAR-8K-0001045810-25-000115",
      "event_type": "guidance",
      "claim": "NVIDIA guided second-quarter fiscal 2026 GAAP and non-GAAP gross margins to 71.8% and 72.0% respectively, plus or minus 50 basis points, versus 60.5% and 61.0% reported in Q1.",
      "direction": "positive",
      "magnitude": "medium",
      "quote": "GAAP and non-GAAP gross margins are expected to be 71.8% and 72.0%, respectively, plus or minus 50 basis points"
    },
    {
      "evidence_id": "EDGAR-8K-0001045810-25-000115",
      "event_type": "product_demand",
      "claim": "NVIDIA said its Blackwell NVL72 AI supercomputer is in full-scale production across system makers and cloud providers, and that AI inference token generation has surged tenfold in one year.",
      "direction": "positive",
      "magnitude": "medium",
      "quote": "Blackwell NVL72 AI supercomputer — a ‘thinking machine’ designed for reasoning— is now in full-scale production"
    },
    {
      "evidence_id": "EDGAR-8K-0001045810-25-000115",
      "event_type": "capital_return",
      "claim": "NVIDIA will pay its next quarterly cash dividend of $0.01 per share on July 3, 2025 to shareholders of record on June 11, 2025.",
      "direction": "neutral",
      "magnitude": "low",
      "quote": "NVIDIA will pay its next quarterly cash dividend of $0.01 per share on July 3, 2025"
    },
    {
      "evidence_id": "GDELT-C7692BAE",
      "event_type": "other",
      "claim": "A June 6, 2025 news headline reports that analysts added NVIDIA to a top buy list, citing AI strength and Blackwell chip upside; no filing corroborates this.",
      "direction": "positive",
      "magnitude": "low",
      "quote": "Analysts Add NVIDIA ( NVDA ) to Top Buy List , Cite AI Strength and Blackwell Chip Upside"
    }
  ]
}
```

### decision — decision date 2025-06-06, attempt 0, latency 11.31 s, usage {'completion_tokens': 1690, 'prompt_tokens': 2062, 'total_tokens': 3752, 'prompt_tokens_details': {'cached_tokens': 13}}

**User prompt:**

```
Allowed evidence ids: EDGAR-8K-0001045810-25-000115, GDELT-26600B5D, GDELT-3AF667BB, GDELT-4BCB9D34, GDELT-5BD39EB1, GDELT-9C300D5D, GDELT-B10A343A, GDELT-C51CEB9A, GDELT-C7692BAE, GDELT-D28596EA, GDELT-E59D1574, IND-2025-06-06, PX-2025-06-06

EXTRACTED FACTS (from the evidence analyst; each carries its source id):
[
 {
  "evidence_id": "EDGAR-8K-0001045810-25-000115",
  "event_type": "earnings",
  "claim": "NVIDIA reported first-quarter fiscal 2026 revenue of $44.1 billion, up 12% from the prior quarter and up 69% from a year ago, with Data Center revenue of $39.1 billion.",
  "direction": "positive",
  "magnitude": "medium",
  "quote": "Revenue of $44.1 billion, up 12% from Q4 and up 69% from a year ago"
 },
 {
  "evidence_id": "EDGAR-8K-0001045810-25-000115",
  "event_type": "earnings",
  "claim": "GAAP and non-GAAP diluted EPS were $0.76 and $0.81 respectively, and would have been $0.96 excluding the H20 charge and related tax impact.",
  "direction": "mixed",
  "magnitude": "low",
  "quote": "first quarter non-GAAP diluted earnings per share would have been $0.96"
 },
 {
  "evidence_id": "EDGAR-8K-0001045810-25-000115",
  "event_type": "legal_regulatory",
  "claim": "After being informed on April 9, 2025 that a U.S. license is required to export H20 products to China, NVIDIA took a $4.5 billion charge for H20 excess inventory and purchase obligations and could not ship an additional $2.5 billion of H20 revenue in the quarter.",
  "direction": "negative",
  "magnitude": "high",
  "quote": "NVIDIA incurred a $4.5 billion charge in the first quarter of fiscal 2026 associated with H20 excess inventory"
 },
 {
  "evidence_id": "EDGAR-8K-0001045810-25-000115",
  "event_type": "guidance",
  "claim": "NVIDIA guided second-quarter fiscal 2026 revenue to $45.0 billion plus or minus 2%, an outlook that reflects an approximately $8.0 billion loss of H20 revenue from the export controls.",
  "direction": "mixed",
  "magnitude": "high",
  "quote": "Revenue is expected to be $45.0 billion, plus or minus 2%. This outlook reflects a loss in H20 revenue of approximately $8.0 billion"
 },
 {
  "evidence_id": "EDGAR-8K-0001045810-25-000115",
  "event_type": "guidance",
  "claim": "NVIDIA guided second-quarter fiscal 2026 GAAP and non-GAAP gross margins to 71.8% and 72.0% respectively, plus or minus 50 basis points, versus 60.5% and 61.0% reported in Q1.",
  "direction": "positive",
  "magnitude": "medium",
  "quote": "GAAP and non-GAAP gross margins are expected to be 71
[... truncated ...]
```

**Model output (JSON):**

```json
{
  "ticker": "NVDA",
  "decision_date": "2025-06-06",
  "action": "HOLD",
  "confidence": 0.56,
  "rationale": "The fundamental record is genuinely two-sided: Q1 FY26 revenue of $44.1B (+69% y/y) and Blackwell NVL72 at full-scale production are constructive (EDGAR-8K-0001045810-25-000115), but the same filing carries a high-magnitude negative — a $4.5B H20 charge, $2.5B of lost quarter revenue, and Q2 guidance of $45.0B ±2% that embeds an ~$8.0B H20 revenue hole, leaving an unresolved export-control overhang. That news is roughly a week old and has already been absorbed: the stock is +20.7% over 20 days and +4.9% over 5 days at 141.72 (PX-2025-06-06), so the near-term catalyst is spent. The technical read is bullish in trend but stretched — 19.7% above the SMA50 with RSI14 at 67.3 pressing the overbought line and ATR14 at 3.29% of price (IND-2025-06-06) — which means a normal 5-day noise band is wide enough to swamp any modest drift edge. The only fresh item, an analyst 'top buy list' headline (GDELT-C7692BAE), is low-magnitude and uncorroborated by any filing. With no identifiable expected move clearly above the 0.20% round-trip cost, and asymmetric headline risk skewed to the downside, the disciplined call is to stand aside.",
  "evidence_ids": [
    "EDGAR-8K-0001045810-25-000115",
    "IND-2025-06-06",
    "PX-2025-06-06",
    "GDELT-C7692BAE"
  ],
  "risks": [
    "A new China/H20 export-control headline could gap the stock down more than 3% in a session, invalidating the neutral stance and forcing a late SELL.",
    "If the uptrend persists and buy-side upgrades (GDELT-C7692BAE) keep pulling in flow, NVDA could run another 3-5% higher, making HOLD an opportunity-cost miss.",
    "The 19.7% extension above the SMA50 with RSI 67.3 raises mean-reversion risk that a BUY would have been punished for; conversely, a HOLD is only 'safe' if volatility stays normal.",
    "Broad AI-complex or index risk-off moves are outside the evidence set and could dominate any single-name signal over the 5-day window."
  ]
}
```
