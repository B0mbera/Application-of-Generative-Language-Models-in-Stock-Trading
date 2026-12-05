import pandas as pd
from pipeline.validate import validate_prices, validate_identity, validate_timestamps


def test_clean_prices_pass(px):
    assert validate_prices(px)["ok"]


def test_missing_values_detected(px):
    px.iloc[5, px.columns.get_loc("close")] = None
    r = validate_prices(px)
    assert not r["ok"] and any("missing" in e for e in r["errors"])


def test_duplicate_and_unsorted_dates(px):
    bad = pd.concat([px, px.iloc[[3]]])
    r = validate_prices(bad)
    assert not r["ok"]


def test_ohlc_violation(px):
    px.iloc[4, px.columns.get_loc("high")] = px["low"].iloc[4] - 5
    assert any("OHLC" in e for e in validate_prices(px)["errors"])


def test_calendar_gap(px):
    assert any("gaps" in e for e in validate_prices(px.drop(px.index[10:18]))["errors"])


def test_unreported_split_flagged(px):
    px.loc[px.index[15]:, ["open", "high", "low", "close", "adjclose"]] *= 0.1
    r = validate_prices(px)
    assert not r["ok"] and any("split-like" in e for e in r["errors"])
    ok = validate_prices(px, {"splits": [{"date": str(px.index[15].date())}], "dividends": []})
    assert not any("split-like" in e for e in ok["errors"])


def test_adj_ratio_change_without_dividend_flagged(px):
    px.loc[px.index[12]:, "adjclose"] *= 0.98
    assert any("adj/raw" in e for e in validate_prices(px)["errors"])
    ok = validate_prices(px, {"splits": [], "dividends": [{"date": str(px.index[12].date()), "amount": 2}]})
    assert ok["ok"]


def test_identity_mismatch(cfg):
    f = pd.DataFrame({"x": [1]}); f.attrs["entity"] = {"cik": "0000000001", "tickers": ["AMD"]}
    assert not validate_identity(f, cfg)["ok"]
    f.attrs["entity"] = {"cik": cfg["cik"], "tickers": [cfg["ticker"]]}
    assert validate_identity(f, cfg)["ok"]


def test_timestamps_future_and_missing():
    f = pd.DataFrame({"filingDate": ["2025-01-02"], "available_at": [pd.Timestamp("2099-01-02", tz="UTC")]})
    assert not validate_timestamps(f)["ok"]
    f = pd.DataFrame({"filingDate": ["2025-01-02"], "available_at": [pd.NaT]})
    f["available_at"] = pd.to_datetime(f["available_at"], utc=True)
    assert not validate_timestamps(f)["ok"]
