# Submission checklist / Leadási ellenőrzőlista

Pathway C (programming) · Pathway C (programozás). Every requirement of the assignment is mapped to where it is met.
A feladatkiírás minden pontja mellett ott van, hol teljesül.

## Common requirements / Közös követelmények
| Requirement (assignment) | Where / Hol | Status |
|---|---|---|
| Real publicly listed security, decision horizon, purpose / valós tőzsdei papír, horizont, cél | NVDA (Nasdaq, CIK 0001045810), 5 trading days; report §1 | ✅ |
| Dated historical market data / datált piaci adat | Yahoo daily OHLCV 2024-01-02…2026-12-04, `data/raw/yahoo_NVDA.json`; report §2 | ✅ |
| ≥2 technical indicators / ≥2 technikai indikátor | RSI14, SMA50, SMA200, ATR14 (`src/pipeline/indicators.py`); report §5 | ✅ |
| Financial textual evidence / pénzügyi szöveges evidencia | SEC 8-K filings + exhibit 99 press releases (exact timestamps), GDELT headlines (approximate); report §2 | ✅ |
| ≥3 identifiable stages incl. evidence processing, risk/verification, decision synthesis / ≥3 lépés | analyst (extraction) → technical analyst → decision maker → validator → deterministic risk veto; report §3, figure 1 | ✅ |
| BUY/SELL/HOLD/NO_TRADE with source references and uncertainty / ajánlás forrással és bizonytalansággal | decision JSON: `evidence_ids`, `confidence`, `risks` (`outputs/decisions_*.jsonl`); report §7 | ✅ |
| ≥2 explicit risk-control rules / ≥2 kockázati szabály | R1–R7 in `src/pipeline/risk.py`; report §6 | ✅ |
| Multiple historical dates, only information available at each time / több dátum, csak akkor elérhető információ | 22 pre-registered dates (`outputs/decision_dates.json`, committed before any LLM call); `available_at` gate + tests; report §1, §9 | ✅ |
| Subsequent outcomes / későbbi kimenetek | `outputs/decision_log.csv`, `outputs/trades.csv`; report §8 | ✅ |
| Possible look-ahead bias examined / look-ahead bias vizsgálata | dates after model cutoff, anonymisation ablation, point-in-time gate; report §9 | ✅ |
| Prompts recorded / promptok rögzítése | `prompts/*_v1.md`, `outputs/prompt_pack.md`, every call in `outputs/llm_log.jsonl` | ✅ |
| Data sources, model/tool details / források, modell- és eszközadatok | report §2–3, `README.md`, `config.yaml` | ✅ |
| Assumptions and limitations / feltevések, korlátok | report §11, `README.md` | ✅ |
| Transaction-cost assumption / tranzakciós költség | 10 bps per side on traded notional; report §8 | ✅ |
| Distinguish verified source facts from model interpretation / forrástény vs. modellinterpretáció | facts carry verbatim quotes checked by code; rationale = interpretation; report §4, §7; notebook §5–6 | ✅ |
| No passwords / API tokens / nincs jelszó, token | no secrets in the repo; SEC contact via env var | ✅ |

## Mandatory PDF / Kötelező PDF
| Requirement | Where | Status |
|---|---|---|
| One self-contained 3–5 page English PDF / egy önálló, 3–5 oldalas angol PDF | `report/report_en.pdf` | ✅ |
| Objective and asset · data and source dates · workflow and tools · prompt design · indicators · risk rules · example decisions and evidence · historical evaluation · results · limitations · conclusions | report §1–§11 | ✅ |
| Hungarian version (own requirement) / magyar változat | `report/report_hu.pdf` (same structure, same tables/figures) | ✅ |

## Pathway C specifics / C útvonal
| Requirement | Where | Status |
|---|---|---|
| Separate components: ingestion, validation, indicators, text/event analysis, risk rules, decision synthesis | `ingest.py`, `validate.py`, `indicators.py`, `evidence.py`+`stages.py`, `risk.py`, `stages.py` | ✅ |
| Documented LLM / local-model interface | `llm_client.py` (OpenAI-compatible, base_url+model in config), README "LLM interface" | ✅ |
| Validate output schemas, ticker identity, evidence references, timestamps | `schemas.py`, `validate.py`, `evidence.py` | ✅ |
| Reproducible tests incl. missing data, stale sources, NO_TRADE | `tests/` (pytest, offline) | ✅ |
| Chronological out-of-sample / walk-forward, baseline, transaction costs | `backtest.py`; buy-and-hold + technical-only baselines; ablation variants | ✅ |
| Dependencies, configuration, provenance, limitations documented | `requirements.txt`, `config.yaml`, `README.md`, evidence register | ✅ |
| **Submit:** Git repository with source code, README, dependencies, example configuration, tests | this repository | ✅ |
| **Submit:** reproduction instructions and sample data / fixtures | `README.md` / `README.hu.md`; `data/raw/` cache; `notebooks/walkthrough.ipynb` | ✅ |
| Notebook may be included | `notebooks/walkthrough.ipynb` (bilingual walkthrough + verification notes) | ✅ |

## Before you submit / Leadás előtt (to do by the student / a hallgató teendője)
1. Put your name / Neptun code in `report/common.typ` (`author`) and rebuild: `python report/build.py`.
   *Írd be a neved / Neptun-kódod a `report/common.typ` `author` mezőjébe, majd fordítsd újra.*
2. Set your own git identity and amend the author of the commits if required by the course
   (`git config user.name/user.email`). *Állítsd be a saját git-identitásodat.*
3. Check the submission channel / deadline announced by the instructor; submit the PDF **and** the repository
   (Git URL or zip of the repository). *Az oktató által megadott csatornán add le a PDF-et és a repót.*
4. Optional: replace the Tailscale IP in `config.yaml` with a placeholder if you do not want it in the repository
   (it is not a secret; the LLM log also records it). *Opcionális: a Tailscale IP cseréje helyőrzőre.*
