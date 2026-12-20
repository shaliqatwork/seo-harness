import datetime as dt

from harness import gsc


def rows():
    return [
        {"query": "examplehq login", "clicks": 50, "impressions": 100, "ctr": .5, "position": 1.0},
        {"query": "sms pricing", "clicks": 2, "impressions": 1000, "ctr": .002, "position": 15.0},
        {"query": "bulk sms", "clicks": 0, "impressions": 1000, "ctr": 0, "position": 25.0},
    ]


def test_split_brand():
    s = gsc.split_brand(rows(), ["examplehq"])
    assert s["brand"]["clicks"] == 50
    assert s["non_brand"]["clicks"] == 2
    assert s["non_brand"]["impressions"] == 2000
    assert s["non_brand"]["position"] == 20.0


def test_no_brand_terms_means_all_non_brand():
    s = gsc.split_brand(rows(), [])
    assert s["brand"]["clicks"] == 0 and s["non_brand"]["clicks"] == 52


def test_date_range_lag():
    assert gsc.date_range(7, today=dt.date(2027, 1, 10)) == ("2027-01-01", "2027-01-07")


class FakeSvc:
    def __init__(self, pages): self.pages, self.calls = pages, 0
    def searchanalytics(self): return self
    def query(self, siteUrl, body): self.body = body; return self
    def execute(self):
        out = {"rows": self.pages[self.calls]} if self.calls < len(self.pages) else {}
        self.calls += 1
        return out


def test_query_paginates():
    r = {"keys": ["q"], "clicks": 1, "impressions": 2, "ctr": .5, "position": 3}
    svc = FakeSvc([[r, r], [r]])
    out = gsc.query(svc, "p", "a", "b", ["query"], row_limit=2)
    assert len(out) == 3 and svc.calls == 2
