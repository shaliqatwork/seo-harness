"""WordPress REST client (application password auth).

Every write to a live post saves a backup under state/backups/ first.
Nothing in this module publishes unless you call publish() yourself.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import requests

SEO_META_KEYS = {
    "rankmath": ("rank_math_title", "rank_math_description"),
    "yoast": ("_yoast_wpseo_title", "_yoast_wpseo_metadesc"),
}


class WP:
    def __init__(self, cfg, session=None):
        wp = cfg.wordpress or {}
        self.cfg = cfg
        self.base = wp.get("url", "").rstrip("/") + "/wp-json/wp/v2"
        self.seo_plugin = wp.get("seo_plugin", "rankmath")
        self.s = session or requests.Session()
        user, pw = cfg.secret("WP_USER"), cfg.secret("WP_APP_PASSWORD")
        if user and pw:
            self.s.auth = (user, pw)
        self.s.headers["User-Agent"] = "seo-harness/1.0"

    # --- low level --------------------------------------------------------
    def _req(self, method, path, **kw):
        r = self.s.request(method, f"{self.base}{path}", timeout=30, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"WP {method} {path} -> {r.status_code}: {r.text[:300]}")
        return r.json()

    def get_post(self, post_id: int, kind: str = "posts") -> dict:
        return self._req("GET", f"/{kind}/{post_id}", params={"context": "edit"})

    def find_by_url(self, url: str) -> dict | None:
        slug = url.rstrip("/").rsplit("/", 1)[-1]
        for kind in ("posts", "pages"):
            res = self._req("GET", f"/{kind}", params={"slug": slug, "context": "edit"})
            if res:
                res[0]["_kind"] = kind
                return res[0]
        return None

    def backup(self, post: dict) -> Path:
        d = Path(self.cfg.state_dir) / "backups"
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"{post['id']}-{dt.datetime.now():%Y%m%d-%H%M%S}.json"
        p.write_text(json.dumps(post, indent=2))
        return p

    # --- drafts -----------------------------------------------------------
    def create_draft(self, title: str, html: str, slug: str = "", excerpt: str = "", meta: dict | None = None) -> dict:
        body = {"title": title, "content": html, "status": "draft", "slug": slug, "excerpt": excerpt}
        if meta:
            body["meta"] = meta
        return self._req("POST", "/posts", json=body)

    @staticmethod
    def fingerprint(html: str) -> str:
        return hashlib.sha256(html.encode()).hexdigest()[:16]

    def publish(self, post_id: int) -> dict:
        """Publish a draft. Call only after a person approved it."""
        post = self.get_post(post_id)
        if post["status"] == "publish":
            return post
        self.backup(post)
        return self._req("POST", f"/posts/{post_id}", json={"status": "publish"})

    def update_live(self, post_id: int, html: str, approved_fingerprint: str, kind: str = "posts") -> dict:
        """Replace a live post's content with an approved draft body.
        Refuses if the body no longer matches what was approved."""
        if self.fingerprint(html) != approved_fingerprint:
            raise RuntimeError("Draft changed since approval; re-approve before updating the live post.")
        live = self.get_post(post_id, kind)
        self.backup(live)
        return self._req("POST", f"/{kind}/{post_id}", json={"content": html})

    # --- SEO title + meta --------------------------------------------------
    def set_seo_meta(self, post_id: int, title: str, description: str, kind: str = "posts") -> dict:
        """Needs the SEO plugin's meta keys exposed to REST (see README)."""
        post = self.get_post(post_id, kind)
        self.backup(post)
        tkey, dkey = SEO_META_KEYS[self.seo_plugin]
        return self._req("POST", f"/{kind}/{post_id}", json={"meta": {tkey: title, dkey: description}})

    def verify_live_title(self, url: str, title: str) -> bool:
        from bs4 import BeautifulSoup

        r = requests.get(url, timeout=20, headers={"Cache-Control": "no-cache"})
        soup = BeautifulSoup(r.text, "html.parser")
        return bool(soup.title and soup.title.string and title.strip() in soup.title.string)
