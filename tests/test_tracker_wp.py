import datetime as dt

import pytest

from harness import tracker
from harness.wordpress import WP


def test_tracker_before_after(cfg):
    m = lambda c, url, s, e: {"clicks": 5, "impressions": 100, "position": 20.0, "window": [s.isoformat(), e.isoformat()]}
    tracker.record_before(cfg, "https://e.com/a", "a", today=dt.date(2027, 1, 1), metrics_fn=m)
    assert tracker.check_due(cfg, today=dt.date(2027, 1, 20), metrics_fn=m) == []
    done = tracker.check_due(cfg, today=dt.date(2027, 2, 1), metrics_fn=m)
    assert len(done) == 1 and done[0]["after"]["window"] == ["2027-01-02", "2027-01-29"]


class Sess:
    def __init__(self): self.calls, self.headers, self.auth = [], {}, None
    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        R = type("R", (), {})
        r = R(); r.status_code = 200
        r.json = lambda: {"id": 5, "status": "publish", "content": {"raw": "live"}, "link": "x"}
        r.text = ""
        return r


def test_update_live_refuses_changed_draft(cfg):
    wp = WP(cfg, session=Sess())
    with pytest.raises(RuntimeError):
        wp.update_live(5, "<p>new</p>", "wrongfingerprint")


def test_update_live_backs_up_first(cfg):
    s = Sess()
    wp = WP(cfg, session=s)
    wp.update_live(5, "<p>new</p>", WP.fingerprint("<p>new</p>"))
    assert [c[0] for c in s.calls] == ["GET", "POST"]
    assert list((cfg.state_dir / "backups").iterdir())


def test_create_draft_is_draft(cfg):
    s = Sess()
    WP(cfg, session=s).create_draft("T", "<p>x</p>")
    assert s.calls[0][2]["json"]["status"] == "draft"
