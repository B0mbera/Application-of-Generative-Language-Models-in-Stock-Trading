from datetime import datetime, timezone, timedelta
import pandas as pd
from pipeline.evidence import Evidence, decision_timestamp, visible_evidence, select_for_prompt


def ev(id_, ts, src="EDGAR-8K"):
    return Evidence(id_, src, ts, "t", "text", "exact")


def test_future_documents_never_visible():
    ts = decision_timestamp("2025-06-06")
    evs = [ev("past", ts - timedelta(days=3)), ev("future", ts + timedelta(seconds=1)),
           ev("future2", ts + timedelta(days=30))]
    assert [e.id for e in visible_evidence(evs, ts)] == ["past"]


def test_after_close_filing_same_day_not_visible_summer_and_winter():
    # NVDA files earnings ~16:20 ET. Summer: 20:20 UTC (close = 20:00 UTC); winter: 21:20 UTC (close = 21:00 UTC)
    summer = datetime(2025, 8, 27, 20, 20, tzinfo=timezone.utc)
    winter = datetime(2025, 11, 19, 21, 20, tzinfo=timezone.utc)
    assert visible_evidence([ev("s", summer)], decision_timestamp("2025-08-27")) == []
    assert visible_evidence([ev("w", winter)], decision_timestamp("2025-11-19")) == []
    # ...but visible on the next trading day
    assert len(visible_evidence([ev("s", summer)], decision_timestamp("2025-08-28"))) == 1


def test_filing_before_close_visible():
    ts = decision_timestamp("2025-08-27")           # 20:00 UTC
    assert len(visible_evidence([ev("a", ts - timedelta(minutes=1))], ts)) == 1
    assert len(visible_evidence([ev("b", ts)], ts)) == 1       # exactly at the close: available


def test_lookback_window():
    ts = decision_timestamp("2025-08-27")
    evs = [ev("old", ts - timedelta(days=45)), ev("new", ts - timedelta(days=5))]
    assert [e.id for e in visible_evidence(evs, ts, lookback_days=30)] == ["new"]


def test_select_for_prompt_caps(cfg):
    ts = decision_timestamp("2025-08-27")
    evs = [ev(f"g{i}", ts - timedelta(hours=i + 1), "GDELT") for i in range(30)] + \
          [ev(f"f{i}", ts - timedelta(days=i + 1)) for i in range(10)]
    out = select_for_prompt(visible_evidence(evs, ts), cfg)
    assert sum(e.source == "GDELT" for e in out) == cfg["evidence"]["max_headlines"]
    assert sum(e.source == "EDGAR-8K" for e in out) == cfg["evidence"]["max_8k_docs"]


def test_gdelt_article_seen_after_decision_is_dropped():
    from pipeline.evidence import build_gdelt_evidence
    arts = [{"url": "http://a", "title": "Nvidia stock rises", "seendate": "20250607T001500Z", "domain": "x.com"},
            {"url": "http://b", "title": "Nvidia unveils chip", "seendate": "20250605T120000Z", "domain": "y.com"},
            {"url": "http://c", "title": "Weather report", "seendate": "20250605T120000Z", "domain": "z.com"}]
    evs = build_gdelt_evidence(arts)
    assert len(evs) == 2                                             # off-topic title filtered
    vis = visible_evidence(evs, decision_timestamp("2025-06-06"))
    assert [e.url for e in vis] == ["http://b"]                      # seen 00:15 UTC on 06-07 is in the future
    assert all(e.quality == "approximate" for e in evs)
