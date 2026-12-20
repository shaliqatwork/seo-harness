from harness import keywords, queue


def r(q, page, impr, pos, clicks=0):
    return {"query": q, "page": page, "impressions": impr, "position": pos, "clicks": clicks}


ROWS = [
    r("sms pricing", "https://e.com/pricing", 2000, 12),
    r("sms price per message", "https://e.com/blog/sms-cost", 1500, 18),
    r("examplehq login", "https://e.com/login", 900, 1, 300),
    r("bulk sms tips", "https://e.com/blog/bulk", 300, 60),
    r("tiny thing", "https://e.com/x", 3, 40),
]


def test_topics_and_scores(cfg):
    m = keywords.build_map(ROWS, cfg)
    names = [t["topic"] for t in m["topics"]]
    assert "pricing" in names and not any(n.startswith("_") for n in names)
    pricing = next(t for t in m["topics"] if t["topic"] == "pricing")
    assert pricing["score"] == 3 * 3 * 3 and pricing["action"] == "refresh"
    assert pricing["target_page"] == "https://e.com/pricing"
    bulk = next(t for t in m["topics"] if "bulk" in t["topic"])
    assert bulk["action"] == "new"
    assert m["cannibalization"][0]["topic"] == "pricing"
    assert all(t["score"] <= 27 for t in m["topics"])


def test_queue_rebuild_keeps_status(cfg):
    m = keywords.build_map(ROWS, cfg)
    items = queue.rebuild(cfg, m)
    assert {i["type"] for i in items} == {"new", "refresh"}
    queue.set_status(cfg, "pricing", "drafted")
    items = queue.rebuild(cfg, m)
    assert next(i for i in items if i["slug"] == "pricing")["status"] == "drafted"
    assert sum(1 for i in items if i["slug"] == "pricing") == 1


def test_next_open_needs_notes(cfg):
    queue.rebuild(cfg, keywords.build_map(ROWS, cfg))
    assert queue.next_open(cfg) is None
    (cfg.root / "content/sources/pricing.md").write_text("notes")
    assert queue.next_open(cfg)["slug"] == "pricing"
