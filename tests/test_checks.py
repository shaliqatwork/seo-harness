from harness import checks

GOOD = {
    "title": "SMS pricing explained for small teams",
    "meta_description": "What SMS pricing really costs, how per-message fees work, and how to pick a plan that fits your volume.",
    "primary_keyword": "sms pricing",
    "html": "<p>SMS pricing depends on volume.</p><h2>Fees</h2><p>See <a href='/pricing'>plans</a>.</p>"
            "<h2>Tips</h2><p>Read <a href='https://example.com/blog/x'>this</a>.</p>" + "<p>word </p>" * 60,
    "claims": [{"text": "Plans from $X", "source": "facts.md line 3"}],
}


def test_good_draft_passes(cfg):
    assert checks.run(GOOD, cfg) == []


def test_catches_problems(cfg):
    bad = dict(GOOD, html="<h1>x</h1><script>1</script><p>RivalCo is worse</p>", title="Short",
               claims=[{"text": "made up"}])
    probs = " | ".join(checks.run(bad, cfg))
    for s in ("Forbidden term", "Disallowed HTML", "H1", "internal links", "Title length", "Claim without"):
        assert s in probs
