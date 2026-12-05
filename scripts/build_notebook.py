"""Builds notebooks/walkthrough.ipynb (bilingual EN/HU walkthrough + verification notes).
Execute afterwards:  jupyter nbconvert --to notebook --execute --inplace notebooks/walkthrough.ipynb
Runs fully offline: cached raw data in data/raw and the content-hash cache in outputs/llm_log.jsonl."""
import nbformat as nbf
from pathlib import Path

nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip()))

md("""
# NVDA LLM pipeline — walkthrough & verification notes / bemutató és ellenőrzési jegyzet

**EN.** This notebook runs the whole workflow **offline** on the example data shipped in the repository
(`data/raw/` = cached Yahoo, SEC EDGAR and GDELT responses; `outputs/llm_log.jsonl` = every LLM call, replayed by
content hash). It shows each stage and the independent checks. It complements, not replaces, the PDF report.

**HU.** A notebook a teljes munkafolyamatot **offline** futtatja a repositoryban lévő példaadatokon
(`data/raw/` = cache-elt Yahoo-, SEC EDGAR- és GDELT-válaszok; `outputs/llm_log.jsonl` = minden LLM-hívás,
tartalomhash alapján visszajátszva). Bemutatja az egyes lépéseket és a független ellenőrzéseket. A PDF riportot
kiegészíti, nem helyettesíti.
""")
code("""
import json, os, sys, subprocess
from pathlib import Path
ROOT = Path.cwd() if (Path.cwd() / "config.yaml").exists() else Path.cwd().parent
os.chdir(ROOT); sys.path.insert(0, str(ROOT / "src"))
import pandas as pd
pd.set_option("display.width", 160); pd.set_option("display.max_colwidth", 90)
from pipeline.config import load_config
cfg = load_config()
print("ticker:", cfg["ticker"], "| horizon:", cfg["horizon_trading_days"], "trading days | cost:",
      cfg["backtest"]["cost_bps_per_side"], "bps/side | model:", cfg["llm"]["model"])
""")

md("""
## 1. Market data and validation / Piaci adatok és validáció
**EN.** Daily OHLCV from the Yahoo chart API (raw split-adjusted prices + adjusted close + split/dividend events).
`validate_prices` checks order, duplicates, missing values, OHLC bounds, gaps, split continuity and the raw-vs-adjusted
reconciliation (the adjustment factor may only change on ex-dividend dates).

**HU.** Napi OHLCV a Yahoo chart API-ból (split-korrigált nyers ár + adjusted close + split/osztalék események).
A `validate_prices` ellenőrzi a sorrendet, duplikátumokat, hiányzó értékeket, OHLC-határokat, réseket, a
split-folytonosságot és a nyers–adjusted egyeztetést (a korrekciós tényező csak osztaléknapon változhat).
""")
code("""
from pipeline.ingest import fetch_prices_raw, parse_prices, fetch_filing_list
from pipeline.validate import validate_prices, validate_identity, validate_timestamps
px, events = parse_prices(fetch_prices_raw(cfg))
print(px.shape, px.index.min().date(), "→", px.index.max().date()); display(px.tail(3))
rep = validate_prices(px, events); print(json.dumps(rep, indent=1, default=str))
""")

md("""
## 2. Verification note V1–V2: two indicator values recomputed independently / két indikátorérték független újraszámolása
**EN.** SMA50 and RSI14 on 2025-08-28 are recomputed with a plain-Python loop (no pandas) and compared with the
pipeline. The same numbers can be re-derived in Excel from `outputs/indicator_check.csv`:
`SMA50 = AVERAGE(last 50 closes)`; Wilder RSI: first average gain/loss = mean of the first 14 changes, then
`avg = (prev*13 + current)/14`, `RSI = 100 - 100/(1+avg_gain/avg_loss)`.

**HU.** A 2025-08-28-i SMA50 és RSI14 értéket egy tiszta Python-ciklus (pandas nélkül) újraszámolja, és összeveti a
pipeline-nal. Ugyanez Excelben is levezethető az `outputs/indicator_check.csv`-ből (képletek fent).
""")
code("""
from pipeline.indicators import compute_indicators
ind = compute_indicators(px)
D = "2025-08-28"
closes = [float(x) for x in px.loc[:D, "close"]]
sma50 = sum(closes[-50:]) / 50
ch = [b - a for a, b in zip(closes, closes[1:])]
g = [max(c, 0) for c in ch]; l = [max(-c, 0) for c in ch]
ag, al = sum(g[:14]) / 14, sum(l[:14]) / 14
for k in range(14, len(ch)):
    ag, al = (ag * 13 + g[k]) / 14, (al * 13 + l[k]) / 14
rsi = 100 - 100 / (1 + ag / al)
row = ind.loc[D]
print(f"SMA50 independent {sma50:.6f} | pipeline {row.sma50:.6f} | diff {abs(sma50-row.sma50):.2e}")
print(f"RSI14 independent {rsi:.6f} | pipeline {row.rsi14:.6f} | diff {abs(rsi-row.rsi14):.2e}")
assert abs(sma50 - row.sma50) < 1e-9 and abs(rsi - row.rsi14) < 1e-9
display(ind.loc[D, ["close", "sma50", "sma200", "rsi14", "atr14"]].to_frame().T)
""")

