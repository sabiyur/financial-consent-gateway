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


# ---------------------------------------------------------------------------
# Consent gateway fixtures
# ---------------------------------------------------------------------------

from decimal import Decimal  # noqa: E402

from gateway_mcp.bootstrap import DEFAULT_SEED, build_grant, open_store  # noqa: E402
from gateway_mcp.gateway import Gateway  # noqa: E402
from gateway_mcp.source import SandboxBankConnector  # noqa: E402

T0 = 1_800_000_000.0  # fixed test time
AGENT = "demo-agent-token"
OTHER_AGENT = "demo-other-agent-token"
MFA = "246810"


class FakeClock:
    def __init__(self, t: float = T0):
        self.t = t

    def now(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


class GatewayEnv:
    """A gateway over an in-process Sandbox Bank with a temp store."""

    def __init__(self, tmp_path):
        self.clock = FakeClock()
        self.store = open_store(tmp_path / "gateway.sqlite3", now=T0)
        self.bank = TestClient(create_app())
        self.connector = SandboxBankConnector(client=self.bank)
        self.gw = Gateway(self.store, self.connector, clock=self.clock, ref_secret="test-secret", mfa_code=MFA)
        self.agent = self.gw.authenticate(AGENT)
        self.other = self.gw.authenticate(OTHER_AGENT)
        self.seed = json.loads(DEFAULT_SEED.read_text())

    def call(self, operation, ctx=None, **args):
        return self.gw.call(ctx or self.agent, operation, args)

    def add_grant(self, **spec):
        """Add a grant for the demo agent (fields as in the seed file)."""
        spec.setdefault("client_id", "budget_assistant_example")
        spec.setdefault("data_categories", ["transactions"])
        spec.setdefault("minimum_interval_seconds", 0)
        spec.setdefault("max_disclosures", 10)
        rec = build_grant(spec, "sbx-user-01", self.seed["account_labels"])
        self.store.put_grant(rec, self.clock.now())
        return rec["consent_id"]


@pytest.fixture
def env(tmp_path):
    e = GatewayEnv(tmp_path)
    yield e
    e.bank.close()


def expected_spending(source, truth, accounts, start, end_exclusive, currency=None):
    """Spending computed independently from ground-truth labels."""
    total = Decimal(0)
    labels = truth["labels"]
    for t in source["transactions"]:
        day = t["transactionTimestamp"][:10]
        if t["accountId"] not in accounts or not (start <= day < end_exclusive) or t["status"] != "POSTED":
            continue
        kind = labels[t["transactionId"]]["kind"]
        if kind in ("expense", "fee"):
            total += Decimal(t["amount"])
        elif kind == "refund":
            total -= Decimal(t["amount"])
    return total
