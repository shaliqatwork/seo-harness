import pytest
import yaml

from harness import config


@pytest.fixture
def cfg(tmp_path):
    data = {
        "site_url": "https://example.com",
        "site_name": "Example",
        "brand_terms": ["examplehq"],
        "gsc_property": "sc-domain:example.com",
        "goals": {"start": "2027-01-01", "end": "2027-03-31",
                  "organic_users_baseline": 260, "organic_users_target": 572},
        "report_to": ["me@example.com"],
        "alert_to": ["me@example.com"],
        "wordpress": {"url": "https://blog.example.com"},
        "blog": {"forbidden_terms": ["RivalCo"], "min_internal_links": 2, "word_range": [50, 5000],
                 "new_per_month": 2, "refresh_per_month": 1},
        "keywords": {"min_impressions": 10,
                     "topics": {"pricing": {"patterns": ["price", "pricing"], "value": 3}}},
    }
    p = tmp_path / "config.yaml"
    p.write_text(yaml.safe_dump(data))
    (tmp_path / "content" / "sources").mkdir(parents=True)
    (tmp_path / "prompts").mkdir()
    return config.load(p)