md("""
## 3. Verification note V3–V4: company identity and timestamps / cégazonosság és időbélyegek
**EN.** SEC entity (name, CIK, ticker) must match the configuration; acceptance timestamps must exist, not lie in the
future and be consistent with filing dates.

**HU.** A SEC-entitás (név, CIK, ticker) egyezzen a konfigurációval; az elfogadási időbélyeg létezzen, ne legyen a
jövőben, és legyen összhangban a filing dátummal.
""")
code("""
filings = fetch_filing_list(cfg)
print("identity:", validate_identity(filings, cfg)); print("Yahoo symbol:", events["symbol"])
print("timestamps:", validate_timestamps(filings))
e8 = filings[(filings.form == "8-K") & (filings.available_at >= "2025-04-01")]
display(e8[["form", "filingDate", "acceptanceDateTime", "items"]].head(8))
""")

md("""
## 4. Point-in-time gate / Időpont-helyes szűrés
**EN.** The decision moment is the 16:00 New York close (DST-aware). NVIDIA files its earnings 8-K at about 16:20 ET,
so it must be **invisible** at the close of the release day and visible one trading day later. GDELT articles whose
first-crawl time (`seendate`) is after the decision moment are dropped although the API returned them for a window
ending at that moment.

**HU.** A döntés pillanata a New York-i zárás, 16:00 (nyári időszámítás-helyes). Az NVIDIA kb. 16:20 ET-kor nyújtja be
az earnings 8-K-t, ezért a közzététel napjának zárásakor **láthatatlan**, egy kereskedési nappal később látható.
A GDELT-cikkek közül azokat, amelyek első crawl-ideje (`seendate`) a döntési pillanat utáni, eldobjuk, pedig az API
a pillanatban végződő ablakra adta vissza őket.
""")
code("""
from pipeline.run import build_world
from pipeline.evidence import decision_timestamp, visible_evidence
w = build_world(cfg)
EARN = "EDGAR-8K-0001045810-25-000207"   # Q2 FY26 earnings 8-K, accepted 2025-08-27 20:22 UTC
for day in ("2025-08-27", "2025-08-28"):
    ts = decision_timestamp(day)
    vis = {e.id for e in visible_evidence(w["evidence"], ts, 30, 14)}
    print(day, "decision moment (UTC):", ts, "| earnings 8-K visible:", EARN in vis)
print("GDELT raw articles vs. seen after the decision moment:", json.load(open("outputs/summary.json"))["gdelt_raw"])
""")

md("""
## 5. Pre-registered calendar and one complete decision / Előre rögzített naptár és egy teljes döntés
**EN.** 22 dates generated by `scripts/make_decision_dates.py` and committed before any LLM call (see git history).
Below: the full trace of the 2025-08-28 decision (`llm_full`): evidence shown to the model, extracted facts with
verbatim quotes (= *verified source facts*), the technical read and the final JSON (= *model interpretation*).

**HU.** 22 dátum, amelyet a `scripts/make_decision_dates.py` generált, és még az első LLM-hívás előtt commitoltam (lásd
git history). Lent a 2025-08-28-i döntés (`llm_full`) teljes nyomvonala: a modellnek mutatott evidencia, a kinyert
tények szó szerinti idézettel (= *ellenőrzött forrástények*), a technikai értelmezés és a végső JSON
(= *modellinterpretáció*).
""")
code("""
cal = pd.DataFrame(json.load(open("outputs/decision_dates.json"))["decisions"]); print(cal.kind.value_counts().to_dict())
log = [json.loads(l) for l in open("outputs/llm_log.jsonl", encoding="utf-8")]
# identical requests are answered from the cache, so llm_full's technical call is logged under llm_no_text
calls = {r["stage"]: r for r in log if r["variant"] in ("llm_no_text", "llm_full") and r["decision_date"] == D and r["valid"]}
facts = json.loads(calls["extraction"]["response_content"])["facts"]
display(pd.DataFrame(facts)[["evidence_id", "event_type", "direction", "magnitude", "quote"]])
print("technical:", calls["technical"]["response_content"])
dec = [json.loads(l) for l in open("outputs/decisions_llm_full.jsonl", encoding="utf-8") if json.loads(l)["decision_date"] == D][0]
print(json.dumps({k: dec[k] for k in ("action", "confidence", "evidence_ids", "risks", "veto_applied")}, indent=1))
print("rationale:", dec["rationale"])
""")

