"""The MCP binding: tool catalog and an end-to-end call over an in-memory session."""

import anyio
import pytest
from mcp import Client

from conftest import AGENT
from gateway_mcp.server import build_server

EXPECTED_TOOLS = {
    "describe_capabilities", "get_consent_status", "compute_spending_total", "group_spending",
    "compute_cashflow", "find_recurring_charges", "get_balance_summary", "get_permitted_transactions",
    "get_account_numbers", "request_additional_consent", "get_approval_status",
}


async def _session(gw, token, fn):
    async with Client(build_server(gw, stdio_token=token)) as c:
        return await fn(c)


def run(gw, token, fn):
    return anyio.run(_session, gw, token, fn)


def test_tool_catalog_has_no_identity_or_approve_parameters(env):
    async def fn(c):
        return (await c.list_tools()).tools

    tools = run(env.gw, AGENT, fn)
    assert {t.name for t in tools} == EXPECTED_TOOLS
    for t in tools:
        props = set(t.input_schema.get("properties", {}))
        assert not props & {"user_id", "client_id", "token", "access_token"}
    assert not any("approve" in t.name for t in tools)  # agents can request, never grant


def test_end_to_end_spending_total_over_mcp(env):
    async def fn(c):
        caps = await c.call_tool("describe_capabilities", {})
        total = await c.call_tool("compute_spending_total", {"consent_id": "grant_spending_sep"})
        return caps.structured_content, total.structured_content

    caps, total = run(env.gw, AGENT, fn)
    assert {g["consent_id"] for g in caps["grants"]} >= {"grant_spending_sep", "grant_breakdown_6m"}
    assert total["status"] == "ok"
    assert total["result"]["totals"] == [{"currency": "USD", "amount": "6227.16"}]


@pytest.mark.parametrize("token", [None, "wrong-token"])
def test_unauthenticated_session_gets_nothing(env, token):
    async def fn(c):
        return (await c.call_tool("compute_spending_total", {"consent_id": "grant_spending_sep"})).structured_content

    r = run(env.gw, token, fn)
    assert r["status"] == "denied" and r["reason"] == "unauthenticated"


def test_unknown_argument_is_refused_not_dropped(env):
    async def fn(c):
        bad = await c.call_tool("compute_spending_total", {"consent_id": "grant_spending_sep", "months'": ["2026-09"]})
        good = await c.call_tool("compute_spending_total", {"consent_id": "grant_spending_sep"})
        return bad.structured_content, good.structured_content

    bad, good = run(env.gw, AGENT, fn)
    assert bad["status"] == "denied" and bad["reason"] == "invalid_argument" and "months'" in bad["message"]
    assert good["status"] == "ok"
