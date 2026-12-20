"""Publishing checks run on every draft before it reaches WordPress."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

ALLOWED_TAGS = {"p", "h2", "h3", "h4", "ul", "ol", "li", "a", "strong", "em", "blockquote",
                "table", "thead", "tbody", "tr", "th", "td", "img", "figure", "figcaption", "br", "code", "pre"}


def run(draft: dict, cfg) -> list[str]:
    """Return a list of problems; empty means the draft passes."""
    blog = cfg.blog or {}
    problems = []
    html = draft.get("html", "")
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)

    for term in blog.get("forbidden_terms", []):
        if re.search(rf"\b{re.escape(term)}\b", text + " " + draft.get("title", ""), re.I):
            problems.append(f"Forbidden term used: {term}")

    bad_tags = sorted({t.name for t in soup.find_all(True)} - ALLOWED_TAGS)
    if bad_tags:
        problems.append(f"Disallowed HTML tags: {', '.join(bad_tags)}")
    if soup.find("h1"):
        problems.append("Body must not contain an H1 (WordPress adds the title)")
    if len(soup.find_all("h2")) < 2:
        problems.append("Needs at least 2 H2 sections")

    site_host = urlparse(cfg.site_url).netloc
    internal = [a["href"] for a in soup.find_all("a", href=True) if urlparse(a["href"]).netloc in ("", site_host)]
    min_links = int(blog.get("min_internal_links", 3))
    if len(internal) < min_links:
        problems.append(f"Only {len(internal)} internal links (need {min_links})")

    words = len(text.split())
    lo, hi = blog.get("word_range", [900, 2500])
    if not lo <= words <= hi:
        problems.append(f"Word count {words} outside {lo}-{hi}")

    title = draft.get("title", "")
    if not 20 <= len(title) <= 65:
        problems.append(f"Title length {len(title)} (want 20-65)")
    meta = draft.get("meta_description", "")
    if not 70 <= len(meta) <= 160:
        problems.append(f"Meta description length {len(meta)} (want 70-160)")
    kw = draft.get("primary_keyword", "")
    if kw and kw.lower() not in (title + " " + text[:600]).lower():
        problems.append(f"Primary keyword '{kw}' not in title or opening")

    for claim in draft.get("claims", []):
        if not claim.get("source"):
            problems.append(f"Claim without a source in facts.md: {claim.get('text', '')[:80]}")
    return problems
