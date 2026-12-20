"""Blog draft pipeline: queue item -> write -> review -> checks -> WordPress draft.

Writing and reviewing run through the Claude Code CLI (`claude -p`), which
uses your claude.ai login (CLAUDE_CODE_OAUTH_TOKEN in GitHub Actions), so no
API key is needed. It never publishes.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from . import checks, mailer, queue

DRAFT_SCHEMA = """Return ONLY a JSON object with these keys:
{"title": str, "meta_description": str, "slug": str, "primary_keyword": str,
 "html": str (body only: <h2>, <h3>, <p>, <ul>, <ol>, <li>, <a>, <strong>, <em>, <table>; no <h1>),
 "claims": [{"text": str, "source": str (the facts.md line it comes from)}],
 "social": {"linkedin": str, "x": str}}"""


def _read(p: Path) -> str:
    return p.read_text() if p.exists() else ""


def claude(prompt: str, runner=subprocess.run, timeout: int = 900) -> str:
    res = runner(["claude", "-p", "--output-format", "text"], input=prompt,
                 capture_output=True, text=True, timeout=timeout)
    if res.returncode != 0:
        raise RuntimeError(f"claude CLI failed: {res.stderr[:500]}")
    return res.stdout


def parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("No JSON object in model output")
    return json.loads(m.group(0))


def build_prompt(cfg, item: dict, live_html: str = "") -> str:
    root, content = Path(cfg.root), Path(cfg.content_dir)
    parts = [
        _read(root / "prompts" / "blog_writer.md"),
        f"## Site\n{cfg.site_name} — {cfg.site_url}",
        f"## Assignment\n{json.dumps(item, indent=2)}",
        f"## Facts you may state (facts.md)\n{_read(content / 'facts.md')}",
        f"## Required compliance wording (compliance.md)\n{_read(content / 'compliance.md')}",
        f"## Research notes\n{_read(root / item['sources'])}",
        f"## Forbidden terms\n{', '.join((cfg.blog or {}).get('forbidden_terms', [])) or 'none'}",
    ]
    if live_html:
        parts.append(f"## Current live post (refresh it, keep what ranks)\n{live_html}")
    parts.append(DRAFT_SCHEMA)
    return "\n\n".join(parts)


def review_prompt(cfg, draft: dict, problems: list[str]) -> str:
    return "\n\n".join([
        _read(Path(cfg.root) / "prompts" / "blog_reviewer.md"),
        f"## Automated check failures to fix\n" + ("\n".join(f"- {p}" for p in problems) or "none"),
        f"## Facts allowed\n{_read(Path(cfg.content_dir) / 'facts.md')}",
        f"## Draft\n{json.dumps(draft, indent=2)}",
        "Return the corrected draft as the same JSON object, nothing else.",
    ])


def run(cfg, wp=None, llm=claude, send=mailer.send, max_fix_rounds: int = 2) -> dict | None:
    from .wordpress import WP

    item = queue.next_open(cfg)
    if not item:
        print("No open queue item with research notes. Add content/sources/<slug>.md.")
        return None
    wp = wp or WP(cfg)

    live, live_html = None, ""
    if item["type"] == "refresh" and item.get("target_page"):
        live = wp.find_by_url(item["target_page"])
        live_html = live["content"]["raw"] if live else ""

    draft = parse_json(llm(build_prompt(cfg, item, live_html)))
    draft.setdefault("primary_keyword", item["primary_keyword"])
    problems = checks.run(draft, cfg)
    # Always one reviewer pass, then extra passes only while checks fail.
    for _ in range(max_fix_rounds):
        draft = parse_json(llm(review_prompt(cfg, draft, problems)))
        draft.setdefault("primary_keyword", item["primary_keyword"])
        problems = checks.run(draft, cfg)
        if not problems:
            break

    meta = {"harness_slug": item["slug"]}
    if live:
        meta["harness_refresh_of"] = str(live["id"])
    post = wp.create_draft(draft["title"], draft["html"], slug=draft.get("slug", item["slug"]),
                           excerpt=draft.get("meta_description", ""), meta=None)
    fp = wp.fingerprint(draft["html"])
    out_dir = Path(cfg.state_dir) / "drafts"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{item['slug']}.json").write_text(json.dumps(
        {"item": item, "draft": draft, "post_id": post["id"], "fingerprint": fp,
         "refresh_of": live["id"] if live else None, "refresh_kind": live.get("_kind") if live else None,
         "problems": problems, **meta}, indent=2))
    queue.set_status(cfg, item["slug"], "drafted", post_id=post["id"], open_problems=problems)

    wp_admin = (cfg.wordpress or {}).get("url", "").rstrip("/")
    link = f"{wp_admin}/wp-admin/post.php?post={post['id']}&action=edit"
    warn = "".join(f"<li>{p}</li>" for p in problems)
    html = (f"<h3>New draft ready for review</h3><p><b>{draft['title']}</b> ({item['type']})</p>"
            f"<p><a href='{link}'>Open in WordPress</a></p>"
            + (f"<p style='color:#b00'>Still failing checks:</p><ul>{warn}</ul>" if problems else "<p>All checks passed.</p>")
            + f"<h4>Social copy</h4><pre>{json.dumps(draft.get('social', {}), indent=2)}</pre>"
            + "<p>Approve with: <code>python -m harness approve " + item["slug"] + "</code></p>")
    send(cfg.report_to, f"Draft for review: {draft['title']}", html)
    return {"item": item, "post_id": post["id"], "problems": problems}


def approve(cfg, slug: str, wp=None, tracker_mod=None) -> dict:
    """Run by a person after reading the draft. New post -> publish the draft.
    Refresh -> copy the approved body onto the live post and start tracking."""
    from . import tracker
    from .wordpress import WP

    wp, tracker_mod = wp or WP(cfg), tracker_mod or tracker
    rec = json.loads((Path(cfg.state_dir) / "drafts" / f"{slug}.json").read_text())
    current = wp.get_post(rec["post_id"])["content"]["raw"]
    if rec["refresh_of"]:
        live = wp.get_post(rec["refresh_of"], rec.get("refresh_kind") or "posts")
        tracker_mod.record_before(cfg, live["link"], slug)
        wp.update_live(rec["refresh_of"], current, wp.fingerprint(current), rec.get("refresh_kind") or "posts")
        result = {"updated": rec["refresh_of"]}
    else:
        post = wp.publish(rec["post_id"])
        tracker_mod.record_before(cfg, post.get("link", ""), slug)
        result = {"published": rec["post_id"]}
    queue.set_status(cfg, slug, "published")
    return result
