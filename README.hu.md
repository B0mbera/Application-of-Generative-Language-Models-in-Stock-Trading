# NVDA — LLM-támogatott, időpont-helyes (point-in-time) kereskedési elemző pipeline

Féléves projekt (Óbudai Egyetem, *Generatív nyelvi modellek a részvénykereskedésben*), **C útvonal – programozás**.
Szerző: **Bombera Bence** (Neptun-kód: PL5SYE) · Repository: https://github.com/B0mbera/Application-of-Generative-Language-Models-in-Stock-Trading
English version: [README.md](README.md). Teljes beszámoló: [`report/report_hu.pdf`](report/report_hu.pdf) (magyar) és [`report/report_en.pdf`](report/report_en.pdf) (angol, kötelező), 3-3 oldal.

A rendszer BUY / SELL / HOLD / NO_TRADE ajánlásokat készít az NVIDIA (NVDA) részvényre előre rögzített múltbeli
dátumokon, kizárólag a döntéskor ismert információ felhasználásával, és walk-forward módszerrel hasonlítja össze
baseline-okkal. Módszertani vizsgálat, **nem** befektetési tanács és nem profitígéret.

```
ingest → validate → indikátorok → evidence (available_at kapu) → LLM: elemző → LLM: technikai → LLM: döntés
       → kimenet-validáció → determinisztikus risk veto (R1–R7) → walk-forward backtest (10 bps/oldal) + ablation
```

## Szerkezet
| útvonal | tartalom |
|---|---|
| `CLAUDE.md` | funkcionális specifikáció (modulok, séma, point-in-time szabály, kockázati szabályok, tesztek) |
| `config.yaml` | minden paraméter (ticker, naptár, LLM végpont, kockázat, költség) |
| `src/pipeline/` | `ingest, validate, indicators, evidence, masking, llm_client, schemas, stages, risk, backtest, run, assets` |
| `prompts/` | verziózott promptok (`extraction_v1`, `technical_v1`, `decision_v1`) |
| `tests/` | 64 pytest teszt (indikátorok, point-in-time szivárgás, validáció, sémák, risk/NO_TRADE, backtest, kliens) |
| `data/raw/` | cache-elt nyers bemenetek (Yahoo JSON, EDGAR submissions + 8-K szöveg, GDELT) → offline reprodukálható |
| `outputs/` | `decision_dates.json` (előre rögzítve), `decisions_*.jsonl`, `llm_log.jsonl`, `results.json`, `trades.csv`, `summary.json`, `evidence_register.csv`, `prompt_pack.md`, `examples.json`, `validation_report.json`, `decision_log.csv` (dátumozott döntésnapló kimenetekkel), `run1_datedesc/` + `run2_pre_audit/` (archivált korábbi futások, lásd DEVLOG) |
| `report/` | az EN és HU riport Typst forrása és PDF-je, ábrák |
| `notebooks/walkthrough.ipynb` | kétnyelvű (EN/HU) offline bemutató + ellenőrzési jegyzet, lefuttatva, kimenetekkel |
| `VERIFICATION.md` / `VERIFICATION.hu.md` | független ellenőrzések (indikátorértékek, azonosság, időbélyegek, idézetek, indoklás-számok, offline visszajátszás) |
| `SUBMISSION_CHECKLIST.md` | a feladatkiírás minden pontja és a teljesítés helye |
| `DEVLOG.md` | fejlesztési promptok, korrekciók, hibák |

## Telepítés
```bash
python -m venv .venv && source .venv/bin/activate      # Python 3.11+
pip install -r requirements.txt
export SEC_USER_AGENT="EgyetemiProjekt nev@egyetem.example"   # a SEC kapcsolati adatot kér; ne commitold
```

## Reprodukálás
```bash
python -m pytest -q                                    # 64 teszt, hálózat és LLM nélkül
PYTHONPATH=src python scripts/fetch_all.py             # (opcionális) nyers cache frissítése; a cache a repóban van
PYTHONPATH=src python scripts/make_decision_dates.py   # (már commitolva) ugyanazt a listát állítja elő
PYTHONPATH=src python scripts/check_indicators.py      # SMA50/RSI14 független újraszámolása
PYTHONPATH=src python -m pipeline.run validate
PYTHONPATH=src python -m pipeline.run decide           # LLM végpont kell (config.yaml: llm.base_url / llm.model)
PYTHONPATH=src python -m pipeline.run backtest
PYTHONPATH=src python -m pipeline.assets               # ábrák, evidence register, prompt pack, példák
PYTHONPATH=src python scripts/check_rationales.py llm_full   # idézetek és az indoklások számainak ellenőrzése
jupyter nbconvert --to notebook --execute --inplace notebooks/walkthrough.ipynb
python report/build.py                                 # report_en.pdf és report_hu.pdf (pip `typst` csomag)
```
**Qwen szerver nélkül:** minden LLM-hívás tartalomhash szerint cache-elt az `outputs/llm_log.jsonl`-ben; a `decide`
újraolvassa a naplót és azonos kimenetet ad, végpont hívása nélkül.

## LLM-interfész
OpenAI-kompatibilis `/v1/chat/completions`; a modell a `config.yaml` `llm.base_url` + `llm.model` értékével cserélhető.
Használt: Qwen (35B-A3B MoE, BF16 GGUF) helyi llama.cpp szerveren, temperature 0, seed 42, JSON-schema kényszerített
dekódolás. A reasoning tokeneket naplózzuk, de nem használjuk. Minden hívás: `outputs/llm_log.jsonl`.

## Adatforrások és eredet
* Árak: Yahoo Finance chart API (split-korrigált nyers OHLC + adjusted close, split/osztalék események).
* Bejelentések: SEC EDGAR submissions API; `acceptanceDateTime` → `available_at` (pontos). 8-K szöveg a 99-es exhibittel.
* Hírek: GDELT DOC 2.0 címek; `seendate` (első crawl) → `available_at`, `approximate` jelöléssel.

**A cache-elt adatok terjesztése.** A SEC EDGAR bejelentések nyilvános amerikai kormányzati dokumentumok, a GDELT nyílt
adatbázis (forrás: The GDELT Project). A Yahoo Finance árakra a Yahoo felhasználási feltételei vonatkoznak; a kis
`data/raw/yahoo_NVDA.json` cache-fájl kizárólag a kurzusprojekt offline reprodukálhatósága miatt van a repóban, törölhető
és a `scripts/fetch_all.py`-jal újra letölthető.

## Ismert korlátok (lásd riport)
Egy részvény, 22 döntés → nincs statisztikai erő; a modell cutoffja önbevallott, a súlyfájl hash-e nincs rögzítve; az
anonimizálás nem rejti el a közölt számokat és a pénzügyi naptárt; a hírek valódi megjelenési ideje nem bizonyítható;
második árforrás nem volt elérhető (a Stooq blokkolt); az R3 earnings-naptárja a 8-K-kból származik.
