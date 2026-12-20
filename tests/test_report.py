import datetime as dt

from harness import report


def window():
    m = {"clicks": 10, "impressions": 1000, "ctr": .01, "position": 20.0}
    return {"start": "a", "end": "b", "total": m, "brand": m, "non_brand": m,
            "top_queries": [{"query": "q", "clicks": 1, "impressions": 2, "position": 3.0}],
            "top_pages": [{"page": "/p", "clicks": 1, "impressions": 2, "position": 3.0}]}


def test_scorecard_pace(cfg):
    sc = report.scorecard(cfg, {"organic_users": 300}, today=dt.date(2027, 2, 15))
    row = sc["rows"][0]
    assert row["status"] == "behind" and 400 < row["expected"] < 430


def test_scorecard_no_data(cfg):
    assert report.scorecard(cfg, {"skipped": True})["rows"][0]["status"] == "no data"


def test_run_daily_writes_state_and_sends(cfg):
    sent = []

    class G:
        @staticmethod
        def pull_window(c, d): return window()

    class A:
        @staticmethod
        def pull(c): raise RuntimeError("boom")

    rep = report.run_daily(cfg, G, A, lambda to, s, h: sent.append((to, s, h)))
    assert sent and "GA4 failed" in sent[0][2]
    assert (cfg.state_dir / "last_daily.json").exists()
    rep2 = report.run_daily(cfg, G, A, lambda *a: None)
    assert rep2["changes"]["clicks"] == "+0%"


def test_pct_change():
    assert report.pct_change(15, 10) == "+50%" and report.pct_change(5, 0) == "–"
