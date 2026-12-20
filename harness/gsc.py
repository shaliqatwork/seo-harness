"""Google Search Console: pull search analytics and split brand vs non-brand."""
from __future__ import annotations

import datetime as dt
import re
from typing import Iterable

from .google_auth import credentials

SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]


def service():
    from googleapiclient.discovery import build

    return build("searchconsole", "v1", credentials=credentials(SCOPES), cache_discovery=False)


def date_range(days: int, lag: int = 3, today: dt.date | None = None) -> tuple[str, str]:
    """GSC data lags ~2-3 days; end the window `lag` days ago."""
    today = today or dt.date.today()
    end = today - dt.timedelta(days=lag)
    start = end - dt.timedelta(days=days - 1)
    return start.isoformat(), end.isoformat()


def query(svc, prop: str, start: str, end: str, dimensions: list[str], row_limit: int = 25000) -> list[dict]:
    rows, start_row = [], 0
    while True:
        body = {
            "startDate": start,
            "endDate": end,
            "dimensions": dimensions,
            "rowLimit": row_limit,
            "startRow": start_row,
        }
        resp = svc.searchanalytics().query(siteUrl=prop, body=body).execute()
        batch = resp.get("rows", [])
        for r in batch:
            rec = dict(zip(dimensions, r["keys"]))
            rec.update(clicks=r["clicks"], impressions=r["impressions"], ctr=r["ctr"], position=r["position"])
            rows.append(rec)
        if len(batch) < row_limit:
            return rows
        start_row += row_limit


def brand_regex(terms: Iterable[str]) -> re.Pattern | None:
    terms = [t.strip() for t in terms if t.strip()]
    if not terms:
        return None
    return re.compile("|".join(re.escape(t) for t in terms), re.I)


def is_brand(q: str, rx: re.Pattern | None) -> bool:
    return bool(rx and rx.search(q))


def summarize(rows: list[dict]) -> dict:
    clicks = sum(r["clicks"] for r in rows)
    impr = sum(r["impressions"] for r in rows)
    # impression-weighted average position
    pos = sum(r["position"] * r["impressions"] for r in rows) / impr if impr else 0.0
    return {
        "clicks": clicks,
        "impressions": impr,
        "ctr": clicks / impr if impr else 0.0,
        "position": round(pos, 1),
    }


def split_brand(query_rows: list[dict], terms: Iterable[str]) -> dict:
    rx = brand_regex(terms)
    brand = [r for r in query_rows if is_brand(r["query"], rx)]
    non = [r for r in query_rows if not is_brand(r["query"], rx)]
    return {"brand": summarize(brand), "non_brand": summarize(non)}


def top(rows: list[dict], key: str = "clicks", n: int = 10) -> list[dict]:
    return sorted(rows, key=lambda r: (-r[key], -r["impressions"]))[:n]


def pull_window(cfg, days: int, svc=None) -> dict:
    svc = svc or service()
    start, end = date_range(days)
    by_query = query(svc, cfg.gsc_property, start, end, ["query"])
    by_page = query(svc, cfg.gsc_property, start, end, ["page"])
    return {
        "start": start,
        "end": end,
        "total": summarize(by_page),
        **split_brand(by_query, cfg.brand_terms),
        "top_queries": top(by_query),
        "top_pages": top(by_page),
    }


def export_query_page(cfg, days: int = 90, svc=None) -> list[dict]:
    """Query x page rows for the keyword map."""
    svc = svc or service()
    start, end = date_range(days)
    return query(svc, cfg.gsc_property, start, end, ["query", "page"])
