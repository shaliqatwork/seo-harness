import pytest
import yaml

from harness import config


def test_loads_and_strips_slash(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump({"site_url": "https://x.com/"}))
    assert config.load(p).site_url == "https://x.com"


def test_rejects_unknown_keys(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump({"site_url": "https://x.com", "typo": 1}))
    with pytest.raises(ValueError):
        config.load(p)


def test_requires_site_url(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("site_name: x\n")
    with pytest.raises(ValueError):
        config.load(p)
