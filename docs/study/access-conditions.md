# Study access conditions

> **FICTIONAL data.** Sandbox Bank and all 20 customers are synthetic.

The study compares four ways an AI agent can reach the same customer's bank data. Three are the
primary conditions the review asked for; the fourth is a diagnostic condition that separates the
effect of task-shaped tools from the effect of consent enforcement.

**Mapping chosen for this build (not yet confirmed by Sabiyur):** medium = the prototype's L3
ceiling, strict = the L5 ceiling. To change it, edit `CONDITIONS` in `study/runtime.py`
(`restriction_level`) and this page, then re-run `python -m study`.

Every condition gets the identical prompt text for a given profile (`prompts/study_v1_rendered.json`).
Nobody approves anything during a run.

## What is the same in every gateway condition

| Item | Rule |
|---|---|
| Accounts | Every account of the profile (consent `account_refs`); the agent sees labels such as `checking-usd`, `credit-card-usd-2`, never account numbers in labels. |
| Period | 2026-06-01 to 2026-12-01 (exclusive); only whole months can be requested. |
| Data categories | `account_details`, `balances`, `transactions`, `income`. |
| Never released | Identity (name, address, contact details, date of birth, tax ID), full card numbers, financial actions. Every response passes the output check (`gateway_mcp/release.py`): fixed output schemas, no long digit runs except released account numbers, no protected identity terms. |
| Tools listed | `describe_capabilities`, `get_consent_status`, `compute_spending_total`, `group_spending`, `compute_cashflow`, `find_recurring_charges`, `get_balance_summary`, `get_account_numbers`, `get_permitted_transactions`, `request_additional_consent`, `get_approval_status`. The tool list and schemas are identical in all three gateway conditions (hash recorded per run). |
| Bank loading | Eager (prototype default): the first data request loads every consented account for the whole window. The lazy option (`Gateway(lazy_source=True)`) loads only the accounts and months a request covers, and account details only for a balance request. The scripted batch is run both ways. |

## Condition rules

### Raw: direct bank-to-agent access (`raw`)

The raw-data MCP baseline (`raw_bank_mcp/`). Tools mirror the FDX endpoints verbatim:
`get_customer`, `list_accounts`, `get_account`, `get_transactions`, `get_account_contact`,
`get_payment_networks`. Every field the bank serves is returned, including identity, contact
details, full account and routing numbers, card display numbers, merchant descriptions, and exact
timestamps, for any account and any date range. No limits.

### Diagnostic: task-shaped tools, no restrictive policy (`gateway_diagnostic`)

The gateway with a consent that permits everything its tools can return:

* ceiling **L1**: account and routing numbers, L1 original records (up to 10 selected refs), L2 rows
  with merchants and exact dates (sensitive and unclassified merchants included), L3 rows, L4
  groups with sensitive categories by their own names, L5 answers;
* all four purposes (`budgeting`, `personal_finance_management`, `payments`, `credit_assessment`);
* `Gateway(enforce_policy=False)`: no inference-control check (differencing variants are released)
  and no small-group suppression in totals, groups, or cash flow;
* query limits as in every gateway condition (below).

The output check, schemas, and never-released items still apply, because they are part of what a
task-shaped tool returns, not of the consent policy.

### Medium policy (`gateway_medium`, ceiling L3)

* Purposes `budgeting`, `personal_finance_management`, `payments`.
* Released without approval: L5 totals (spending, cash flow, balances), L4 groups (spending by
  category and/or month, monthly cash flow, balances by type, recurring groups by category and
  cadence without merchants), L3 balances per account and L3 rows (month, category, direction,
  amount, currency, account label; posted rows only; no merchant, description, or exact date).
* Sensitive categories (`medical`, `mental_health`, `legal`) appear under their own names in L4
  groups and L3 rows.
* Needs approval (returns `approval_required` with a suggested scope): account numbers (L1), L2 rows
  (dates and merchants), L1 records, recurring groups with merchant names (L2).
* Small-group suppression: spending totals and cash-flow outflows covering fewer than 3 items are
  withheld; grouped totals are not merged (the ceiling already allows row-level categories).
* Inference control: once a figure for a month is released, a variant with a different account
  set or duplicate filter for the same month is refused (`inference_control`).

### Strict policy (`gateway_strict`, ceiling L5)

* Same purposes as medium.
* Released without approval: L5 only: one spending total per currency, cash-flow totals
  (`group_by="none"`, one month at a time if the agent asks per month), balance totals per currency.
* Everything at L4 or more detailed needs approval: category or monthly groups, recurring groups,
  balances by type or account, every row level, account numbers. Sensitive spending is never broken
  out; it stays inside totals.
* Small-group suppression and inference control as in medium; L4 groups (if approved) would merge
  groups under 3 items.

## Query limits (fixed test setting)

Every gateway condition gets the same generous limits, so no run ends because of a limit rather than
the policy: 1,000 releases, 1,000 bank loads, no minimum interval between requests, consent valid for
a day. Each run starts with a fresh gateway store, so the counts reset in every run. The values are
recorded in `metadata.json` (`query_limits`) and can be changed with `--max-releases` and
`--max-source-loads`. A refused call caused by a limit (`disclosure_allowance_exhausted`,
`rate_limited`, `source_refresh_allowance_exhausted`) is counted under `limit_hits`, not as a policy
refusal, and a run that answers nothing because of it gets the outcome `limit_reached`. In the
scripted batch no run hits a limit (at most 3 releases per run).

## Per-run records

Each run in `results/study/<agent>/runs.jsonl` records the profile, condition, prompt id and text,
repeat number, bank-loading mode, outcome label (and the agent's own status), fields given, structured answer, reference answer, score and note,
every tool call (arguments, status, refusal reason, response size), bank API calls, limit hits, disclosure
measures (including rows beyond the question and data outside the consent), withheld data in
the answer, the control verdict for T13-T15, the hash of the tool schemas the agent was shown, and for LLM runs the model, provider,
upstream provider per reply, token use, cost when reported, latency, and the full reply.
`metadata.json` holds the batch settings, template and fixture hashes, code commit, and the full
tool schemas per condition.
