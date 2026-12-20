import json

from harness import blog, queue
from tests.test_checks import GOOD


class FakeWP:
    def __init__(self):
        self.posts, self.published, self.updated = {}, [], []
    def find_by_url(self, url):
        return {"id": 7, "_kind": "posts", "content": {"raw": "<p>old</p>"}, "link": url}
    def create_draft(self, title, html, slug="", excerpt="", meta=None):
        self.posts[99] = {"id": 99, "status": "draft", "content": {"raw": html}, "link": "https://e.com/new"}
        return {"id": 99}
    def fingerprint(self, html):
        from harness.wordpress import WP
        return WP.fingerprint(html)
    def get_post(self, pid, kind="posts"):
        return self.posts.get(pid, {"id": pid, "link": "https://e.com/live", "content": {"raw": "old"}})
    def publish(self, pid):
        self.published.append(pid); return self.posts[pid]
    def update_live(self, pid, html, fp, kind="posts"):
        self.updated.append(pid)


def setup_queue(cfg, typ):
    queue.save(cfg, [{"slug": "sms-pricing", "topic": "pricing", "type": typ, "score": 27,
                      "primary_keyword": "sms pricing", "secondary_keywords": [],
                      "target_page": "https://e.com/pricing", "status": "open",
                      "sources": "content/sources/sms-pricing.md"}])
    (cfg.root / "content/sources/sms-pricing.md").write_text("notes")


def test_pipeline_drafts_never_publishes(cfg):
    setup_queue(cfg, "refresh")
    wp, prompts, sent = FakeWP(), [], []
    llm = lambda p: (prompts.append(p), json.dumps(GOOD))[1]
    res = blog.run(cfg, wp=wp, llm=llm, send=lambda *a: sent.append(a))
    assert res["post_id"] == 99 and res["problems"] == []
    assert wp.published == [] and wp.updated == []
    assert "<p>old</p>" in prompts[0]          # refresh sees the live post
    assert len(prompts) == 2                   # writer + one reviewer pass
    assert queue.load(cfg)[0]["status"] == "drafted" and sent


def test_approve_refresh_updates_live_and_tracks(cfg):
    setup_queue(cfg, "refresh")
    wp, tracked = FakeWP(), []
    blog.run(cfg, wp=wp, llm=lambda p: json.dumps(GOOD), send=lambda *a: None)

    class T:
        @staticmethod
        def record_before(c, url, slug): tracked.append((url, slug))

    assert blog.approve(cfg, "sms-pricing", wp=wp, tracker_mod=T) == {"updated": 7}
    assert wp.updated == [7] and tracked and queue.load(cfg)[0]["status"] == "published"


def test_approve_new_publishes(cfg):
    setup_queue(cfg, "new")
    wp = FakeWP()
    wp.find_by_url = lambda u: None
    blog.run(cfg, wp=wp, llm=lambda p: json.dumps(GOOD), send=lambda *a: None)
    T = type("T", (), {"record_before": staticmethod(lambda *a: None)})
    assert blog.approve(cfg, "sms-pricing", wp=wp, tracker_mod=T) == {"published": 99}


def test_no_item(cfg):
    assert blog.run(cfg, wp=FakeWP(), llm=lambda p: "", send=lambda *a: None) is None


def test_parse_json_tolerates_prose():
    assert blog.parse_json('Here you go:\n{"a": 1}\nThanks') == {"a": 1}
