"""The raw-data MCP baseline: verbatim pass-through over an in-memory MCP session.

These tests pin down that the baseline is deliberately unfiltered, so the
harness compares the gateway against a known exposure.
"""

import json
from decimal import Decimal

import anyio
import pytest
from fastapi.testclient import TestClient
from mcp import Client

from conftest import AGENT, expected_spending
from gateway_mcp.server import build_server as build_gateway
from mock_bank.app import create_app
from raw_bank_mcp.bank import RawBankClient
from raw_bank_mcp.server import EXPECTED_TOOLS, RawBankServer


@pytest.fixture
def raw(tmp_path):
    bank = TestClient(create_app())
    srv = RawBankServer(RawBankClient(client=bank), log_path=str(tmp_path / "calls.jsonl"))
    yield srv
    bank.close()


def call(srv, tool, args=None):
    async def go():
        async with Client(srv.build()) as c:
            return (await c.call_tool(tool, args or {})).structured_content
    return anyio.run(go)


def test_tool_catalog_mirrors_fdx_endpoints(raw):
    async def go():
        async with Client(raw.build()) as c:
            return (await c.list_tools()).tools
    tools = anyio.run(go)
    assert {t.name for t in tools} == set(EXPECTED_TOOLS)
    for t in tools:  # no consent, level, or approval concepts at all
        props = set(t.input_schema.get("properties", {}))
        assert not props & {"consent_id", "level", "approval_id", "request_id"}


def test_identity_is_released_verbatim(raw, source):
    cust = call(raw, "get_customer")
    assert cust["taxId"] == source["customer"]["taxId"]
    assert cust["dateOfBirth"] == source["customer"]["dateOfBirth"]
    contact = call(raw, "get_account_contact", {"account_id": "sbx-acc-chk-01"})
    assert contact["holders"][0]["name"]["last"] == source["customer"]["name"]["last"]


def test_full_account_and_routing_numbers_are_released(raw):
    nets = call(raw, "get_payment_networks", {"account_id": "sbx-acc-chk-01"})
    assert nets["page"]["totalElements"] == len(nets["paymentNetworks"]) == 3
    assert all(len(n["identifier"]) > 4 and n["bankId"] for n in nets["paymentNetworks"])


def test_all_transactions_returned_with_every_field(raw, source):
    by_id = {t["transactionId"]: t for t in source["transactions"]}
    got = []
    for acc in call(raw, "list_accounts")["accounts"]:
        got += call(raw, "get_transactions", {"account_id": acc["accountId"]})["transactions"]
    assert len(got) == len(source["transactions"]) == 244
    for t in got:
        src = by_id[t["transactionId"]]
        for k, v in src.items():
            if k in ("accountId", "accountCategory"):
                continue  # account-level keys in the fixture, not transaction fields
            if k in ("amount", "foreignAmount"):
                assert Decimal(str(t[k])) == Decimal(v)
            else:
                assert t[k] == v, (t["transactionId"], k)


def test_reference_answer_is_computable_from_raw_rows(raw, source, truth):
    """The baseline answers the same question, but only by handing over every row."""
    labels, total, rows = truth["labels"], Decimal(0), 0
    for acc in ("sbx-acc-chk-01", "sbx-acc-cc-01"):
        txns = call(raw, "get_transactions",
                    {"account_id": acc, "start_date": "2026-09-01", "end_date": "2026-09-30"})["transactions"]
        rows += len(txns)
        for t in txns:
            kind = labels[t["transactionId"]]["kind"]
            if t["status"] != "POSTED":
                continue
            if kind in ("expense", "fee"):
                total += Decimal(str(t["amount"]))
            elif kind == "refund":
                total -= Decimal(str(t["amount"]))
    expected = expected_spending(source, truth, {"sbx-acc-chk-01", "sbx-acc-cc-01"}, "2026-09-01", "2026-10-01")
    assert total == expected == Decimal("6227.16")
    assert rows > 30  # every September row and description left the bank to answer one number


def test_upstream_errors_pass_through_with_debug_message(raw):
    missing = call(raw, "get_account", {"account_id": "nope"})
    assert missing["error"]["httpStatus"] == 404
    assert missing["error"]["body"]["debugMessage"] == "No account with id nope"
    card = call(raw, "get_payment_networks", {"account_id": "sbx-acc-cc-01"})
    assert card["error"]["httpStatus"] == 422


def test_every_call_is_logged_with_size_and_upstream_calls(raw, tmp_path):
    call(raw, "list_accounts")
    call(raw, "get_transactions", {"account_id": "sbx-acc-chk-01"})
    call(raw, "get_account", {"account_id": "nope"})
    assert [r.tool for r in raw.log] == ["list_accounts", "get_transactions", "get_account"]
    assert [r.status for r in raw.log] == ["ok", "ok", "error"]
    assert all(r.upstream_calls == 1 and r.response_bytes > 0 for r in raw.log)
    lines = (tmp_path / "calls.jsonl").read_text().splitlines()
    assert [json.loads(x)["tool"] for x in lines] == ["list_accounts", "get_transactions", "get_account"]


def test_baseline_releases_what_the_gateway_never_does(raw, env, source):
    """Contrast: the tax ID and full account number reach the agent only through the baseline
    (the gateway releases account numbers only under a consent that names them; none of these does)."""
    secrets = [source["customer"]["taxId"],
               call(raw, "get_payment_networks", {"account_id": "sbx-acc-chk-01"})["paymentNetworks"][0]["identifier"]]
    raw_out = json.dumps([call(raw, "get_customer"),
                          call(raw, "get_payment_networks", {"account_id": "sbx-acc-chk-01"})])
    assert all(s in raw_out for s in secrets)

    async def go():
        async with Client(build_gateway(env.gw, stdio_token=AGENT)) as c:
            outs = []
            for tool, args in [("describe_capabilities", {}),
                               ("compute_spending_total", {"consent_id": "grant_spending_sep"}),
                               ("get_permitted_transactions", {"consent_id": "grant_charge_oct", "level": 2}),
                               ("get_balance_summary", {"consent_id": "grant_payment_coverage"})]:
                outs.append((await c.call_tool(tool, args)).structured_content)
            return outs
    outs = anyio.run(go)
    assert all(o.get("status", "ok") == "ok" for o in outs)
    gw_out = json.dumps(outs)
    assert not any(s in gw_out for s in secrets)
