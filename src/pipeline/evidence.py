"""Evidence store + the point-in-time gate. `visible_evidence` is the ONLY way text reaches a prompt."""
from __future__ import annotations
import re
from dataclasses import dataclass, asdict
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from .ingest import fetch_filing_text, stable_id

NY = ZoneInfo("America/New_York")

ITEM_DESC = {
    "1.01": "Entry into a material agreement", "2.02": "Results of operations (earnings release)",
    "2.03": "Creation of a direct financial obligation", "5.02": "Officer/director changes or compensation",
    "5.07": "Shareholder vote results", "7.01": "Regulation FD disclosure", "8.01": "Other events",
    "9.01": "Financial statements and exhibits",
}


@dataclass(frozen=True)
class Evidence:
    id: str
    source: str            # EDGAR-8K | GDELT
    available_at: datetime  # tz-aware UTC
    title: str
    text: str
    quality: str           # exact | approximate
    url: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["available_at"] = self.available_at.isoformat()
        return d


def decision_timestamp(d: date | str, local_close: str = "16:00") -> datetime:
    """Decision moment = exchange close of the decision day (DST-aware), as UTC."""
    if isinstance(d, str):
        d = date.fromisoformat(d)
    hh, mm = map(int, local_close.split(":"))
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=NY).astimezone(timezone.utc)


def visible_evidence(evs: list[Evidence], decision_ts: datetime, lookback_days: int | None = None,
                     headline_lookback_days: int | None = None) -> list[Evidence]:
    """Strict point-in-time filter: available_at <= decision_ts (and within lookback). Newest first."""
    def lb(e: Evidence) -> int | None:
        return headline_lookback_days if (e.source == "GDELT" and headline_lookback_days is not None) else lookback_days
    out = [e for e in evs if e.available_at <= decision_ts
           and (lb(e) is None or (decision_ts - e.available_at).days <= lb(e))]
    return sorted(out, key=lambda e: e.available_at, reverse=True)


def _clean_exhibit(txt: str) -> str:
    return re.sub(r"^EX-\d+(\.\d+)?\s+\d+\s+\S+\s+EX-\d+(\.\d+)?\s+Document\s*", "", txt)


def _body_without_cover(txt: str) -> str:
    m = re.search(r"Item\s+\d\.\d\d", txt)
    return txt[m.start():] if m else txt


def _primary_items_only(txt: str) -> str:
    """Item text of the 8-K itself: drop the cover page, and the exhibit list / signature block at the end."""
    body = _body_without_cover(txt)
    m = re.search(r"Item\s+9\.01|SIGNATURES?\b", body)
    return body[: m.start()].strip() if m and m.start() > 0 else body.strip()


def compose_8k_body(docs: dict[str, str], primary: str) -> str:
    """8-K item text first, then exhibit 99.x (press releases, CFO commentary) in their filing order.
    Legal exhibits (EX-1 underwriting agreements, EX-4 indentures, EX-10 contracts) are omitted: boilerplate.
    Each document appears exactly once."""
    parts = [_primary_items_only(docs[primary])]
    for n, t in docs.items():
        if n != primary and re.match(r"EX-99", t.strip()):
            parts.append(_clean_exhibit(t))
    return " ".join(p for p in parts if p)


def build_edgar_evidence(cfg: dict, filings: pd.DataFrame) -> list[Evidence]:
    out = []
    e8 = filings[(filings["form"] == "8-K") & (filings["available_at"] >= "2025-04-01")]
    maxc = cfg["evidence"]["max_doc_chars"]
    for _, r in e8.iterrows():
        d = fetch_filing_text(cfg, r.accessionNumber, r.primaryDocument)
        docs = d["docs"]
        items = [i for i in str(r["items"]).split(",") if i]
        item_txt = "; ".join(f"{i} {ITEM_DESC.get(i, '')}".strip() for i in items)
        text = f"Form 8-K filed {r.available_at:%Y-%m-%d %H:%M} UTC. Items: {item_txt}. " + \
            compose_8k_body(docs, r.primaryDocument)
        text = text[:maxc]
        out.append(Evidence(
            id=f"EDGAR-8K-{r.accessionNumber}", source="EDGAR-8K", available_at=r.available_at.to_pydatetime(),
            title=f"8-K ({', '.join(items)})", text=text, quality="exact", url=d["base_url"]))
    return out


def build_gdelt_evidence(arts: list[dict], max_per_title: int = 1) -> list[Evidence]:
    seen, out = set(), []
    for a in arts:
        title = re.sub(r"\s+", " ", a.get("title", "")).strip()
        if not re.search(r"nvidia|nvda|jensen huang", title, re.I):
            continue
        key = re.sub(r"\W+", "", title.lower())[:80]
        if key in seen or not a.get("seendate"):
            continue
        seen.add(key)
        ts = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        out.append(Evidence(id=stable_id("GDELT", a["url"]), source="GDELT", available_at=ts, title=title,
                            text=f"{title} ({a.get('domain', '')})", quality="approximate", url=a["url"]))
    return out


def select_for_prompt(vis: list[Evidence], cfg: dict) -> list[Evidence]:
    """Most recent filings (full text) and most recent headlines, within configured caps."""
    k8 = [e for e in vis if e.source == "EDGAR-8K"][: cfg["evidence"]["max_8k_docs"]]
    kn = [e for e in vis if e.source == "GDELT"][: cfg["evidence"]["max_headlines"]]
    return sorted(k8 + kn, key=lambda e: e.available_at, reverse=True)
