from harness import audit


def page(url, **kw):
    base = dict(url=url, status=200, final_url=url, redirects=0, title="A good page title here",
                meta_description="x" * 100, h1=["H"], canonical=url, robots_meta="", word_count=800,
                internal_links=[], images_missing_alt=0, has_schema=True, in_sitemap=True, error="")
    base.update(kw)
    return base


def test_clean_site_scores_100():
    a, b = "https://e.com/a", "https://e.com/b"
    crawl = {"pages": [page(a, internal_links=[b]), page(b, internal_links=[a], title="Another good page title")], "sitemap_url_count": 2}
    issues = audit.find_issues(crawl)
    assert issues == [] and audit.score(issues, 2) == 100


def test_detects_problems():
    a, b = "https://e.com/a", "https://e.com/b"
    crawl = {"sitemap_url_count": 2, "pages": [
        page(a, meta_description="", h1=[], title="Same", robots_meta="noindex"),
        page(b, title="Same", status=200),
        page("https://e.com/c", status=404),
    ]}
    checks = {i["check"] for i in audit.find_issues(crawl)}
    assert {"missing_meta", "h1_count", "duplicate_title", "noindex_in_sitemap", "status_error", "orphan"} <= checks
    assert audit.score(audit.find_issues(crawl), 3) < 100


def test_run_weekly(cfg):
    a = "https://e.com/a"
    sent = []
    r = audit.run_weekly(cfg, crawl_fn=lambda c: {"pages": [page(a, internal_links=[a])], "sitemap_url_count": 1,
                                                  "robots_txt_found": True},
                         send=lambda *x: sent.append(x), cannibal=[])
    assert r["score"] == 100 and sent
    r2 = audit.run_weekly(cfg, crawl_fn=lambda c: {"pages": [page(a, internal_links=[a])], "sitemap_url_count": 1,
                                                   "robots_txt_found": True}, send=lambda *x: None, cannibal=[])
    assert r2["previous_score"] == 100
