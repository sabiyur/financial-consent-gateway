# Financial Consent Gateway prototype

Runnable prototype and evaluation for the paper *Sharing Financial Data with AI
Agents: A Platform Architecture for Consent and Controlled Disclosure*.

> **All data in this repository is synthetic and FICTIONAL.** Nothing here
> connects to a real bank or uses real financial credentials.

## Layout

| Folder | Contents | Status |
|---|---|---|
| `fixture/` | Deterministic synthetic bank data and its generator | ✅ this step |
| `mock_bank/` | **Sandbox Bank**, a mock FDX 6.x-style bank data API (FastAPI) | ✅ this step |
| `tests/` | Fixture checks and API contract tests | ✅ this step |
| `docs/` | Fixture, API, and calculation-rule documentation | ✅ this step |
| `gateway_mcp/` | Financial Data Consent Gateway MCP server | later step |
| `raw_bank_mcp/` | Raw-data MCP baseline (deliberately unfiltered) | later step |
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

### Regenerate the fixture

```bash
python -m fixture.generate          # rewrite fixture/*.json
python -m fixture.generate --check  # verify committed JSON is current
```
