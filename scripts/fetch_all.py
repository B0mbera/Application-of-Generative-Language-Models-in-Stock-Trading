"""Download and cache every raw input once (prices, EDGAR docs, GDELT)."""
import sys
from datetime import datetime, timedelta, timezone
from pipeline.config import load_config
from pipeline.ingest import fetch_prices_raw, fetch_filing_list, fetch_filing_text, fetch_gdelt_range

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
    start = datetime(2025, 5, 1, tzinfo=timezone.utc)
    end = datetime(2026, 11, 26, tzinfo=timezone.utc)
    arts = fetch_gdelt_range(cfg, start, end)
    print("gdelt articles", len(arts))
