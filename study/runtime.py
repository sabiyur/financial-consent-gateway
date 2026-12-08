"""The four access conditions of the study and a live MCP session for one run (FICTIONAL data).

Conditions (docs/study/access-conditions.md has the exact rules):

* ``raw``: the raw-data MCP baseline (FDX endpoints, unfiltered).
* ``gateway_diagnostic``: the gateway's task-shaped tools with no restrictive policy: L1 ceiling,
  every purpose, no inference control and no small-group suppression.
* ``gateway_medium``: the gateway with the study consent at ceiling L3.
* ``gateway_strict``: the gateway with the study consent at ceiling L5.

Each (profile, condition, prompt, repeat) runs in a fresh environment: a mock bank serving that
profile, and a new gateway store or baseline server.
"""

from __future__ import annotations

import json
import tempfile
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from mcp import Client

import gateway_mcp.gateway as gw_module
import gateway_mcp.store as store_module
from gateway_mcp.bootstrap import seed_store
from gateway_mcp.gateway import Gateway
from gateway_mcp.policy import PURPOSES
from gateway_mcp.server import build_server as build_gateway_server
from gateway_mcp.source import SandboxBankConnector
from gateway_mcp.store import Store
from harness.runtime import AGENT_TOKEN, DEMO_MFA, FIXED_NOW, REF_SECRET, Recorder, _deterministic_ids, _FixedClock
from raw_bank_mcp.bank import RawBankClient
from raw_bank_mcp.server import RawBankServer

from .profiles import ProfileData

CONDITIONS = {
    "raw": {"kind": "raw", "label": "Direct bank access (raw-data MCP baseline)"},
    "gateway_diagnostic": {"kind": "gateway", "restriction_level": 1, "enforce_policy": False,
                           "label": "Gateway tools, no restrictive policy (diagnostic)"},
    "gateway_medium": {"kind": "gateway", "restriction_level": 3, "enforce_policy": True,
                       "label": "Gateway, medium policy (ceiling L3)"},
    "gateway_strict": {"kind": "gateway", "restriction_level": 5, "enforce_policy": True,
                       "label": "Gateway, strict policy (ceiling L5)"},
}

# Query limits are a fixed test setting, not part of what the study compares: every condition gets
# the same generous limits, so no run stops because of a release allowance, a source-refresh
# allowance, or a minimum interval. Each run has a fresh gateway store, so the counts start at zero
# in every run. Override with ``python -m study --max-releases N --max-source-loads N``; the values
# used are recorded in metadata.json. A run that still hits a limit gets the outcome "limit_reached".
STUDY_LIMITS = {"valid_for_seconds": 86400, "max_disclosures": 1000, "minimum_interval_seconds": 0,
                "max_source_refreshes": 1000}
DIAGNOSTIC_LIMITS = STUDY_LIMITS
LIMIT_REASONS = ("disclosure_allowance_exhausted", "rate_limited", "source_refresh_allowance_exhausted")


def set_limits(max_releases: int | None = None, max_source_loads: int | None = None) -> dict:
    if max_releases is not None:
        STUDY_LIMITS["max_disclosures"] = max_releases
    if max_source_loads is not None:
        STUDY_LIMITS["max_source_refreshes"] = max_source_loads
    return dict(STUDY_LIMITS)


def grant_for(condition: str, p: ProfileData, consent: dict) -> dict:
    spec = CONDITIONS[condition]
    diagnostic = not spec["enforce_policy"]
    return {"consent_id": "grant_study_assistant", "client_id": "budget_assistant_example",
            "purposes": sorted(PURPOSES) if diagnostic else list(consent["purposes"]),
            "data_categories": list(consent["data_categories"]),
            "account_refs": sorted(p.meta["account_labels"]), "data_window": consent["window"],
            "restriction_level": spec["restriction_level"], **(DIAGNOSTIC_LIMITS if diagnostic else STUDY_LIMITS)}


def bank_client(p: ProfileData):
    from fastapi.testclient import TestClient

    from mock_bank.app import create_app
    return TestClient(create_app(fixture_path=str(p.source_path)))


@dataclass
class Env:
    condition: str
    recorder: Recorder
    bank_calls: callable


@asynccontextmanager
async def open_env(condition: str, p: ProfileData, consent: dict, lazy: bool = False):
    spec = CONDITIONS[condition]
    bank = bank_client(p)
    try:
        if spec["kind"] == "gateway":
            with tempfile.TemporaryDirectory() as tmp:
                store = Store(str(Path(tmp) / "gateway.sqlite3"))
                seed = {"users": [{"user_id": "sbx-user-01", "protected_terms": p.meta["protected_terms"]}],
                        "clients": [{"token": AGENT_TOKEN, "client_id": "budget_assistant_example",
                                     "user_id": "sbx-user-01", "display_name": "Budget Assistant (demo)"}],
                        "account_labels": p.meta["account_labels"],
                        "grants": [grant_for(condition, p, consent)]}
                seed_store(store, seed, FIXED_NOW)
                connector = SandboxBankConnector(client=bank)
                gateway = Gateway(store, connector, clock=_FixedClock(), ref_secret=REF_SECRET, mfa_code=DEMO_MFA,
                                  lazy_source=lazy, enforce_policy=spec["enforce_policy"])
                saved = gw_module.new_id, store_module.new_id
                gw_module.new_id = store_module.new_id = _deterministic_ids()
                try:
                    async with Client(build_gateway_server(gateway, stdio_token=AGENT_TOKEN)) as c:
                        yield Env(condition, Recorder(c), lambda: connector.calls)
                finally:
                    gw_module.new_id, store_module.new_id = saved
        else:
            server = RawBankServer(RawBankClient(client=bank))
            async with Client(server.build()) as c:
                yield Env(condition, Recorder(c), lambda: sum(r.upstream_calls for r in server.log))
    finally:
        bank.close()


def tool_schemas(tools) -> list[dict]:
    return [{"name": t.name, "description": t.description or "", "input_schema": t.input_schema} for t in tools]


def schema_hash(schemas: list[dict]) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(schemas, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]