md("""
## 6. Verification note V5–V6: output format and evidence references / kimeneti formátum és hivatkozások
**EN.** (a) every logged extraction quote is re-checked against the cited document; (b) every number in every
rationale is looked up in the inputs the model actually saw — numbers not found are listed for manual review
(derived figures such as "~16% sequential" are expected; anything else would be a hallucination).

**HU.** (a) minden naplózott idézetet újra összevetünk a hivatkozott dokumentummal; (b) az indoklások minden számát
megkeressük a modell tényleges bemenetében — a nem talált számokat kézi átnézésre listázzuk (a származtatott értékek,
pl. „~16% negyedéves növekedés”, várhatók; minden más hallucináció lenne).
""")
code("""
env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "utf-8"}
for v in ("llm_full", "llm_masked"):
    r = subprocess.run([sys.executable, "scripts/check_rationales.py", v], capture_output=True, text=True, env=env, encoding="utf-8")
    print(r.stdout or r.stderr)
""")

md("""
## 7. Reproducibility: replay without the LLM server / Reprodukálhatóság LLM-szerver nélkül
**EN.** The decision above is recomputed with a client whose network call raises an error: every answer must come
from the content-hash cache in the log, and the result must be identical.

**HU.** A fenti döntést újraszámoljuk egy olyan klienssel, amelynek hálózati hívása hibát dob: minden válasznak a
napló tartalomhash-cache-éből kell jönnie, és az eredménynek azonosnak kell lennie.
""")
code("""
from pipeline.llm_client import LLMClient
from pipeline.stages import DecisionContext, run_llm_decision
class Offline(LLMClient):
    def _post(self, payload): raise RuntimeError("network disabled for this check")
client = Offline(cfg)
earn = w["calendar"]["earnings_release_dates"]
same = 0
for d in [x["date"] for x in w["calendar"]["decisions"]]:
    ref = [json.loads(l) for l in open("outputs/decisions_llm_full.jsonl", encoding="utf-8") if json.loads(l)["decision_date"] == d][0]
    out = run_llm_decision(client, cfg, DecisionContext(d, w["px"].loc[pd.Timestamp(d)], w["evidence"], earn), "llm_full")
    same += all(out[k] == ref[k] for k in ("action", "confidence", "rationale", "evidence_ids", "veto_applied"))
print(f"identical offline replays: {same}/22")
""")

md("""
## 8. Walk-forward results / Walk-forward eredmények
**EN.** Entry at the decision close, exit after 5 trading days or at the 2×ATR stop, 10 bps per side, ATR-based size.
`decision_log.csv` is the dated decision log with later outcomes for every variant.

**HU.** Belépés a döntési záráson, kilépés 5 kereskedési nap után vagy a 2×ATR stopnál, oldalanként 10 bps,
ATR-alapú pozícióméret. A `decision_log.csv` a dátumozott döntésnapló a későbbi kimenetekkel, minden variánsra.
""")
code("""
res = pd.DataFrame(json.load(open("outputs/results.json"))).T
display(res[["total_return", "max_drawdown", "n_trades", "hit_rate_gross", "mean_net_per_trade", "hit_rate_p_value"]].astype(float).round(4))
dl = pd.read_csv("outputs/decision_log.csv")
display(dl.pivot(index="decision_date", columns="variant", values="action").join(
    dl.drop_duplicates("decision_date").set_index("decision_date")["stock_return_5d"].round(4)))
""")
code("""
from IPython.display import Image
Image("report/fig/equity.png", width=720)
""")

md("""
## 9. Test suite / Tesztek
**EN.** Critical transformations and failure cases (missing data, stale sources, NO_TRADE, leakage, schema and quote
validation, costs and stops). **HU.** Kritikus transzformációk és hibaesetek (hiányzó adat, elavult forrás, NO_TRADE,
szivárgás, séma- és idézetvalidáció, költség és stop).
""")
code("""
r = subprocess.run([sys.executable, "-m", "pytest", "-q", "--color=no", "-p", "no:cacheprovider"], capture_output=True, text=True)
print(r.stdout.strip().splitlines()[-1])
""")

md("""
## Verification summary / Ellenőrzési összefoglaló
| # | Check / Ellenőrzés | Result / Eredmény |
|---|---|---|
| V1 | SMA50 2025-08-28 independent recomputation / független újraszámolás | identical / azonos (abs. diff < 1e-9) |
| V2 | RSI14 2025-08-28 independent recomputation / független újraszámolás | identical / azonos (abs. diff < 1e-9) |
| V3 | Company identity (SEC CIK/ticker, Yahoo symbol) / cégazonosság | NVDA, CIK 0001045810 ✓ |
| V4 | Timestamps & point-in-time gate / időbélyegek, PIT-kapu | after-close 8-K hidden on release day ✓; future GDELT items dropped ✓ |
| V5 | Output format (JSON schema + semantic validator) / kimeneti formátum | all final outputs valid; rejected attempts fixed by retry |
| V6 | Evidence references & quotes / hivatkozások, idézetek | all ids exist; quotes verbatim; rationale numbers reviewed (section 6) |
| V7 | Price data (split/dividend reconciliation) / áradat egyeztetése | pass; no second vendor available (Stooq blocked) — limitation |
| V8 | Offline replay / offline visszajátszás | identical decisions without the server |
""")

nb["cells"] = C
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
out = Path(__file__).resolve().parents[1] / "notebooks" / "walkthrough.ipynb"
out.parent.mkdir(exist_ok=True)
nbf.write(nb, out)
print("wrote", out)
