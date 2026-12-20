"""Service-account credentials.

Reads GOOGLE_SERVICE_ACCOUNT_JSON (the JSON itself, as stored in a GitHub
secret) or GOOGLE_APPLICATION_CREDENTIALS (a path to the file).
"""
from __future__ import annotations

import json
import os


def credentials(scopes: list[str]):
    from google.oauth2 import service_account

    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    if raw:
        return service_account.Credentials.from_service_account_info(json.loads(raw), scopes=scopes)
    path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if path and os.path.exists(path):
        return service_account.Credentials.from_service_account_file(path, scopes=scopes)
    raise RuntimeError("Set GOOGLE_SERVICE_ACCOUNT_JSON or GOOGLE_APPLICATION_CREDENTIALS")
