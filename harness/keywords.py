"""Keyword map: group queries into topics, score value x opportunity x effort
(each 1-3, max 27), pick a target page and flag pages competing for a topic.

Topics come from config.yaml:

    keywords:
      min_impressions: 50
      topics:
        pricing:   {patterns: ["price", "cost", "pricing"], value: 3}
        how-to:    {patterns: ["how to"], value: 2}

Queries that match no topic are grouped by their two most frequent
non-stopword tokens, so nothing is dropped.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

STOP = set("a an and are as at be best by can do does for free from how i in is it my of on or the to vs what when where which who why with you your".split())


def tokens(q: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", q.lower()) if t not in STOP and len(t) > 1]


def assign_topic(query: str, topics: dict, brand_rx=None) -> str:
    if brand_rx and brand_rx.search(query):
        return "_brand"
    ql = query.lower()
    for name, spec in topics.items():
        for p in spec.get("patterns", []):
            if re.search(rf"\b{re.escape(p.lower())}\b", ql):
                return name
    toks = tokens(query)
    return " ".join(sorted(toks[:2])) or "_misc"


def opportunity(impressions: float, position: float) -> int:
    if position <= 3:
        return 1  # already winning
    if 4 <= position <= 30 and impressions >= 500:
        return 3
    if position <= 50 and impressions >= 100:
        return 2
    return 1


def effort(best_position: float | None) -> int:
    """3 = easiest (page exists and is close), 1 = hardest (new page needed)."""
    if best_position is None or best_position > 50:
        return 1
    if best_position <= 20:
        return 3
    return 2


def build_map(rows: list[dict], cfg) -> dict:
    from .gsc import brand_regex

    kw = cfg.keywords or {}
    topics_cfg = kw.get("topics", {})
    min_impr = kw.get("min_impressions", 50)
    rx = brand_regex(cfg.brand_terms)

    topic_rows = defaultdict(list)
    for r in rows:
        topic_rows[assign_topic(r["query"], topics_cfg, rx)].append(r)

    topics, cannibal = [], []
    for name, rs in topic_rows.items():
        if name.startswith("_"):
            continue
        impr = sum(r["impressions"] for r in rs)
        if impr < min_impr:
            continue
        clicks = sum(r["clicks"] for r in rs)
        pages = defaultdict(lambda: {"impressions": 0.0, "clicks": 0.0, "pos_w": 0.0})
        for r in rs:
            p = pages[r["page"]]
            p["impressions"] += r["impressions"]
            p["clicks"] += r["clicks"]
            p["pos_w"] += r["position"] * r["impressions"]
        page_list = sorted(
            ({"page": u, "impressions": v["impressions"], "clicks": v["clicks"],
              "position": round(v["pos_w"] / v["impressions"], 1) if v["impressions"] else None}
             for u, v in pages.items()),
            key=lambda x: -x["impressions"])
        target = page_list[0] if page_list else None
        pos = sum(r["position"] * r["impressions"] for r in rs) / impr
        value = int(topics_cfg.get(name, {}).get("value", 2))
        opp = opportunity(impr, pos)
        eff = effort(target["position"] if target else None)
        action = "refresh" if target and target["position"] and target["position"] <= 50 else "new"
        top_queries = [q for q, _ in Counter({r["query"]: r["impressions"] for r in rs}).most_common(8)]
        topics.append(dict(
            topic=name, impressions=round(impr), clicks=round(clicks), position=round(pos, 1),
            value=value, opportunity=opp, effort=eff, score=value * opp * eff,
            target_page=target["page"] if target else None, action=action,
            top_queries=top_queries, pages=page_list[:5],
        ))
        big = [p for p in page_list if p["impressions"] >= 0.2 * impr and p["impressions"] >= min_impr]
        if len(big) >= 2:
            cannibal.append(dict(topic=name, impressions=round(impr), pages=[p["page"] for p in big]))

    topics.sort(key=lambda t: (-t["score"], -t["impressions"]))
    cannibal.sort(key=lambda c: -c["impressions"])
    return {"topics": topics, "cannibalization": cannibal}
