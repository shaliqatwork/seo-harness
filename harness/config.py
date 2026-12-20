"""Load settings from config.yaml plus secrets from the environment.

Nothing site-specific lives in code: every name, URL, brand term and
recipient comes from config.yaml (see config.example.yaml).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    site_url: str
    site_name: str = "My site"
    timezone: str = "America/New_York"
    brand_terms: list[str] = field(default_factory=list)
    gsc_property: str = ""
    ga4_property_id: str = ""
    ga4_hostnames: list[str] = field(default_factory=list)
    signup_event: str = "sign_up"
    goals: dict = field(default_factory=dict)
    report_to: list[str] = field(default_factory=list)
    alert_to: list[str] = field(default_factory=list)
    crawl: dict = field(default_factory=dict)
    wordpress: dict = field(default_factory=dict)
    blog: dict = field(default_factory=dict)
    keywords: dict = field(default_factory=dict)
    root: Path = ROOT

    # --- paths -----------------------------------------------------------
    @property
    def state_dir(self) -> Path:
        p = self.root / "state"
        p.mkdir(exist_ok=True)
        return p

    @property
    def content_dir(self) -> Path:
        return self.root / "content"

    # --- secrets (never in config.yaml) ----------------------------------
    @staticmethod
    def secret(name: str, default: str | None = None) -> str | None:
        return os.environ.get(name, default)


def load(path: str | Path | None = None) -> Config:
    path = Path(path or os.environ.get("HARNESS_CONFIG", ROOT / "config.yaml"))
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Copy config.example.yaml to config.yaml and fill it in."
        )
    data = yaml.safe_load(path.read_text()) or {}
    if not data.get("site_url"):
        raise ValueError("config: site_url is required")
    data["site_url"] = data["site_url"].rstrip("/")
    known = set(Config.__dataclass_fields__) - {"root"}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"config: unknown keys {sorted(unknown)}")
    cfg = Config(**data)
    cfg.root = path.resolve().parent
    return cfg
