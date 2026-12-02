"""Shared fixtures.

By default the API tests run in-process against the FastAPI app. To run the
same tests against a live server instead, start it and set SANDBOX_BANK_URL:

    uvicorn mock_bank.app:app --port 8100
    SANDBOX_BANK_URL=http://127.0.0.1:8100 pytest tests/test_mock_bank_api.py
"""

import json
import os
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from mock_bank.app import DEFAULT_TOKEN, create_app

ROOT = Path(__file__).resolve().parent.parent
TOKEN = os.environ.get("SANDBOX_BANK_TOKEN", DEFAULT_TOKEN)


@pytest.fixture(scope="session")
def source():
    return json.loads((ROOT / "fixture" / "sandbox_bank.json").read_text())


@pytest.fixture(scope="session")
def truth():
    return json.loads((ROOT / "fixture" / "ground_truth.json").read_text())


@pytest.fixture(scope="session")
def raw_client():
    """Client with no credentials."""
    url = os.environ.get("SANDBOX_BANK_URL")
    if url:
        with httpx.Client(base_url=url, timeout=10) as c:
            yield c
    else:
        with TestClient(create_app()) as c:
            yield c


@pytest.fixture(scope="session")
def auth():
    return {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture(scope="session")
def api(raw_client, auth):
    """GET helper that sends the bearer token and prefixes /fdx/v6."""
    def get(path, **params):
        return raw_client.get(f"/fdx/v6{path}", params=params or None, headers=auth)
    return get
