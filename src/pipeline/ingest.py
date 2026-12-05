"""Ingestion: prices (Yahoo chart API), SEC EDGAR filings (acceptance timestamps), GDELT headlines.

Raw responses are cached on disk (data/raw) so every later step is reproducible offline.
"""
from __future__ import annotations
import hashlib
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import warnings

import pandas as pd
import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

from .config import abspath


def _ua(cfg: dict) -> str:
    return os.environ.get("SEC_USER_AGENT", cfg["data"]["user_agent"])


def _ts(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)


# ----------------------------------------------------------------------------- prices
def fetch_prices_raw(cfg: dict, force: bool = False) -> Path:
    cache = abspath(cfg, cfg["data"]["cache_dir"]) / f"yahoo_{cfg['ticker']}.json"
    if cache.exists() and not force:
        return cache
    p1 = int(_ts(cfg["data"]["price_start"]).timestamp())
    p2 = int(_ts(cfg["data"]["price_end"]).timestamp()) + 86400
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{cfg['ticker']}"
    r = requests.get(url, params={"period1": p1, "period2": p2, "interval": "1d", "events": "div|split"},
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(r.text, encoding="utf-8")
    return cache


def parse_prices(raw_path: Path) -> tuple[pd.DataFrame, dict]:
    """Returns (df indexed by exchange-local trading date, meta incl. split/dividend events)."""
    d = json.loads(Path(raw_path).read_text(encoding="utf-8"))["chart"]["result"][0]
    meta = d["meta"]
    off = meta.get("gmtoffset", 0)
    idx = [datetime.fromtimestamp(t + off, tz=timezone.utc).date() for t in d["timestamp"]]
    q = d["indicators"]["quote"][0]
    df = pd.DataFrame({
        "open": q["open"], "high": q["high"], "low": q["low"], "close": q["close"], "volume": q["volume"],
        "adjclose": d["indicators"]["adjclose"][0]["adjclose"],
    }, index=pd.to_datetime(idx))
    df.index.name = "date"
    events = {
        "splits": [{"date": datetime.fromtimestamp(v["date"], tz=timezone.utc).date().isoformat(),
                    "numerator": v["numerator"], "denominator": v["denominator"]}
                   for v in d.get("events", {}).get("splits", {}).values()],
        "dividends": [{"date": datetime.fromtimestamp(v["date"], tz=timezone.utc).date().isoformat(),
                       "amount": v["amount"]} for v in d.get("events", {}).get("dividends", {}).values()],
        "symbol": meta.get("symbol"),
    }
    return df, events


# ----------------------------------------------------------------------------- EDGAR
def _get_sec(cfg: dict, url: str, as_json: bool = False):
    time.sleep(0.25)  # SEC fair-access: <10 req/s
    r = requests.get(url, headers={"User-Agent": _ua(cfg)}, timeout=60)
    r.raise_for_status()
    return r.json() if as_json else r.text


def fetch_filing_list(cfg: dict, force: bool = False) -> pd.DataFrame:
    cache = abspath(cfg, cfg["data"]["cache_dir"]) / "edgar_submissions.json"
    if cache.exists() and not force:
        d = json.loads(cache.read_text(encoding="utf-8"))
    else:
        d = _get_sec(cfg, f"https://data.sec.gov/submissions/CIK{cfg['cik']}.json", as_json=True)
        cache.write_text(json.dumps(d), encoding="utf-8")
    r = d["filings"]["recent"]
    df = pd.DataFrame(r)
    df["available_at"] = pd.to_datetime(df["acceptanceDateTime"], utc=True)
    df.attrs["entity"] = {"name": d.get("name"), "cik": d.get("cik"), "tickers": d.get("tickers")}
    return df


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for t in soup(["script", "style", "head"]):
        t.decompose()
    # inline-XBRL hidden header block
    for t in soup.find_all(["ix:header"]):
        t.decompose()
    txt = soup.get_text(" ")
    return re.sub(r"\s+", " ", txt).strip()


def fetch_filing_text(cfg: dict, accession: str, primary_doc: str, max_exhibits: int = 2) -> dict:
    """Fetch primary 8-K document + up to N exhibit htm files (press release, CFO commentary). Cached."""
    nodash = accession.replace("-", "")
    cik = str(int(cfg["cik"]))
    cache = abspath(cfg, cfg["data"]["cache_dir"]) / "edgar_docs" / f"{accession}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{nodash}/"
    index = _get_sec(cfg, base + "index.json", as_json=True)["directory"]["item"]
    names = [i["name"] for i in index]
    exhibits = [n for n in names if n.lower().endswith(".htm") and n != primary_doc
                and not re.fullmatch(r"r\d+\.htm", n.lower()) and "index" not in n.lower()]
    # press release first ("pr" / "ex99"), then others
    exhibits.sort(key=lambda n: (0 if re.search(r"(pr|ex-?99)", n.lower()) else 1, n))
    docs = {primary_doc: html_to_text(_get_sec(cfg, base + primary_doc))}
    for n in exhibits[:max_exhibits]:
        docs[n] = html_to_text(_get_sec(cfg, base + n))
    out = {"accession": accession, "base_url": base, "docs": docs}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out), encoding="utf-8")
    return out


# ----------------------------------------------------------------------------- GDELT
def fetch_gdelt_window(cfg: dict, start: datetime, end: datetime) -> list[dict]:
    """One cached GDELT DOC 2.0 query window. seendate = first crawl time (approximate availability)."""
    key = f"{start:%Y%m%d%H%M%S}_{end:%Y%m%d%H%M%S}"
    cache = abspath(cfg, cfg["data"]["cache_dir"]) / "gdelt" / f"{key}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    params = {"query": 'Nvidia sourcelang:english', "mode": "artlist", "maxrecords": 250, "format": "json",
              "startdatetime": f"{start:%Y%m%d%H%M%S}", "enddatetime": f"{end:%Y%m%d%H%M%S}", "sort": "hybridrel"}
    arts: list[dict] | None = None
    for attempt in range(12):
        time.sleep(5.5)  # GDELT: max 1 request / 5 s
        try:
            r = requests.get("https://api.gdeltproject.org/api/v2/doc/doc", params=params,
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
        except requests.RequestException:
            time.sleep(20 * (attempt + 1))
            continue
        if r.status_code == 200 and r.text.strip().startswith("{"):
            arts = r.json().get("articles", [])
            break
        if r.status_code == 200 and not r.text.strip():
            arts = []
            break
        time.sleep(20 * (attempt + 1))
    if arts is None:
        raise RuntimeError(f"GDELT failed for {key}")
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(arts), encoding="utf-8")
    return arts


def fetch_gdelt_for_decision(cfg: dict, decision_ts: datetime) -> list[dict]:
    """Headlines first seen in [decision_ts - headline_lookback_days, decision_ts]; the API query itself is
    time-bounded by the decision moment (a second, independent point-in-time safeguard)."""
    days = cfg["evidence"]["headline_lookback_days"]
    return fetch_gdelt_window(cfg, decision_ts - timedelta(days=days), decision_ts)


def stable_id(prefix: str, s: str) -> str:
    return f"{prefix}-{hashlib.sha1(s.encode()).hexdigest()[:8].upper()}"
