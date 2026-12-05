"""Data validation: prices, identity, timestamps. Returns reports; `assert_*` helpers raise."""
from __future__ import annotations
from datetime import datetime, timezone
import numpy as np
import pandas as pd


def validate_prices(df: pd.DataFrame, events: dict | None = None, max_gap_days: int = 5,
                    max_abs_ret: float = 0.30) -> dict:
    """Checks: index order/duplicates, missing values, OHLC bounds, calendar gaps, return outliers (split
    discontinuities), and adj/raw reconciliation (adj-factor may only change on ex-dividend dates)."""
    errs, warns = [], []
    if not df.index.is_monotonic_increasing:
        errs.append("index not sorted")
    if df.index.has_duplicates:
        errs.append("duplicate dates")
    nan = df[["open", "high", "low", "close", "adjclose"]].isna().sum()
    if nan.sum():
        errs.append(f"missing values: {nan[nan > 0].to_dict()}")
    d = df.dropna()
    bad = d[(d.low > d[["open", "close"]].min(axis=1) + 1e-9) | (d.high < d[["open", "close"]].max(axis=1) - 1e-9)]
    if len(bad):
        errs.append(f"OHLC bound violations on {len(bad)} rows")
    gaps = pd.Series(df.index).diff().dt.days.dropna()
    if (gaps > max_gap_days).any():
        errs.append(f"calendar gaps > {max_gap_days} days: {int((gaps > max_gap_days).sum())}")
    rets = d["close"].pct_change().abs()
    split_dates = {pd.Timestamp(x["date"]) for x in (events or {}).get("splits", [])}
    for t in rets[rets > max_abs_ret].index:
        r = d["close"].iloc[d.index.get_loc(t)] / d["close"].iloc[d.index.get_loc(t) - 1]
        near_split = any(abs(r - k) / k < 0.02 or abs(1 / r - k) / k < 0.02 for k in (2, 3, 4, 5, 10, 20))
        if near_split and t not in split_dates:
            errs.append(f"split-like discontinuity without split event on {t:%Y-%m-%d} (ratio {r:.3f})")
        else:
            warns.append(f"large genuine move {t:%Y-%m-%d} ({r - 1:+.1%}); kept, flagged")
    # adj/raw reconciliation
    ratio = d["adjclose"] / d["close"]
    chg = ratio.pct_change().abs()
    div_dates = {pd.Timestamp(x["date"]) for x in (events or {}).get("dividends", [])}
    unexplained = [t for t in chg[chg > 5e-4].index if t not in div_dates]
    if unexplained:
        errs.append(f"adj/raw ratio changes without dividend: {[t.strftime('%Y-%m-%d') for t in unexplained][:5]}")
    splits = (events or {}).get("splits", [])
    return {"ok": not errs, "errors": errs, "warnings": warns, "rows": len(df),
            "first": str(df.index[0].date()), "last": str(df.index[-1].date()), "splits": splits,
            "dividend_events": len((events or {}).get("dividends", []))}


def validate_identity(filings: pd.DataFrame, cfg: dict) -> dict:
    ent = filings.attrs.get("entity", {})
    ok = ent.get("cik") == cfg["cik"] and cfg["ticker"] in (ent.get("tickers") or [])
    return {"ok": ok, "entity": ent}


def validate_timestamps(filings: pd.DataFrame, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    errs = []
    if filings["available_at"].isna().any():
        errs.append("missing acceptanceDateTime")
    if (filings["available_at"] > now).any():
        errs.append("available_at in the future")
    fd = pd.to_datetime(filings["filingDate"]).dt.tz_localize("UTC")
    # weekend/after-hours filings are accepted up to ~3 days before their official filing date
    if (filings["available_at"].dt.normalize() < fd - pd.Timedelta(days=4)).any():
        errs.append("acceptance more than 4 days earlier than filing date")
    if (filings["available_at"].dt.normalize() > fd + pd.Timedelta(days=1)).any():
        errs.append("acceptance later than filing date")
    return {"ok": not errs, "errors": errs, "n": len(filings)}


def trading_calendar_ok(df: pd.DataFrame, d: pd.Timestamp, need_future: int) -> bool:
    """True if date d is a trading day with enough rows after it to realise the outcome."""
    if d not in df.index:
        return False
    return df.index.get_loc(d) + need_future < len(df)
