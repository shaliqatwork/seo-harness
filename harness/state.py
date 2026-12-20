"""Tiny JSON store under state/. In GitHub Actions the workflow commits it back."""
from __future__ import annotations

import json
from pathlib import Path


def read(cfg, name: str, default=None):
    p = Path(cfg.state_dir) / name
    if not p.exists():
        return default
    return json.loads(p.read_text())


def write(cfg, name: str, data) -> Path:
    p = Path(cfg.state_dir) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, sort_keys=True, default=str))
    return p
