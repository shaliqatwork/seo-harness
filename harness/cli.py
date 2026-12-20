"""Command line: python -m harness <command>"""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import config as config_mod


def cmd_daily(cfg, a):
    from . import mailer, report, tracker

    last_err = None
    for attempt in range(1, a.tries + 1):
        try:
            rep = report.run_daily(cfg)
            print(json.dumps(rep["gsc28"]["non_brand"]))
            try:
                tracker.check_due(cfg)
            except Exception as e:
                print(f"tracker check failed: {e}")
            return 0
        except Exception as e:
            last_err = e
            print(f"daily attempt {attempt} failed: {e}", file=sys.stderr)
            if attempt < a.tries:
                time.sleep(a.wait)
    mailer.send(cfg.alert_to, f"{cfg.site_name} daily SEO report FAILED", f"<pre>{last_err}</pre>")
    return 1


def cmd_weekly(cfg, a):
    from . import audit

    r = audit.run_weekly(cfg)
    print(f"score {r['score']} ({r['pages']} pages)")
    return 0


def cmd_keywords(cfg, a):
    from . import gsc, keywords, queue, state

    rows = gsc.export_query_page(cfg, days=a.days)
    state.write(cfg, "gsc_query_page_90d.json", rows)
    kmap = keywords.build_map(rows, cfg)
    state.write(cfg, "keyword_map.json", kmap)
    print(f"{len(kmap['topics'])} topics, {len(kmap['cannibalization'])} competing groups")
    if a.rebuild_queue:
        items = queue.rebuild(cfg, kmap)
        missing = [i["sources"] for i in items if i["status"] == "open"
                   and not (cfg.root / i["sources"]).exists()]
        print(f"queue: {len(items)} items; research notes missing: {missing}")
    return 0


def cmd_blog(cfg, a):
    from . import blog

    res = blog.run(cfg)
    print(json.dumps(res, default=str) if res else "nothing to draft")
    return 0


def cmd_approve(cfg, a):
    from . import blog

    print(json.dumps(blog.approve(cfg, a.slug)))
    return 0


def cmd_track(cfg, a):
    from . import tracker

    print(json.dumps(tracker.record_before(cfg, a.url, a.label, kind=a.kind)))
    return 0


def cmd_meta(cfg, a):
    from .wordpress import WP

    wp = WP(cfg)
    post = wp.find_by_url(a.url)
    if not post:
        print("post not found")
        return 1
    wp.set_seo_meta(post["id"], a.title, a.description, post["_kind"])
    ok = wp.verify_live_title(a.url, a.title)
    print("live title updated" if ok else "saved, but live page does not show it yet (cache?)")
    return 0


def cmd_access(cfg, a):
    from . import ga4, gsc
    from .wordpress import WP

    results = {}
    try:
        sites = gsc.service().sites().list().execute().get("siteEntry", [])
        results["search_console"] = any(s["siteUrl"] == cfg.gsc_property for s in sites) or "property not visible"
    except Exception as e:
        results["search_console"] = f"error: {e}"
    try:
        results["ga4"] = "skipped" if ga4.pull(cfg).get("skipped") else True
    except Exception as e:
        results["ga4"] = f"error: {e}"
    try:
        if (cfg.wordpress or {}).get("url"):
            WP(cfg)._req("GET", "/users/me", params={"context": "edit"})
            results["wordpress"] = True
        else:
            results["wordpress"] = "not configured"
    except Exception as e:
        results["wordpress"] = f"error: {e}"
    print(json.dumps(results, indent=2))
    return 0 if all(v is True or v in ("skipped", "not configured") for v in results.values()) else 1


def main(argv=None):
    p = argparse.ArgumentParser(prog="harness")
    p.add_argument("--config")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("daily"); d.add_argument("--tries", type=int, default=3); d.add_argument("--wait", type=int, default=900)
    sub.add_parser("weekly")
    k = sub.add_parser("keywords"); k.add_argument("--days", type=int, default=90); k.add_argument("--rebuild-queue", action="store_true")
    sub.add_parser("blog")
    ap = sub.add_parser("approve"); ap.add_argument("slug")
    t = sub.add_parser("track"); t.add_argument("url"); t.add_argument("label"); t.add_argument("--kind", default="refresh")
    m = sub.add_parser("meta"); m.add_argument("url"); m.add_argument("title"); m.add_argument("description")
    sub.add_parser("access")
    a = p.parse_args(argv)
    cfg = config_mod.load(a.config)
    return globals()[f"cmd_{a.cmd}"](cfg, a)
