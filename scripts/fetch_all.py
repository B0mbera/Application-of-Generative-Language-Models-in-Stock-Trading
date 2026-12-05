"""Download and cache every raw input once (prices, EDGAR docs, GDELT)."""
import sys
from pipeline.config import load_config
from pipeline.ingest import fetch_prices_raw, fetch_filing_list, fetch_filing_text

cfg = load_config()
what = sys.argv[1] if len(sys.argv) > 1 else "all"
if what in ("all", "sec"):
    fetch_prices_raw(cfg)
    f = fetch_filing_list(cfg)
    e = f[(f.form == "8-K") & (f.available_at >= "2025-04-01")]
    for _, r in e.iterrows():
        fetch_filing_text(cfg, r.accessionNumber, r.primaryDocument)
        print("8-K", r.accessionNumber, r.available_at)
if what in ("all", "gdelt"):
    import json
    from pipeline.config import abspath
    from pipeline.evidence import decision_timestamp
    from pipeline.ingest import fetch_gdelt_for_decision
    cal = json.loads(abspath(cfg, "outputs/decision_dates.json").read_text(encoding="utf-8"))
    for x in cal["decisions"]:
        arts = fetch_gdelt_for_decision(cfg, decision_timestamp(x["date"], cfg["decision_time_local"]))
        print("gdelt", x["date"], len(arts), flush=True)
