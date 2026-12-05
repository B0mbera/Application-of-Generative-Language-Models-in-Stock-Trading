"""Independent verification of two indicator values on real NVDA data.

Re-computes SMA50 and RSI14 for CHECK_DATE with a plain-Python loop (no pandas), compares with the pipeline,
and writes outputs/indicator_check.csv (close series) so the same numbers can be re-derived in Excel:
  SMA50  = AVERAGE(last 50 closes)
  RSI14  : first avg gain/loss = AVERAGE of the first 14 changes; then avg = (prev*13 + current)/14; RSI = 100-100/(1+RS)
"""
import csv
import json
from pipeline.config import load_config, abspath
from pipeline.indicators import compute_indicators
from pipeline.ingest import fetch_prices_raw, parse_prices

CHECK_DATE = "2025-08-28"
cfg = load_config()
px, _ = parse_prices(fetch_prices_raw(cfg))
ind = compute_indicators(px)
closes = [float(x) for x in px.loc[:CHECK_DATE, "close"]]
i = len(closes) - 1

sma50 = sum(closes[i - 49:i + 1]) / 50.0                      # hand formula
ch = [closes[k] - closes[k - 1] for k in range(1, len(closes))]
g = [max(c, 0.0) for c in ch]; l = [max(-c, 0.0) for c in ch]
ag, al = sum(g[:14]) / 14, sum(l[:14]) / 14
for k in range(14, len(ch)):
    ag = (ag * 13 + g[k]) / 14; al = (al * 13 + l[k]) / 14
rsi = 100 - 100 / (1 + ag / al)

row = ind.loc[CHECK_DATE]
res = {"date": CHECK_DATE, "sma50_independent": sma50, "sma50_pipeline": float(row.sma50),
       "rsi14_independent": rsi, "rsi14_pipeline": float(row.rsi14)}
assert abs(sma50 - row.sma50) < 1e-9 and abs(rsi - row.rsi14) < 1e-9
print(json.dumps(res, indent=1))
p = abspath(cfg, "outputs/indicator_check.csv")
with open(p, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["date", "high", "low", "close"])
    for d, r in px.loc[:CHECK_DATE].iterrows():
        w.writerow([d.date().isoformat(), r.high, r.low, r.close])
abspath(cfg, "outputs/indicator_check.json").write_text(json.dumps(res, indent=1))
