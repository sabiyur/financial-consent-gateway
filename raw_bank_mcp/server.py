"""MCP binding for the raw-data baseline (FICTIONAL Sandbox Bank data).

Run (stdio):            python -m raw_bank_mcp
Run (Streamable HTTP):  python -m raw_bank_mcp --transport http --port 8300

This is the "today's typical bank MCP server" comparison point for the paper's
evaluation: one tool per FDX endpoint, full responses, no consent, no
disclosure levels, no output check. Identity, contact details, full account
and routing numbers, and every transaction field reach the agent whenever it
asks. Do not use this design for anything but the comparison.

The HTTP transport still requires a bearer token (RAW_BANK_CLIENT_TOKEN,
default demo-agent-token) so the comparison with the gateway is about what is
disclosed, not about whether the client is authenticated. stdio is a local
process and is not authenticated, like most local MCP servers.

Every tool call is recorded in ``RawBankServer.log`` (and optionally appended
to a JSONL file) with its arguments, upstream call count, and response size.
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer

from .bank import RawBankClient, UpstreamError

DEFAULT_CLIENT_TOKEN = "demo-agent-token"

INSTRUCTIONS = """\
Sandbox Bank raw data access (FICTIONAL data). Tools return the bank's FDX 6.x
responses unchanged. Use list_accounts to find account ids, then
get_transactions for an account and date range.
"""

EXPECTED_TOOLS = ("get_customer", "list_accounts", "get_account", "get_transactions",
                  "get_account_contact", "get_payment_networks")


@dataclass
class CallRecord:
    tool: str
    args: dict
    status: str              # ok | error
    upstream_calls: int
    response_bytes: int
    at: float = field(default_factory=time.time)


class RawBankServer:
    """Holds the bank client and the per-call log; ``build()`` makes the MCP server."""

    def __init__(self, bank: RawBankClient | None = None, log_path: str | None = None):
        self.bank = bank or RawBankClient()
        self.log: list[CallRecord] = []
        self.log_path = log_path or os.environ.get("RAW_BANK_MCP_LOG")
        self._lock = threading.Lock()

    def _call(self, tool: str, args: dict, fn) -> dict[str, Any]:
        before = self.bank.calls
        try:
            result: dict[str, Any] = fn()
            status = "ok"
        except UpstreamError as e:
            # Passed through verbatim, debugMessage included.
            result = {"error": {"httpStatus": e.http_status, "path": e.path, "body": e.body}}
            status = "error"
        rec = CallRecord(tool, args, status, self.bank.calls - before,
                         len(json.dumps(result, separators=(",", ":")).encode()))
        with self._lock:
            self.log.append(rec)
            if self.log_path:
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec.__dict__) + "\n")
        return result

    def build(self, http_base_url: str | None = None, client_token: str | None = None) -> MCPServer:
        kwargs: dict[str, Any] = {}
        if http_base_url:
            expected = client_token or os.environ.get("RAW_BANK_CLIENT_TOKEN", DEFAULT_CLIENT_TOKEN)

            class _Verifier:
                async def verify_token(self, token: str) -> AccessToken | None:
                    if token != expected:
                        return None
                    return AccessToken(token=token, client_id="raw_baseline_client", scopes=["bank"])

            kwargs["token_verifier"] = _Verifier()
            kwargs["auth"] = AuthSettings(issuer_url=http_base_url, resource_server_url=f"{http_base_url}/mcp",
                                          validate_token_resource=False, required_scopes=["bank"])
        mcp = MCPServer("sandbox-bank-raw", instructions=INSTRUCTIONS, version="0.1.0", **kwargs)
        bank, call = self.bank, self._call

        @mcp.tool()
        def get_customer() -> dict[str, Any]:
            """The customer's profile from GET /customers/current: name, date of birth, tax ID, emails,
            addresses, and phone numbers."""
            return call("get_customer", {}, lambda: bank.get("/customers/current"))

        @mcp.tool()
        def list_accounts() -> dict[str, Any]:
            """All accounts from GET /accounts (every page): id, category, type, product, nickname,
            masked number, status, and currency."""
            return call("list_accounts", {}, lambda: bank.get_all_pages("/accounts", "accounts"))

        @mcp.tool()
        def get_account(account_id: str) -> dict[str, Any]:
            """One account from GET /accounts/{accountId}, including balances, credit line, and payment
            details."""
            return call("get_account", {"account_id": account_id},
                        lambda: bank.get(f"/accounts/{account_id}"))

        @mcp.tool()
        def get_transactions(account_id: str, start_date: str | None = None,
                             end_date: str | None = None) -> dict[str, Any]:
            """Every transaction for one account from GET /accounts/{accountId}/transactions (all pages),
            optionally between start_date and end_date (YYYY-MM-DD, inclusive). Each record has all FDX
            fields: ids, timestamps, description, amount, debit/credit, status, category, check and card
            numbers, foreign amounts, and references."""
            args = {"account_id": account_id, "start_date": start_date, "end_date": end_date}
            return call("get_transactions", args, lambda: bank.get_all_pages(
                f"/accounts/{account_id}/transactions", "transactions", startTime=start_date, endTime=end_date))

        @mcp.tool()
        def get_account_contact(account_id: str) -> dict[str, Any]:
            """Account holders, emails, addresses, and phone numbers from GET /accounts/{accountId}/contact."""
            return call("get_account_contact", {"account_id": account_id},
                        lambda: bank.get(f"/accounts/{account_id}/contact"))

        @mcp.tool()
        def get_payment_networks(account_id: str) -> dict[str, Any]:
            """Full account and routing numbers for ACH, wire, and RTP from
            GET /accounts/{accountId}/payment-networks (deposit accounts only)."""
            return call("get_payment_networks", {"account_id": account_id},
                        lambda: bank.get_all_pages(f"/accounts/{account_id}/payment-networks", "paymentNetworks"))

        return mcp
