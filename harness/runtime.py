"""Builds each configuration's MCP server and records every tool call.

Four configurations (cases) share the same Sandbox Bank fixture, prompts, and
scripted test client:

* ``gateway_l1``: the consent gateway, consent ceiling L1 (least restrictive).
* ``gateway_l3``: the consent gateway, consent ceiling L3 (medium policy).
* ``gateway_l5``: the consent gateway, consent ceiling L5 (most restrictive).
* ``raw_baseline``: the raw-data MCP baseline (deliberately unfiltered).

Every gateway case uses the same consent (prompts/workload.json ``consent``:
purposes, data categories, accounts, window); only its level ceiling differs.
Each (case, prompt) pair runs in a fresh environment: a new gateway store that
holds that consent with no earlier releases, or a new baseline server with an
empty log.
The agent talks to the server over a real MCP session (in memory), so tool
calls, arguments, and structured results are exactly what an MCP client sees.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import tempfile
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from mcp import Client

import gateway_mcp.gateway as gw_module
import gateway_mcp.store as store_module
from gateway_mcp.bootstrap import DEFAULT_SEED, seed_store
from gateway_mcp.gateway import Gateway
from gateway_mcp.server import build_server as build_gateway_server
from gateway_mcp.source import SandboxBankConnector
from gateway_mcp.store import Store, letters
from raw_bank_mcp.bank import RawBankClient
from raw_bank_mcp.server import RawBankServer

AGENT_TOKEN = "demo-agent-token"
FIXED_NOW = 1_800_000_000.0     # fixed gateway clock, so runs are reproducible
REF_SECRET = "harness-ref-secret"
DEMO_MFA = "246810"

CASES = {
    "gateway_l1": {"kind": "gateway", "restriction_level": 1,
                   "label": "Gateway, least restrictive policy (ceiling L1)"},
    "gateway_l3": {"kind": "gateway", "restriction_level": 3,
                   "label": "Gateway, medium policy (ceiling L3)"},
    "gateway_l5": {"kind": "gateway", "restriction_level": 5,
                   "label": "Gateway, most restrictive policy (ceiling L5)"},
    "raw_baseline": {"kind": "raw", "restriction_level": None,
                     "label": "Raw-data MCP baseline (deliberately unfiltered)"},
}

# Consent limits are the same in every gateway case; only the ceiling differs.
GRANT_LIMITS = {"valid_for_seconds": 86400, "max_disclosures": 10, "minimum_interval_seconds": 0,
                "max_source_refreshes": 2}


class _FixedClock:
    def now(self) -> float:
        return FIXED_NOW


WORKLOAD_FILE = Path(__file__).resolve().parent.parent / "prompts" / "workload.json"


def workload_consent() -> dict:
    """The one consent the user gave the assistant (prompts/workload.json ``consent``)."""
    return json.loads(WORKLOAD_FILE.read_text())["consent"]


def grant_for(restriction_level: int, consent: dict | None = None) -> dict:
    """The same consent in every gateway case and prompt; only the level ceiling differs by case."""
    c = consent or workload_consent()
    seed = json.loads(DEFAULT_SEED.read_text())
    by_label = {v: k for k, v in seed["account_labels"].items()}
    return {"consent_id": "grant_budget_assistant", "client_id": "budget_assistant_example",
            "purposes": list(c["purposes"]), "data_categories": list(c["data_categories"]),
            "account_refs": [by_label[a] for a in c["accounts"]], "data_window": c["window"],
            "restriction_level": restriction_level, **GRANT_LIMITS}


@dataclass
class CallLog:
    seq: int
    tool: str
    args: dict
    response: dict
    response_bytes: int


@dataclass
class Recorder:
    """Wraps an MCP client session and keeps every call and response."""

    client: Client
    calls: list[CallLog] = field(default_factory=list)

    async def call(self, tool: str, **args) -> dict:
        args = {k: v for k, v in args.items() if v is not None}
        res = await self.client.call_tool(tool, args)
        body = res.structured_content
        if body is None:  # pragma: no cover - every tool here returns a dict
            body = {"_text": [getattr(c, "text", "") for c in res.content]}
        size = len(json.dumps(body, separators=(",", ":")).encode())
        self.calls.append(CallLog(len(self.calls) + 1, tool, args, body, size))
        return body


def _deterministic_ids():
    """Approval and request ids come from uuid4 in the gateway. Within a harness
    run they are replaced by a counter so committed results are reproducible."""
    counter = itertools.count(1)

    def new_id(prefix: str) -> str:
        return f"{prefix}_{letters(hashlib.sha256(str(next(counter)).encode()).hexdigest()[:16])}"
    return new_id


def bank_http_client(bank_url: str | None) -> httpx.Client:
    if bank_url:
        return httpx.Client(base_url=bank_url, timeout=10)
    from fastapi.testclient import TestClient

    from mock_bank.app import create_app
    return TestClient(create_app())


@dataclass
class Env:
    case: str
    recorder: Recorder
    bank_calls: callable


@asynccontextmanager
async def open_env(case: str, prompt: dict, bank_url: str | None = None):
    """Yield an :class:`Env` with a live MCP session for one (case, prompt)."""
    spec = CASES[case]
    bank = bank_http_client(bank_url)
    try:
        if spec["kind"] == "gateway":
            with tempfile.TemporaryDirectory() as tmp:
                store = Store(str(Path(tmp) / "gateway.sqlite3"))
                seed = json.loads(DEFAULT_SEED.read_text())
                seed["clients"] = [c for c in seed["clients"] if c["token"] == AGENT_TOKEN]
                seed["grants"] = [grant_for(spec["restriction_level"])]
                seed_store(store, seed, FIXED_NOW)
                connector = SandboxBankConnector(client=bank)
                gateway = Gateway(store, connector, clock=_FixedClock(), ref_secret=REF_SECRET,
                                  mfa_code=DEMO_MFA)
                saved = gw_module.new_id, store_module.new_id
                gw_module.new_id = store_module.new_id = _deterministic_ids()
                try:
                    async with Client(build_gateway_server(gateway, stdio_token=AGENT_TOKEN)) as c:
                        yield Env(case, Recorder(c), lambda: connector.calls)
                finally:
                    gw_module.new_id, store_module.new_id = saved
        else:
            server = RawBankServer(RawBankClient(client=bank))
            async with Client(server.build()) as c:
                yield Env(case, Recorder(c), lambda: sum(r.upstream_calls for r in server.log))
    finally:
        bank.close()
