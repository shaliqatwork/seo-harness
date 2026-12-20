"""Polite same-host crawler: robots.txt, sitemaps, redirects, on-page data."""
from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import asdict, dataclass, field
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

UA = "seo-harness/1.0 (+self-audit)"


@dataclass
class Page:
    url: str
    status: int = 0
    final_url: str = ""
    redirects: int = 0
    title: str = ""
    meta_description: str = ""
    h1: list[str] = field(default_factory=list)
    canonical: str = ""
    robots_meta: str = ""
    word_count: int = 0
    internal_links: list[str] = field(default_factory=list)
    images_missing_alt: int = 0
    has_schema: bool = False
    in_sitemap: bool = False
    error: str = ""


def normalize(url: str) -> str:
    url, _ = urldefrag(url)
    p = urlparse(url)
    path = p.path or "/"
    return f"{p.scheme}://{p.netloc.lower()}{path}" + (f"?{p.query}" if p.query else "")


def parse_html(page: Page, html: str, allowed_hosts: set[str]) -> None:
    soup = BeautifulSoup(html, "html.parser")
    page.title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    md = soup.find("meta", attrs={"name": "description"})
    page.meta_description = (md.get("content") or "").strip() if md else ""
    page.h1 = [h.get_text(" ", strip=True) for h in soup.find_all("h1")]
    can = soup.find("link", rel=lambda v: v and "canonical" in v)
    page.canonical = can.get("href", "") if can else ""
    rm = soup.find("meta", attrs={"name": "robots"})
    page.robots_meta = (rm.get("content") or "").lower() if rm else ""
    page.has_schema = bool(soup.find("script", type="application/ld+json"))
    page.images_missing_alt = sum(1 for i in soup.find_all("img") if not i.get("alt"))
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    page.word_count = len(soup.get_text(" ", strip=True).split())
    links = set()
    for a in soup.find_all("a", href=True):
        href = normalize(urljoin(page.final_url or page.url, a["href"]))
        if urlparse(href).scheme in ("http", "https") and urlparse(href).netloc.lower() in allowed_hosts:
            links.add(href)
    page.internal_links = sorted(links)


def sitemap_urls(session, url: str, depth: int = 0) -> set[str]:
    if depth > 3:
        return set()
    try:
        r = session.get(url, timeout=20)
        if r.status_code != 200:
            return set()
        root = ET.fromstring(r.content)
    except Exception:
        return set()
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    out = set()
    for loc in root.findall(".//s:sitemap/s:loc", ns):
        out |= sitemap_urls(session, loc.text.strip(), depth + 1)
    for loc in root.findall(".//s:url/s:loc", ns):
        out.add(normalize(loc.text.strip()))
    return out


def crawl(cfg, session=None) -> dict:
    opts = cfg.crawl or {}
    max_pages = int(opts.get("max_pages", 300))
    delay = float(opts.get("delay_seconds", 0.5))
    start_urls = [cfg.site_url] + list(opts.get("extra_start_urls", []))
    hosts = {urlparse(u).netloc.lower() for u in start_urls} | {h.lower() for h in opts.get("extra_hosts", [])}

    session = session or requests.Session()
    session.headers["User-Agent"] = UA

    robots = RobotFileParser()
    robots_url = urljoin(cfg.site_url + "/", "/robots.txt")
    robots_txt, sitemaps = "", []
    try:
        r = session.get(robots_url, timeout=20)
        robots_txt = r.text if r.status_code == 200 else ""
    except Exception:
        pass
    robots.parse(robots_txt.splitlines())
    sitemaps = [l.split(":", 1)[1].strip() for l in robots_txt.splitlines() if l.lower().startswith("sitemap:")]
    if not sitemaps:
        sitemaps = [urljoin(cfg.site_url + "/", "/sitemap.xml")]
    in_sitemap = set()
    for sm in sitemaps:
        in_sitemap |= sitemap_urls(session, sm)

    queue = deque(normalize(u) for u in start_urls)
    queue.extend(sorted(u for u in in_sitemap if urlparse(u).netloc.lower() in hosts))
    seen, pages = set(), []
    while queue and len(pages) < max_pages:
        url = queue.popleft()
        if url in seen:
            continue
        seen.add(url)
        page = Page(url=url, in_sitemap=url in in_sitemap)
        if robots_txt and not robots.can_fetch(UA, url):
            page.error = "blocked by robots.txt"
            pages.append(page)
            continue
        try:
            r = session.get(url, timeout=20, allow_redirects=True)
            page.status, page.final_url, page.redirects = r.status_code, normalize(r.url), len(r.history)
            if r.status_code == 200 and "html" in r.headers.get("content-type", ""):
                parse_html(page, r.text, hosts)
                for link in page.internal_links:
                    if link not in seen:
                        queue.append(link)
        except Exception as e:
            page.error = str(e)[:200]
        pages.append(page)
        time.sleep(delay)
    return {
        "robots_txt_found": bool(robots_txt),
        "sitemaps": sitemaps,
        "sitemap_url_count": len(in_sitemap),
        "pages": [asdict(p) for p in pages],
    }
