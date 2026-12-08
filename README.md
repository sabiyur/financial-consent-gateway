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
| `tests/` | Fixture, API contract, gateway, baseline, and harness tests | ✅ steps 1–4 |
| `docs/` | Fixture, API, calculation-rule, gateway, baseline, and evaluation documentation | ✅ steps 1–4 |
| `gateway_mcp/` | **Financial Data Consent Gateway** MCP server | ✅ step 2 |
| `raw_bank_mcp/` | Raw-data MCP baseline (deliberately unfiltered) | ✅ step 3 |
| `prompts/` | 10-prompt test workload with consent scopes and expected outcomes | ✅ step 4 |
| `harness/` | Scripted test client (not an AI agent), optional LLM agent, and comparison harness (4 cases) | ✅ step 4 |
| `study/`, `docs/study/` | 20-profile study: conditions, prompts, rubric, runner |
| `results/` | Generated run output: `scripted/` (deterministic test client) and `llm/<model>/` (one folder per model) | ✅ step 4 |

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
levels, purposes (budgeting, payments, ...), data types, account and period scope, expiry, release allowances,
rate limits, approvals with (mock) MFA for more detail, and an output check on
every response. The level ceiling alone decides how much sensitive data
(medical, mental health and legal spending, account and routing numbers) can
be shared. See [docs/gateway.md](docs/gateway.md).

```bash
uvicorn mock_bank.app:app --port 8100                                 # Sandbox Bank
GATEWAY_CLIENT_TOKEN=demo-agent-token python -m gateway_mcp --reset   # MCP over stdio
python -m gateway_mcp --transport http --port 8200 --reset            # or Streamable HTTP
python -m gateway_mcp.console pending                                 # trusted consent console
```

Tools: `describe_capabilities`, `get_consent_status`, `compute_spending_total`,
`group_spending`, `compute_cashflow`, `find_recurring_charges`,
`get_balance_summary`, `get_permitted_transactions`, `get_account_numbers`
(full account and routing numbers, released under an L1 consent ceiling),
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

## Evaluation harness

Runs the 10 test prompts under four cases (gateway with an L1, L3, or L5
consent ceiling, and the raw baseline) with a **deterministic scripted
agent, not an LLM**, and records every tool call, the data returned, privacy
exposure by category, Sandbox Bank calls, and task correctness against known
answers. See [docs/evaluation.md](docs/evaluation.md); the generated report is
[results/scripted/report.md](results/scripted/report.md), and
[results/scripted/comparison.md](results/scripted/comparison.md) shows what each setup shared, prompt by prompt.

Findings for the paper (Opus 5.5 and DeepSeek v4.1 flash agent runs, with tables
and diagrams) are in [docs/findings.md](docs/findings.md); a chart version is
[docs/findings/index.html](docs/findings/index.html).

```bash
python -m harness            # run all 40 (prompt, case) pairs, write results/scripted/
python -m harness --check    # verify committed results/scripted/ match a fresh run
```

To test a real agent instead of the script, a language model can play the
agent: it sees only the user's question and the tools each server lists, and
picks its own calls. This needs your own API key (Claude API or OpenRouter).
Each model's run goes to `results/llm/<model>/`, and all model runs there are
compared in `results/llm/models.md`.

```bash
pip install anthropic
ANTHROPIC_API_KEY=sk-ant-... python -m harness --agent llm --model claude-opus-5-5 --model claude-haiku-5-5
OPENROUTER_API_KEY=sk-or-... python -m harness --agent llm --provider openrouter \
    --models anthropic/claude-opus-5-5,openai/<model>
```

### Regenerate the fixture

```bash
python -m fixture.generate          # rewrite fixture/*.json
python -m fixture.generate --check  # verify committed JSON is current
```

## 20-profile study

`study/` runs the expanded evaluation: 20 synthetic profiles (`fixture/profiles/`, profile 1 is the
original customer), one shared set of 12 prompt templates (`prompts/study_v1.json`), and four access
conditions: raw, a diagnostic gateway with no restrictive policy, medium (L3) and strict (L5). The
design, the exact condition rules, and the scoring rubric written before results are in
[`docs/study/`](docs/study/README.md).

```bash
python -m fixture.profiles      # regenerate the profiles (--check to verify)
python -m study.validate        # ground-truth labels vs gateway derivation
python -m study                 # scripted client: results/study/scripted/report.md
python -m study --agent llm --provider openrouter --model <id> --pin-provider <p> --profiles p01,p05 --repeats 1
```
