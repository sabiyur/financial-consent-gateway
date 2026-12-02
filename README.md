# Financial Consent Gateway prototype

Runnable prototype and evaluation for the paper *Sharing Financial Data with AI
Agents: A Platform Architecture for Consent and Controlled Disclosure*.

> **All data in this repository is synthetic and FICTIONAL.** Nothing here
> connects to a real bank or uses real financial credentials.

## Layout

| Folder | Contents | Status |
|---|---|---|
| `fixture/` | Deterministic synthetic bank data and its generator | ✅ step 1 |
| `mock_bank/` | **Sandbox Bank**, a mock FDX 6.x-style bank data API (FastAPI) | ✅ step 1 |
| `tests/` | Fixture, API contract, gateway, and baseline tests | ✅ steps 1–3 |
| `docs/` | Fixture, API, calculation-rule, gateway, and baseline documentation | ✅ steps 1–3 |
| `gateway_mcp/` | **Financial Data Consent Gateway** MCP server | ✅ step 2 |
| `raw_bank_mcp/` | Raw-data MCP baseline (deliberately unfiltered) | ✅ step 3 |
| `prompts/`, `harness/`, `results/` | 10-prompt workload, test harness, outputs | later steps |

## Sandbox Bank (mock data provider)

Sandbox Bank serves source-level data for one fictional customer with four
accounts (checking, savings, credit card, euro) and 244 transactions from
2026-06-01 to 2026-11-28. See [docs/sandbox-bank.md](docs/sandbox-bank.md) for
the endpoints, every fixture scenario, and the calculation rules.

Endpoints (base path `/fdx/v6`, FDX 6.x paths and field names):

```
GET /customers/current
GET /accounts
GET /accounts/{accountId}
GET /accounts/{accountId}/transactions?startTime=YYYY-MM-DD&endTime=YYYY-MM-DD
GET /accounts/{accountId}/contact
GET /accounts/{accountId}/payment-networks
```

### Setup

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Run the server

```bash
uvicorn mock_bank.app:app --port 8100
```

Interactive docs: http://127.0.0.1:8100/docs

```bash
TOKEN=sandbox-demo-token   # override with SANDBOX_BANK_TOKEN
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8100/fdx/v6/accounts
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8100/fdx/v6/accounts/sbx-acc-chk-01
curl -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8100/fdx/v6/accounts/sbx-acc-cc-01/transactions?startTime=2026-09-01&endTime=2026-09-30"
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8100/fdx/v6/accounts/sbx-acc-chk-01/payment-networks
```

### Run the tests

```bash
pytest                      # all tests, API tests run in-process
```

To run the API contract tests against a running server instead:

```bash
uvicorn mock_bank.app:app --port 8100 &
SANDBOX_BANK_URL=http://127.0.0.1:8100 pytest tests/test_mock_bank_api.py
```

## Consent Gateway (MCP server)

The gateway sits between Sandbox Bank and AI agents. It computes results inside
the gateway and releases only what the user's consent allows: five disclosure
levels, task contracts, account and period scope, expiry, release allowances,
rate limits, approvals with (mock) MFA for more detail, and an output check on
every response. See [docs/gateway.md](docs/gateway.md).

```bash
uvicorn mock_bank.app:app --port 8100                                 # Sandbox Bank
GATEWAY_CLIENT_TOKEN=demo-agent-token python -m gateway_mcp --reset   # MCP over stdio
python -m gateway_mcp --transport http --port 8200 --reset            # or Streamable HTTP
python -m gateway_mcp.console pending                                 # trusted consent console
```

Tools: `describe_capabilities`, `get_consent_status`, `compute_spending_total`,
`group_spending`, `compute_cashflow`, `find_recurring_charges`,
`get_balance_summary`, `get_permitted_transactions`,
`request_additional_consent`, `get_approval_status`.

## Raw-data MCP baseline

The comparison point for the evaluation: a thin MCP wrapper with one tool per
Sandbox Bank endpoint, returning the bank's responses unchanged. No consent,
no levels, no output check, so identity, full account numbers, and every
transaction field reach the agent. See [docs/raw-bank-mcp.md](docs/raw-bank-mcp.md).

```bash
python -m raw_bank_mcp                                # MCP over stdio
python -m raw_bank_mcp --transport http --port 8300   # Streamable HTTP, bearer demo-agent-token
python -m raw_bank_mcp --log results/raw_calls.jsonl  # one JSON line per tool call
```

Tools: `get_customer`, `list_accounts`, `get_account`, `get_transactions`,
`get_account_contact`, `get_payment_networks`.

### Regenerate the fixture

```bash
python -m fixture.generate          # rewrite fixture/*.json
python -m fixture.generate --check  # verify committed JSON is current
```
