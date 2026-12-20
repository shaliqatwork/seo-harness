"""Content queue (content/queue.json), rebuilt from the keyword map.

Item status: open -> drafted -> approved -> published (or skipped).
Rebuilding keeps the status of items already in the queue.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def path(cfg) -> Path:
    return Path(cfg.content_dir) / "queue.json"


def load(cfg) -> list[dict]:
    p = path(cfg)
    return json.loads(p.read_text()) if p.exists() else []


def save(cfg, items: list[dict]) -> None:
    path(cfg).parent.mkdir(parents=True, exist_ok=True)
    path(cfg).write_text(json.dumps(items, indent=2))


def rebuild(cfg, kmap: dict) -> list[dict]:
    blog = cfg.blog or {}
    n_new = int(blog.get("new_per_month", 4))
    n_refresh = int(blog.get("refresh_per_month", 3))
    old = {i["slug"]: i for i in load(cfg)}
    keep = [i for i in old.values() if i["status"] not in ("open",)]
    fresh, new_c, ref_c = [], 0, 0
    for t in kmap["topics"]:
        slug = slugify(t["topic"])
        if slug in old and old[slug]["status"] != "open":
            continue
        if t["action"] == "new" and new_c < n_new:
            new_c += 1
        elif t["action"] == "refresh" and ref_c < n_refresh:
            ref_c += 1
        else:
            continue
        fresh.append(dict(
            slug=slug, topic=t["topic"], type=t["action"], score=t["score"],
            primary_keyword=t["top_queries"][0] if t["top_queries"] else t["topic"],
            secondary_keywords=t["top_queries"][1:6], target_page=t["target_page"],
            status="open", added=dt.date.today().isoformat(),
            sources=f"content/sources/{slug}.md",
        ))
    items = fresh + keep
    save(cfg, items)
    return items


def next_open(cfg) -> dict | None:
    """Highest-score open item that has its research notes written."""
    for item in sorted(load(cfg), key=lambda i: -i.get("score", 0)):
        if item["status"] == "open" and (Path(cfg.root) / item["sources"]).exists():
            return item
    return None


def set_status(cfg, slug: str, status: str, **extra) -> None:
    items = load(cfg)
    for i in items:
        if i["slug"] == slug:
            i["status"] = status
            i.update(extra)
    save(cfg, items)
