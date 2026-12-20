"""Change tracker: Search Console numbers for a page before a change and
28 days after, so you can see which refreshes, merges and new posts worked."""
from __future__ import annotations

import datetime as dt

from . import state

FILE = "tracker.json"
WINDOW = 28


def page_metrics(cfg, url: str, start: dt.date, end: dt.date, svc=None) -> dict:
    from . import gsc

    svc = svc or gsc.service()
    body = {"startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": ["page"],
            "dimensionFilterGroups": [{"filters": [{"dimension": "page", "operator": "equals", "expression": url}]}]}
    rows = svc.searchanalytics().query(siteUrl=cfg.gsc_property, body=body).execute().get("rows", [])
    if not rows:
        return {"clicks": 0, "impressions": 0, "position": None}
    r = rows[0]
    return {"clicks": r["clicks"], "impressions": r["impressions"], "position": round(r["position"], 1)}


def record_before(cfg, url: str, label: str, kind: str = "refresh", today=None, metrics_fn=page_metrics) -> dict:
    today = today or dt.date.today()
    end = today - dt.timedelta(days=3)
    entry = {"url": url, "label": label, "kind": kind, "changed": today.isoformat(),
             "before": metrics_fn(cfg, url, end - dt.timedelta(days=WINDOW - 1), end), "after": None}
    data = state.read(cfg, FILE, [])
    data.append(entry)
    state.write(cfg, FILE, data)
    return entry


def check_due(cfg, today=None, metrics_fn=page_metrics) -> list[dict]:
    """Fill in 'after' for changes made WINDOW+3 days ago or more."""
    today = today or dt.date.today()
    data = state.read(cfg, FILE, [])
    done = []
    for e in data:
        if e["after"] is not None:
            continue
        changed = dt.date.fromisoformat(e["changed"])
        start, end = changed + dt.timedelta(days=1), changed + dt.timedelta(days=WINDOW)
        if end + dt.timedelta(days=3) > today:
            continue
        e["after"] = metrics_fn(cfg, e["url"], start, end)
        done.append(e)
    state.write(cfg, FILE, data)
    return done
