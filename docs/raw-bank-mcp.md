# Raw-data MCP baseline (`raw_bank_mcp/`)

> **FICTIONAL.** Reads only Sandbox Bank's synthetic data. This server is
> deliberately unsafe: it exists only as the comparison point for the consent
> gateway. Do not copy its design.

The paper argues that an agent should receive a computed, consented result
instead of the bank's raw records. To measure that, the evaluation needs the
alternative it argues against: a thin MCP wrapper over the bank API, which is
how most bank or aggregator MCP servers work today. That is this package.

```
agent ──MCP──▶ raw_bank_mcp ──(bank token)──▶ Sandbox Bank /fdx/v6
                   (no consent, no levels, no output check)
```

## Tools

One tool per FDX endpoint. Responses are the bank's JSON, unchanged; list
endpoints are fetched across every page and returned as one body.

| Tool | Endpoint | What reaches the agent |
|---|---|---|
| `get_customer` | `GET /customers/current` | Name, date of birth, tax ID, emails, addresses, phones |
| `list_accounts` | `GET /accounts` | Every account: id, type, product, nickname, masked number |
| `get_account` | `GET /accounts/{id}` | Balances, credit line, payment due details |
| `get_transactions` | `GET /accounts/{id}/transactions` | Every row and field for the account and date range |
| `get_account_contact` | `GET /accounts/{id}/contact` | Holders, emails, addresses, phones |
| `get_payment_networks` | `GET /accounts/{id}/payment-networks` | Full account and routing numbers |

Upstream errors are passed through as
`{"error": {"httpStatus", "path", "body"}}`, with the bank's `debugMessage`
intact (the gateway never releases upstream error text).

## What the baseline does not do (compared with `gateway_mcp`)

| Gateway control | Baseline |
|---|---|
| Consent grants (purposes, data categories, level, accounts, months, expiry, allowances) | None. Any account, any date range, any number of calls |
| Five disclosure levels, least detail first | Always the equivalent of "everything", beyond L1 |
| Computation inside the gateway | None. The agent gets rows and computes the answer itself |
| Sensitive-merchant withholding | None. Medical, legal, and other merchant names appear as served |
| Identity and full-number exclusion | None. `/customers/current`, `/contact`, `/payment-networks` are exposed |
| Approvals with MFA | None |
| Output check | None |

It does keep one thing the same: over HTTP the client must send a bearer
token, so the comparison is about what is disclosed, not about whether the
client is authenticated.

## Running it

```bash
uvicorn mock_bank.app:app --port 8100                          # Sandbox Bank
python -m raw_bank_mcp                                         # MCP over stdio
python -m raw_bank_mcp --transport http --port 8300            # or Streamable HTTP
python -m raw_bank_mcp --log results/raw_calls.jsonl           # log every call
```

HTTP clients send `Authorization: Bearer demo-agent-token` (override with
`RAW_BANK_CLIENT_TOKEN`). Example MCP client config:

```json
{"mcpServers": {"sandbox-bank-raw": {
  "command": "python", "args": ["-m", "raw_bank_mcp"],
  "cwd": "/path/to/financial-consent-gateway",
  "env": {"SANDBOX_BANK_URL": "http://127.0.0.1:8100"}}}}
```

| Variable | Default |
|---|---|
| `SANDBOX_BANK_URL` | `http://127.0.0.1:8100` |
| `SANDBOX_BANK_TOKEN` | `sandbox-demo-token` |
| `RAW_BANK_CLIENT_TOKEN` | `demo-agent-token` (HTTP only) |
| `RAW_BANK_MCP_LOG` | unset; JSONL path, same as `--log` |

## Measurement hooks

`RawBankServer.log` holds one `CallRecord` per tool call: tool, arguments,
`ok`/`error`, upstream HTTP calls, and response size in bytes. `--log` appends
the same records as JSON lines. The harness (a later step) uses these, with the
gateway's audit log, to compare released bytes, records, and identifiers per
prompt.

For scale: answering "what did I spend in September on checking and the
card?" (USD 6,227.16) through the baseline means pulling every September row
from both accounts, merchant descriptions included. The gateway releases one
figure.

## Tests

`tests/test_raw_bank_mcp.py` pins down that the baseline really is
unfiltered (all 244 transactions with every field, identity, full account
numbers, raw error text), that the reference answer can be computed from its
rows, that every call is logged, and that the tax ID and full account number
it releases never appear in gateway output.
