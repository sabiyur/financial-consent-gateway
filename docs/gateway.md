# Financial Data Consent Gateway (MCP server)

> **FICTIONAL.** The gateway reads only Sandbox Bank's synthetic data. Demo
> tokens and the mock MFA code below are for this prototype only.

The gateway sits between Sandbox Bank and AI agent clients. It retrieves the
records a consent permits, does the calculation inside the gateway, and
releases only the representation the consent allows. It follows the paper
*Sharing Financial Data with AI Agents*. Section numbers below (§) refer to
the paper.

```
agent ──MCP──▶ gateway_mcp ──(gateway's own token)──▶ Sandbox Bank /fdx/v6
                   │
                   └── SQLite store ◀── consent console (trusted UI + mock MFA)
```

## 1. Layout

| Module | Role (paper component, §8) |
|---|---|
| `server.py` | MCP endpoint. Gets the client's identity from its credential, never from a tool argument |
| `gateway.py` | Purpose and policy engine, request path, approvals, atomic commit |
| `policy.py` | Levels, data categories, purposes, operations, output schemas |
| `store.py` | Consent registry (versioned), approvals, disclosure records, query families, audit |
| `source.py` | Source connector. Holds the bank credential. No token passthrough |
| `derive.py` | Processing: kinds, categories, sensitive merchants, transfers, refunds, duplicates, recurring charges |
| `calc.py` | Processing: totals, grouping with small-group suppression, cash flow |
| `release.py` | Output check: schema allowlist, category values, identifier and merchant-text scan |
| `console.py` | Consent console (stands in for the user's trusted UI and MFA) |
| `bootstrap.py`, `seeds/demo_consents.json` | Store setup and demo consents |

## 2. Running it

```bash
pip install -r requirements.txt
uvicorn mock_bank.app:app --port 8100            # terminal 1: Sandbox Bank

# terminal 2: gateway over stdio (what desktop MCP clients launch)
GATEWAY_CLIENT_TOKEN=demo-agent-token python -m gateway_mcp --reset

# or over Streamable HTTP; clients send "Authorization: Bearer demo-agent-token"
python -m gateway_mcp --transport http --port 8200 --reset
```

`--reset` recreates `.gateway/gateway.sqlite3` and reseeds the demo consents,
which are valid for 24 hours from seeding. Example MCP client config:

```json
{"mcpServers": {"financial-consent-gateway": {
  "command": "python", "args": ["-m", "gateway_mcp"],
  "cwd": "/path/to/financial-consent-gateway",
  "env": {"GATEWAY_CLIENT_TOKEN": "demo-agent-token", "SANDBOX_BANK_URL": "http://127.0.0.1:8100"}}}}
```

The consent console runs against the same store:

```bash
python -m gateway_mcp.console grants
python -m gateway_mcp.console pending
python -m gateway_mcp.console approve appr_xxxx --mfa-code 246810
python -m gateway_mcp.console deny appr_xxxx
python -m gateway_mcp.console revoke grant_spending_sep
python -m gateway_mcp.console audit
```

## 3. Disclosure levels (§5)

A grant's `restriction_level` is a ceiling on detail. Each call produces one
level, and every operation defaults to its least detailed form (§4: "start with
the least detailed supported answer").

| Level | What leaves the gateway | Operations |
|---|---|---|
| L1 selected raw records | Original source fields of 1 to 10 records chosen by ref; full account and routing numbers for fields the consent names | `get_permitted_transactions(level=1, refs=[...])`, `get_account_numbers` |
| L2 identity-masked records | Date, merchant, amount, masked account number. Possibly sensitive or unclassified merchants are withheld unless approved | `get_permitted_transactions(level=2)`, `find_recurring_charges(include_merchant=true)` |
| L3 categorized transactions | Month, broad category, direction, amount, currency, account type | `get_permitted_transactions` (default), `get_balance_summary(level=3)` |
| L4 grouped summaries | Totals by category and/or month, with small groups merged under an L4 or L5 ceiling | `group_spending`, `compute_cashflow(group_by="month")`, `find_recurring_charges`, `get_balance_summary(level=4)` |
| L5 task-specific answer | One figure per currency, with period and coverage | `compute_spending_total`, `compute_cashflow`, `get_balance_summary` |

Each (operation, level) pair has a named output schema (`spending_total_v1`,
`category_summary_v1`, ...). `release.py` enforces it as a field allowlist, so
the level number alone never decides what is released (§5).

**Never released at any level:** identity fields (name, address, contact
details, date of birth, tax ID), full card numbers, and financial actions. No
operation reads the bank's `/customers/current` or `/contact` endpoints.

**Sensitive data follows the level ceiling.** There is no separate switch for
sensitive data: the grant's `restriction_level` alone decides how much of it
can be shared, in the form each level has (`policy.sensitive_released`).

| Ceiling | Sensitive data released |
|---|---|
| L1 | Everything below, plus full account and routing numbers and the original records of sensitive transactions |
| L2 | Sensitive merchant names (medical, mental health, legal, and unclassified merchants); account numbers masked |
| L3, L4 | Sensitive categories under their own names (`medical`, `mental_health`, `legal`) instead of `other_services`; no merchants |
| L5 | No sensitive breakdown: sensitive spending stays inside totals |

Anything beyond the ceiling needs an approval with MFA for one retrieval
(`include_sensitive`, or a lower level). Under an L5 ceiling, approved extra
detail still folds sensitive spending into `other_services` unless the approval
names the category. Small-group suppression (groups under 3 items merged)
applies under L4 and L5 ceilings only: under L3 or more detailed, the agent may
already see each row's category, so merging protects nothing.

**Account and routing numbers (§6: account identifiers are their own
category; they count as sensitive data).** Only `get_account_numbers` releases
them, and only when all of these hold: the grant allows the `payments`
purpose, it includes the `account_details` data category, and
its ceiling is L1. A ceiling above L1 returns `approval_required`; the approval
needs MFA and covers one retrieval. The agent may ask for only one field
(`fields=["routing_number"]`). The operation reads only
`/accounts/{id}` and `/payment-networks` for consented deposit accounts (no
transactions or balances), never card numbers, and the output check allows
exactly the released numbers and blocks every other long digit run.

**Sensitive categories (§5, §13).** Medical, mental health, and legal spending
are released as described above. An unknown merchant is treated as possibly
sensitive: shown at L2 only under an L2 or L1 ceiling.

## 4. Consent (§6, §11)

A consent is what a user gives one app: **the data types shared**
(`data_categories`), **the purposes allowed** (`purposes`), the accounts and
period, and **one privacy level** (`restriction_level`, L1 to L5). The user
does not choose a level per task. A grant follows the paper's consent record,
plus account labels:

```json
{
  "consent_id": "grant_spending_sep", "policy_version": 1,
  "user_id": "sbx-user-01", "client_id": "budget_assistant_example",
  "purposes": ["budgeting"], "data_categories": ["transactions"],
  "account_refs": ["sbx-acc-chk-01", "sbx-acc-cc-01"],
  "account_labels": {"sbx-acc-chk-01": "checking-usd", "sbx-acc-cc-01": "credit-card-usd"},
  "data_window": {"from": "2026-09-01", "to_exclusive": "2026-10-01"},
  "restriction_level": 5, "valid_for_seconds": 86400, "max_disclosures": 3,
  "minimum_interval_seconds": 300, "max_source_refreshes": 1,
  "financial_actions": [], "status": "active"
}
```

Agents see accounts only by label (type and currency). The checks on every call:

| Check | Outcome when it fails |
|---|---|
| Every argument name is one the tool declares (checked by the MCP binding before the gateway runs; a misspelt filter must not widen the answer) | `denied/invalid_argument` |
| Credential maps to a registered client | `denied/unauthenticated` |
| Grant belongs to this client and user | `denied/unknown_consent` (same answer as a grant that does not exist) |
| Grant active and not expired | `denied/consent_revoked`, `consent_expired` |
| Accounts in the grant; whole months inside the data window | `denied/outside_consent` (needs a new grant, not an approval) |
| Operation allowed by one of the consent's purposes; level within the ceiling; data categories granted; sensitive data within what the ceiling releases | `approval_required` with a `suggested_scope` |
| Release allowance and minimum interval | `denied/disclosure_allowance_exhausted`, `rate_limited` |
| Query family (below) | `denied/inference_control` |
| Output check | `error/release_blocked` |

Purposes (§3, `policy.PURPOSES`). Each purpose allows a set of operations; a
consent may list several, and gets every operation any of them allows:

| Purpose | Operations |
|---|---|
| `budgeting` | `compute_spending_total`, `group_spending`, `compute_cashflow`, `find_recurring_charges`, `get_balance_summary` |
| `personal_finance_management` | the budgeting operations plus `get_permitted_transactions` |
| `payments` | `get_account_numbers`, `get_balance_summary`, `find_recurring_charges`, `compute_cashflow` |
| `credit_assessment` | `compute_cashflow`, `find_recurring_charges`, `get_balance_summary`, `compute_spending_total` |

Data categories are separate from levels: `compute_cashflow` needs
`transactions` and `income`; `get_balance_summary` needs `balances`. At L2 and L3,
income and interest rows appear only when `income` is granted.

**Demo consents** (`seeds/demo_consents.json`, client `demo-agent-token`):

| consent_id | Purposes | Accounts | Window | Level |
|---|---|---|---|---|
| `grant_spending_sep` | budgeting | checking-usd, credit-card-usd | Sep 2026 | L5, 3 releases, 5 min apart |
| `grant_breakdown_6m` | budgeting | checking-usd, credit-card-usd | Jun–Nov | L4 |
| `grant_subscriptions` | budgeting | checking-usd, credit-card-usd, checking-eur | Jun–Nov | L4 |
| `grant_cashflow` | budgeting (+income) | all four | Jun–Nov | L4 |
| `grant_charge_oct` | personal_finance_management | credit-card-usd | Oct 2026 | L2 |
| `grant_payment_coverage` | payments (+balances, income) | checking, savings, card | Sep–Nov | L4 |

`demo-other-agent-token` is a second client with one consent, used for
cross-client tests.

## 5. Requests for more detail (§10)

1. A call beyond the consent returns `status: "approval_required"` and a
   `suggested_scope`. Nothing is released while it waits.
2. The agent calls `request_additional_consent(scope, reason)`. The gateway
   stores a pending request bound to the client, consent, consent version, and
   exact scope, with a prompt that describes the change and never reveals data
   (for example, it does not say whether medical merchants exist).
3. The user approves or denies in the consent console. MFA (mock code) is
   required for L1 or L2, sensitive categories, or an added data category.
   MFA verifies the user; the approval authorizes the disclosure.
4. The agent repeats the original call with `approval_id`. The exception is
   single use, expires 15 minutes after approval, and covers only that scope or
   a narrower one. It does not change the grant's default level. A changed
   request gets `approval_scope_mismatch`. Pending requests time out after 10
   minutes. Changing the grant (new `policy_version`) invalidates outstanding
   approvals.

No MCP tool can approve. `get_approval_status` reports pending, approved,
denied, expired, used, or invalidated.

## 6. Reliability details (§11)

* **Atomic releases.** Each release commits inside one SQLite
  `BEGIN IMMEDIATE` transaction that re-reads the grant (status, expiry,
  version), checks the allowance and interval, spends an approval's use, records
  the query family, and inserts the disclosure. Of 8 concurrent calls for the
  last release, exactly one succeeds (tested).
* **Revocation ordering.** Permission is checked before processing and again
  inside the commit. A revocation recorded before the commit blocks the release.
* **Retries.** A client `request_id` makes a retry return the committed result
  without spending another release, after re-checking that the consent is still
  active and unchanged. The same `request_id` with different arguments is
  refused. Deviation from the paper: a replay is not subject to the minimum
  interval, so a retry after a timeout works.
* **Source refreshes.** Each upstream load counts against
  `max_source_refreshes`. Later calls use the gateway's cache; `refresh=true`
  re-fetches only while allowance remains. The cache is keyed by consent and
  version and stays in the gateway process.
* **Repeated-query inference.** Aggregate periods are whole calendar months, so
  no total can be differenced down to a day. For each month, spending figures
  (totals, groups, cash-flow outflows) are fixed to the account set and duplicate
  setting of the first release; another variant for that month is refused.
  Every released spending figure covers at least 3 transactions. Smaller
  category groups merge into `other_small_groups`, and that residual is kept at
  3 or more (complementary suppression). These address specific inference
  routes; they are not a mathematical privacy guarantee (§11).
* **Output check.** Every response, including errors, passes `release.py`:
  schema allowlist, sensitive category values, digit runs of 7 or more, tax ID,
  email and phone shapes, the user's protected terms, masked account numbers at
  L3+, and any source description at L3+ (or unapproved ones at L1/L2). Opaque
  refs and ids use letters only so they never look like account numbers.
* **Untrusted text.** Merchant text is matched against fixed patterns only.
  Upstream error details are never forwarded.

## 7. Calculation rules

These build on [sandbox-bank.md §3](sandbox-bank.md#3-calculation-rules).

1. **Kind** (derived; matches the ground-truth labels for all 244 transactions):
   `AUTHORIZATION` → authorization hold; equal debit and credit on two own
   accounts at the same timestamp → internal transfer; transfer text naming one
   of the customer's masked account numbers → internal transfer (its other leg
   may be outside the consent); a credit on the card starting `PAYMENT` →
   card payment, treated as internal (assumption: card payments come from the
   customer); credit with `referenceTransactionId` or `REFUND` → refund;
   `INTEREST` credit → interest; other credits → income; debit with `FEE` → fee;
   other debits → expense.
2. **Spending** = posted expenses and fees − posted refunds, by
   `transactionTimestamp` month. A refund reduces spending in the month it
   happens. Transfers, card payments, pending items, and holds are excluded.
3. **Possible duplicates** (same account, description, amount, direction,
   within 10 minutes) are counted, not removed, unless
   `exclude_possible_duplicates=true` (keeps the first of the pair).
4. **Currencies** are never converted or mixed. The Euro account reports EUR.
5. **Cash flow**: inflows = posted income + interest; outflows = spending;
   net = inflows − outflows. Outflows over fewer than 3 items are `null`.
   Inflow totals are released under the `income` category even when one
   deposit makes up the total.
6. **Recurring charges**: posted expenses and fees grouped by normalized
   merchant; cadence biweekly, semimonthly, monthly, quarterly, or annual with
   regular intervals and stable amounts (utilities may vary). Weekly habits,
   cash, and checks are not recurring charges. A charge must appear at least
   twice: one charge in the window cannot show that it repeats, even if its
   description says annual. `ended` = the next charge is overdue by more than a
   grace period at the end of the data. Price change = one step between two
   stable amounts. Each group also gives `monthly_amount` (latest amount times
   charges per month: biweekly 26/12, semimonthly 2, monthly 1, quarterly 1/3,
   annual 1/12) and `next_expected_month` (last charge plus one cadence; `null`
   once ended). Matches the 13 ground-truth charge series that occur at least
   twice.
7. **Coverage**: `partial` if a consented account could not be retrieved,
   the period starts before the source's history (2026-06-01), or ends after the
   data runs out (2026-11-28). `pending_excluded_count` counts pending items and
   holds in the period.

Reference answers from the fixture: September 2026 spending on checking-usd +
credit-card-usd is **USD 6,227.16**.

## 8. What this prototype does not do

* OAuth 2.0 / FAPI / Rich Authorization Requests: clients use static demo
  bearer tokens; the gateway uses Sandbox Bank's static token.
* Real MFA: the console checks a fixed demo code.
* Consent creation UI: grants come from the seed file; the console can list,
  revoke, and decide approvals.
* External processors, encryption at rest, retention rules, multi-user
  isolation beyond per-client and per-user checks.
* Assets, debts, documents, and identity categories have no source and are
  refused.
