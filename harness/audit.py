"""Weekly audit: score out of 100, issues by severity, quick wins, week-on-week diff."""
from __future__ import annotations

import datetime as dt
import html
from collections import Counter, defaultdict

from . import state

# (check id, severity, weight, description)
CHECKS = {
    "status_error": ("high", 5, "Page returns 4xx/5xx"),
    "redirect_chain": ("medium", 2, "Internal link goes through 2+ redirects"),
    "missing_title": ("high", 4, "Missing <title>"),
    "title_length": ("low", 1, "Title shorter than 20 or longer than 65 characters"),
    "duplicate_title": ("medium", 2, "Title used by more than one page"),
    "missing_meta": ("medium", 2, "Missing meta description"),
    "meta_length": ("low", 1, "Meta description shorter than 70 or longer than 160 characters"),
    "h1_count": ("medium", 2, "Page does not have exactly one H1"),
    "canonical_missing": ("medium", 2, "No canonical tag"),
    "canonical_other": ("low", 1, "Canonical points to a different URL"),
    "noindex_in_sitemap": ("high", 4, "noindex page listed in sitemap"),
    "thin_content": ("low", 1, "Fewer than 300 words"),
    "img_alt": ("low", 1, "Images missing alt text"),
    "no_schema": ("low", 1, "No structured data"),
    "orphan": ("medium", 2, "In sitemap but no internal links point to it"),
    "not_in_sitemap": ("low", 1, "Indexable 200 page not in sitemap"),
}
QUICK_WIN = {"missing_meta", "title_length", "meta_length", "missing_title", "img_alt", "canonical_missing", "duplicate_title"}


def find_issues(crawl: dict) -> list[dict]:
    pages = crawl["pages"]
    ok = [p for p in pages if p["status"] == 200 and not p["error"]]
    issues = []

    def add(check, url, detail=""):
        sev, _, desc = CHECKS[check]
        issues.append(dict(check=check, severity=sev, url=url, description=desc, detail=detail))

    linked_to = set()
    for p in ok:
        linked_to.update(p["internal_links"])
    titles = defaultdict(list)
    for p in pages:
        if p["status"] >= 400:
            add("status_error", p["url"], str(p["status"]))
        elif p["error"] and "robots" not in p["error"]:
            add("status_error", p["url"], p["error"][:80])
        if p["redirects"] >= 2:
            add("redirect_chain", p["url"], f"{p['redirects']} hops")
    for p in ok:
        u = p["url"]
        noindex = "noindex" in p["robots_meta"]
        if not p["title"]:
            add("missing_title", u)
        else:
            titles[p["title"]].append(u)
            if not 20 <= len(p["title"]) <= 65:
                add("title_length", u, f"{len(p['title'])} chars")
        if not p["meta_description"]:
            add("missing_meta", u)
        elif not 70 <= len(p["meta_description"]) <= 160:
            add("meta_length", u, f"{len(p['meta_description'])} chars")
        if len(p["h1"]) != 1:
            add("h1_count", u, f"{len(p['h1'])} H1s")
        if not p["canonical"]:
            add("canonical_missing", u)
        elif p["canonical"].rstrip("/") != p["final_url"].rstrip("/"):
            add("canonical_other", u, p["canonical"])
        if noindex and p["in_sitemap"]:
            add("noindex_in_sitemap", u)
        if p["word_count"] < 300 and not noindex:
            add("thin_content", u, f"{p['word_count']} words")
        if p["images_missing_alt"]:
            add("img_alt", u, f"{p['images_missing_alt']} images")
        if not p["has_schema"]:
            add("no_schema", u)
        if p["in_sitemap"] and u not in linked_to:
            add("orphan", u)
        if not p["in_sitemap"] and not noindex and crawl.get("sitemap_url_count"):
            add("not_in_sitemap", u)
    for t, urls in titles.items():
        if len(urls) > 1:
            for u in urls:
                add("duplicate_title", u, f"shared by {len(urls)} pages")
    return issues


def score(issues: list[dict], page_count: int) -> int:
    """100 minus weighted share of affected pages per check (capped per check)."""
    if page_count == 0:
        return 0
    by_check = Counter(i["check"] for i in issues)
    penalty = 0.0
    for check, n in by_check.items():
        weight = CHECKS[check][1]
        penalty += weight * min(n / page_count, 1.0)
    total_weight = sum(w for _, w, _ in CHECKS.values())
    return max(0, round(100 - penalty / total_weight * 100 * 2.5))


def quick_wins(issues: list[dict], n: int = 5) -> list[dict]:
    counts = Counter(i["check"] for i in issues if i["check"] in QUICK_WIN)
    return [dict(check=c, description=CHECKS[c][2], pages=k) for c, k in counts.most_common(n)]


def run_weekly(cfg, crawl_fn=None, send=None, cannibal=None) -> dict:
    from . import crawl as _crawl, mailer

    crawl_fn, send = crawl_fn or _crawl.crawl, send or mailer.send
    data = crawl_fn(cfg)
    issues = find_issues(data)
    pages = len(data["pages"])
    s = score(issues, pages)
    prev = state.read(cfg, "last_audit.json") or {}
    sev = Counter(i["severity"] for i in issues)
    result = {
        "date": dt.date.today().isoformat(),
        "pages": pages,
        "score": s,
        "previous_score": prev.get("score"),
        "severity_counts": dict(sev),
        "quick_wins": quick_wins(issues),
        "issues": issues,
        "robots_txt_found": data["robots_txt_found"],
        "sitemap_url_count": data["sitemap_url_count"],
        "cannibalization": cannibal if cannibal is not None else (state.read(cfg, "keyword_map.json") or {}).get("cannibalization", []),
    }
    state.write(cfg, "last_audit.json", result)
    out = render(cfg, result)
    (cfg.root / "reports").mkdir(exist_ok=True)
    (cfg.root / "reports" / f"audit-{result['date']}.html").write_text(out)
    send(cfg.report_to, f"{cfg.site_name} weekly SEO audit · score {s}", out)
    return result


def render(cfg, r: dict) -> str:
    delta = "" if r["previous_score"] is None else f" (last week {r['previous_score']})"
    parts = [f"<h2>{html.escape(cfg.site_name)} · weekly audit</h2>",
             f"<p><b>Score {r['score']}/100</b>{delta} · {r['pages']} URLs crawled · "
             f"{r['sitemap_url_count']} in sitemaps · robots.txt {'found' if r['robots_txt_found'] else 'missing'}</p>",
             "<p>Issues: " + ", ".join(f"{k} {v}" for k, v in sorted(r["severity_counts"].items())) + "</p>",
             "<h3>Top quick wins</h3><ol>" +
             "".join(f"<li>{html.escape(q['description'])} · {q['pages']} pages</li>" for q in r["quick_wins"]) + "</ol>"]
    if r["cannibalization"]:
        parts.append("<h3>Pages competing for the same searches</h3><ul>" + "".join(
            f"<li><b>{html.escape(c['topic'])}</b> ({c['impressions']} impr.): " +
            ", ".join(html.escape(u) for u in c["pages"]) + "</li>" for c in r["cannibalization"][:10]) + "</ul>")
    high = [i for i in r["issues"] if i["severity"] == "high"][:25]
    if high:
        parts.append("<h3>High severity</h3><ul>" + "".join(
            f"<li>{html.escape(i['description'])}: {html.escape(i['url'])} {html.escape(i['detail'])}</li>" for i in high) + "</ul>")
    return "\n".join(parts)
