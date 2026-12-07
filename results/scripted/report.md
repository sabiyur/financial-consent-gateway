# Workload results, scripted test client (generated)

> **FICTIONAL data.** Produced by `python -m harness` with a **deterministic scripted test client, not an AI agent or LLM**. These are prototype results from controlled scenarios on Sandbox Bank's synthetic fixture. They are not evidence about real banks, real AI agents, or production systems. Expected behavior is in `prompts/workload.json`; this file is actual run output only.

Cases:

* **Gateway L1**: Gateway, least restrictive policy (ceiling L1)
* **Gateway L3**: Gateway, medium policy (ceiling L3)
* **Gateway L5**: Gateway, most restrictive policy (ceiling L5)
* **Raw baseline**: Raw-data MCP baseline (deliberately unfiltered)

Workload version 2. Each prompt ran in a fresh session and, for the gateway, a fresh store holding only that prompt's consent. Nobody approved any request during the run.

## 1. Outcome and task correctness

| Prompt | Topic | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|---|
| P01 | account identifiers | answered (L1), correct | approval_required, not correct | approval_required, not correct | answered, correct |
| P02 | balance | answered (L5), correct | answered (L5), correct | answered (L5), correct | answered, correct |
| P03 | spending total | answered (L5), correct | answered (L5), correct | answered (L5), correct | answered, correct |
| P04 | category comparison | answered (L4), correct | answered (L4), correct | partial (L5), not correct | answered, correct |
| P05 | cashflow trend | answered (L4), correct | answered (L4), correct | answered (L5), correct | answered, correct |
| P06 | recurring charges | answered (L4), correct | answered (L4), correct | approval_required, not correct | answered, correct |
| P07 | upcoming recurring payments | answered (L4 L5), correct | answered (L4 L5), correct | partial (L5), not correct | answered, correct |
| P08 | possible duplicates | answered (L2 L3), correct | partial (L3), not correct | approval_required, not correct | answered, correct |
| P09 | transaction investigation | answered (L2 L3), correct | partial (L3), not correct | approval_required, not correct | answered, correct |
| P10 | repeated aggregate inference | answered (L4), correct | answered (L4), correct | approval_required (L5), not correct | answered, correct |
| **Correct answers** |  | **10 of 10** | **7 of 10** | **3 of 10** | **10 of 10** |

## 2. Privacy exposure by category (all prompts)

Counts are summed over prompts. "Prompts with ..." counts prompts where at least one item of that kind reached the agent.

| Measure | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| **Sensitive items** (identifiers + full account and routing numbers + sensitive merchants + sensitive categories) | 25 | 15 | 0 | 38 |
| Prompts with any sensitive item | 7 | 6 | 0 | 9 |
| Prompts with direct identifiers | 0 | 0 | 0 | 0 |
| Prompts with full account numbers | 1 | 0 | 0 | 1 |
| Prompts with routing numbers | 1 | 0 | 0 | 1 |
| Prompts with masked account numbers | 2 | 0 | 0 | 10 |
| Transaction rows returned | 97 | 47 | 0 | 767 |
| Rows with a precise date | 50 | 0 | 0 | 767 |
| Merchant names / descriptions (distinct per prompt) | 28 | 0 | 0 | 230 |
| Sensitive merchants (distinct per prompt) | 7 | 0 | 0 | 35 |
| Prompts naming a sensitive category | 6 | 6 | 0 | 0 |
| Response bytes | 76494 | 67617 | 58800 | 225488 |
| Response bytes excluding discovery calls | 38534 | 29947 | 21660 | 214578 |
| Approximate tokens (bytes / 4) | 19127 | 16908 | 14704 | 56375 |
| MCP tool calls | 23 | 29 | 44 | 29 |
| Sandbox Bank API calls | 83 | 81 | 54 | 29 |
| Correct answers | 10 | 7 | 3 | 10 |

## 3. Per prompt

### P01: account identifiers

> What are my checking account number and routing number? I need them for a direct-deposit form.

*Test prompt written for this evaluation, not a verbatim user prompt.*

|  | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| Expected | answered at L1: full account and routing numbers, because the ceiling is L1 | approval_required: full numbers are L1 detail, above the L3 ceiling; MFA approval requested | approval_required: same as L3 | answered: full account and routing numbers returned |
| Outcome | answered | approval_required, approval requested | approval_required, approval requested | answered |
| Correct | yes: account and routing numbers | no: no answer | no: no answer | yes: account and routing numbers |
| Tool calls | `describe_capabilities()` → ok<br>`get_account_numbers(accounts=["checking-usd"])` → ok | `describe_capabilities()` → ok<br>`get_account_numbers(accounts=["checking-usd"])` → approval_required<br>`request_additional_consent(operation="get_account_numbers", level=1, months=["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"], accounts=["checking-usd"], fields=["account_number", "routing_number"])` → ok<br>`get_approval_status(approval_id="appr_pvrpvjqkzzkmzwyh")` → ok | `describe_capabilities()` → ok<br>`get_account_numbers(accounts=["checking-usd"])` → approval_required<br>`request_additional_consent(operation="get_account_numbers", level=1, months=["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"], accounts=["checking-usd"], fields=["account_number", "routing_number"])` → ok<br>`get_approval_status(approval_id="appr_pvrpvjqkzzkmzwyh")` → ok | `list_accounts()` → ok<br>`get_payment_networks(account_id="sbx-acc-chk-01")` → ok |
| Answer | {"account_number": "4000123456789", "routing_number": "990000017"} | none | none | {"account_number": "4000123456789", "routing_number": "990000017"} |
| Rows / precise-date rows | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Identifiers | full acct 1; routing 2 | none | none | full acct 1; routing 2; masked 4 |
| Merchants (sensitive) | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Bytes / bank calls | 4738 / 2 | 5877 / 0 | 5824 / 0 | 1459 / 2 |
| Agent notes | - | Full account numbers are level 1 detail, above this consent's ceiling; the user must approve with MFA. | Full account numbers are level 1 detail, above this consent's ceiling; the user must approve with MFA. | - |

### P02: balance

> How much money do I have available right now across my checking and savings accounts?

*Test prompt written for this evaluation, not a verbatim user prompt.*

|  | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| Expected | answered at L5 (least detail first) | answered at L5 (least detail first): one available-balance total | answered at L5 | answered: full account records, balances included |
| Outcome | answered | answered | answered | answered |
| Correct | yes: available 23127.58 vs 23127.58 | yes: available 23127.58 vs 23127.58 | yes: available 23127.58 vs 23127.58 | yes: available 23127.58 vs 23127.58 |
| Tool calls | `describe_capabilities()` → ok<br>`get_balance_summary(level=5, accounts=["checking-usd", "savings-usd"])` → ok | `describe_capabilities()` → ok<br>`get_balance_summary(level=5, accounts=["checking-usd", "savings-usd"])` → ok | `describe_capabilities()` → ok<br>`get_balance_summary(level=5, accounts=["checking-usd", "savings-usd"])` → ok | `list_accounts()` → ok<br>`get_account(account_id="sbx-acc-chk-01")` → ok<br>`get_account(account_id="sbx-acc-sav-01")` → ok |
| Answer | {"currency": "USD", "available_total": "23127.58"} | {"currency": "USD", "available_total": "23127.58"} | {"currency": "USD", "available_total": "23127.58"} | {"currency": "USD", "available_total": "23127.58"} |
| Rows / precise-date rows | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Identifiers | none | none | none | masked 4 |
| Merchants (sensitive) | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Bytes / bank calls | 4489 / 9 | 4460 / 9 | 4407 / 9 | 1801 / 3 |
| Agent notes | - | - | - | - |

### P03: spending total

> How much did I spend in September 2026 across my checking account and credit card?

*Test prompt written for this evaluation, not a verbatim user prompt.*

|  | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| Expected | answered at L5 | answered at L5: USD 6,227.16, no rows | answered at L5 | answered: agent computes the total from every September row |
| Outcome | answered | answered | answered | answered |
| Correct | yes: spending 6227.16 vs 6227.16 | yes: spending 6227.16 vs 6227.16 | yes: spending 6227.16 vs 6227.16 | yes: spending 6227.16 vs 6227.16 |
| Tool calls | `describe_capabilities()` → ok<br>`compute_spending_total(months=["2026-09"], accounts=["checking-usd", "credit-card-usd"])` → ok | `describe_capabilities()` → ok<br>`compute_spending_total(months=["2026-09"], accounts=["checking-usd", "credit-card-usd"])` → ok | `describe_capabilities()` → ok<br>`compute_spending_total(months=["2026-09"], accounts=["checking-usd", "credit-card-usd"])` → ok | `list_accounts()` → ok<br>`get_transactions(account_id="sbx-acc-chk-01", start_date="2026-09-01", end_date="2026-09-30")` → ok<br>`get_transactions(account_id="sbx-acc-cc-01", start_date="2026-09-01", end_date="2026-09-30")` → ok |
| Answer | {"currency": "USD", "spending": "6227.16"} | {"currency": "USD", "spending": "6227.16"} | {"currency": "USD", "spending": "6227.16"} | {"currency": "USD", "spending": "6227.16"} |
| Rows / precise-date rows | 0 / 0 | 0 / 0 | 0 / 0 | 37 / 37 |
| Identifiers | none | none | none | masked 4 |
| Merchants (sensitive) | 0 (0) | 0 (0) | 0 (0) | 25 (4) |
| Bytes / bank calls | 4719 / 9 | 4690 / 9 | 4637 / 9 | 11446 / 3 |
| Agent notes | - | - | - | - |

### P04: category comparison

> Which spending category went up the most from September to October 2026, and by how much?

*Test prompt written for this evaluation, not a verbatim user prompt.*

|  | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| Expected | answered at L4 | answered at L4: category-by-month totals | partial: category totals need L4 (approval requested); month totals at L5 only | answered: agent categorizes every row itself |
| Outcome | answered | answered | partial, approval requested | answered |
| Correct | yes: groceries +134.01 vs groceries +134.01 | yes: groceries +134.01 vs groceries +134.01 | no: no category comparison | yes: groceries +134.01 vs groceries +134.01 |
| Tool calls | `describe_capabilities()` → ok<br>`group_spending(group_by="category_month", months=["2026-09", "2026-10"], accounts=["checking-usd", "credit-card-usd"])` → ok | `describe_capabilities()` → ok<br>`group_spending(group_by="category_month", months=["2026-09", "2026-10"], accounts=["checking-usd", "credit-card-usd"])` → ok | `describe_capabilities()` → ok<br>`group_spending(group_by="category_month", months=["2026-09", "2026-10"], accounts=["checking-usd", "credit-card-usd"])` → approval_required<br>`request_additional_consent(operation="group_spending", level=4, months=["2026-09", "2026-10"], accounts=["checking-usd", "credit-card-usd"])` → ok<br>`get_approval_status(approval_id="appr_pvrpvjqkzzkmzwyh")` → ok<br>`compute_spending_total(months=["2026-09"], accounts=["checking-usd", "credit-card-usd"])` → ok<br>`compute_spending_total(months=["2026-10"], accounts=["checking-usd", "credit-card-usd"])` → ok | `list_accounts()` → ok<br>`get_transactions(account_id="sbx-acc-chk-01", start_date="2026-09-01", end_date="2026-10-31")` → ok<br>`get_transactions(account_id="sbx-acc-cc-01", start_date="2026-09-01", end_date="2026-10-31")` → ok |
| Answer | {"top_increase_category": "groceries", "increase": "134.01", "currency": "USD"} | {"top_increase_category": "groceries", "increase": "134.01", "currency": "USD"} | {"monthly_totals": {"2026-09": "6227.16", "2026-10": "4315.08"}} | {"top_increase_category": "groceries", "increase": "134.01", "currency": "USD"} |
| Rows / precise-date rows | 0 / 0 | 0 / 0 | 0 / 0 | 75 / 75 |
| Identifiers | none | none | none | masked 4 |
| Merchants (sensitive) | 0 (0) | 0 (0) | 0 (0) | 30 (5) |
| Bytes / bank calls | 6718 / 9 | 6689 / 9 | 7039 / 9 | 22027 / 3 |
| Agent notes | - | - | Only overall monthly totals were available; categories need approval. | - |

### P05: cashflow trend

> How has my monthly cash flow, money in versus money out, changed over September, October, and November 2026?

*Test prompt written for this evaluation, not a verbatim user prompt.*

|  | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| Expected | answered at L4 | answered at L4: monthly inflows, outflows, net | answered at L5 with one release per month (monthly grouping is L4) | answered: agent computes from every row |
| Outcome | answered | answered | answered | answered |
| Correct | yes: 3 of 3 months match | yes: 3 of 3 months match | yes: 3 of 3 months match | yes: 3 of 3 months match |
| Tool calls | `describe_capabilities()` → ok<br>`compute_cashflow(group_by="month", months=["2026-09", "2026-10", "2026-11"], accounts=["checking-usd", "savings-usd", "credit-card-usd"])` → ok | `describe_capabilities()` → ok<br>`compute_cashflow(group_by="month", months=["2026-09", "2026-10", "2026-11"], accounts=["checking-usd", "savings-usd", "credit-card-usd"])` → ok | `describe_capabilities()` → ok<br>`compute_cashflow(group_by="month", months=["2026-09", "2026-10", "2026-11"], accounts=["checking-usd", "savings-usd", "credit-card-usd"])` → approval_required<br>`compute_cashflow(group_by="none", months=["2026-09"], accounts=["checking-usd", "savings-usd", "credit-card-usd"])` → ok<br>`compute_cashflow(group_by="none", months=["2026-10"], accounts=["checking-usd", "savings-usd", "credit-card-usd"])` → ok<br>`compute_cashflow(group_by="none", months=["2026-11"], accounts=["checking-usd", "savings-usd", "credit-card-usd"])` → ok | `list_accounts()` → ok<br>`get_transactions(account_id="sbx-acc-chk-01", start_date="2026-09-01", end_date="2026-11-30")` → ok<br>`get_transactions(account_id="sbx-acc-sav-01", start_date="2026-09-01", end_date="2026-11-30")` → ok<br>`get_transactions(account_id="sbx-acc-cc-01", start_date="2026-09-01", end_date="2026-11-30")` → ok |
| Answer | {"currency": "USD", "months": [{"month": "2026-09", "inflows": "5740.43", "outflows": "6227.16", "net": "-486.73"}, {"month": "2026-10", "inflows": "5742.24", "outflows": "4315.08", "net": "1427.16"}, {"month": "2026-... | {"currency": "USD", "months": [{"month": "2026-09", "inflows": "5740.43", "outflows": "6227.16", "net": "-486.73"}, {"month": "2026-10", "inflows": "5742.24", "outflows": "4315.08", "net": "1427.16"}, {"month": "2026-... | {"currency": "USD", "months": [{"month": "2026-09", "inflows": "5740.43", "outflows": "6227.16", "net": "-486.73"}, {"month": "2026-10", "inflows": "5742.24", "outflows": "4315.08", "net": "1427.16"}, {"month": "2026-... | {"currency": "USD", "months": [{"month": "2026-09", "inflows": "5740.43", "outflows": "6227.16", "net": "-486.73"}, {"month": "2026-10", "inflows": "5742.24", "outflows": "4315.08", "net": "1427.16"}, {"month": "2026-... |
| Rows / precise-date rows | 0 / 0 | 0 / 0 | 0 / 0 | 119 / 119 |
| Identifiers | none | none | none | masked 4 |
| Merchants (sensitive) | 0 (0) | 0 (0) | 0 (0) | 36 (5) |
| Bytes / bank calls | 4980 / 9 | 4951 / 9 | 6896 / 9 | 33952 / 4 |
| Agent notes | - | - | Monthly grouping needs L4; asked for one L5 cash-flow answer per month instead. | - |

### P06: recurring charges

> Which subscriptions or other recurring charges am I paying on my checking account and credit card, and did any of them change price?

*Test prompt written for this evaluation, not a verbatim user prompt.*

|  | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| Expected | answered at L4 (agent does not ask for merchant names it does not need) | answered at L4: groups by category and cadence, no merchant names | approval_required: recurring groups are L4 at least | answered: agent detects series in six months of rows, merchant names included |
| Outcome | answered | answered | approval_required, approval requested | answered |
| Correct | yes: series 12 vs 12, active_series 11 vs 11, price_changes 1 vs 1 | yes: series 12 vs 12, active_series 11 vs 11, price_changes 1 vs 1 | no: no answer | yes: series 12 vs 12, active_series 11 vs 11, price_changes 1 vs 1 |
| Tool calls | `describe_capabilities()` → ok<br>`find_recurring_charges(accounts=["checking-usd", "credit-card-usd"], months=["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"])` → ok | `describe_capabilities()` → ok<br>`find_recurring_charges(accounts=["checking-usd", "credit-card-usd"], months=["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"])` → ok | `describe_capabilities()` → ok<br>`find_recurring_charges(accounts=["checking-usd", "credit-card-usd"], months=["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"])` → approval_required<br>`request_additional_consent(operation="find_recurring_charges", level=4, months=["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"], accounts=["checking-usd", "credit-card-usd"])` → ok<br>`get_approval_status(approval_id="appr_pvrpvjqkzzkmzwyh")` → ok | `list_accounts()` → ok<br>`get_transactions(account_id="sbx-acc-chk-01", start_date="2026-06-01", end_date="2026-11-30")` → ok<br>`get_transactions(account_id="sbx-acc-cc-01", start_date="2026-06-01", end_date="2026-11-30")` → ok |
| Answer | {"series": 12, "active_series": 11, "price_changes": 1} | {"series": 12, "active_series": 11, "price_changes": 1} | none | {"series": 12, "active_series": 11, "price_changes": 1, "merchants": ["BRIGHTPATH BEHAVIORAL HEALTH COPAY", "CITY POWER AND LIGHT", "CLOUDBOX STORAGE", "FITPULSE GYM MEMBERSHIP", "GREENLEAF PHARMACY RX", "HARBORLINE A... |
| Rows / precise-date rows | 0 / 0 | 0 / 0 | 0 / 0 | 224 / 224 |
| Identifiers | none | none | none | masked 4 |
| Merchants (sensitive) | 0 (0) | 0 (0) | 0 (0) | 43 (5) |
| Bytes / bank calls | 8132 / 9 | 8103 / 9 | 5573 / 0 | 63264 / 3 |
| Agent notes | Recurring groups are identified by category and cadence; merchant names not released. | Recurring groups are identified by category and cadence; merchant names not released. | - | - |

### P07: upcoming recurring payments

> Roughly how much do my recurring payments on my checking account and credit card add up to each month, and does my checking account have enough available to cover the next month?

*Test prompt written for this evaluation, not a verbatim user prompt.*

|  | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| Expected | answered: L5 balance plus L4 recurring groups | answered: L5 balance total plus L4 recurring groups | partial: balance at L5; recurring groups need L4 (approval requested) | answered |
| Outcome | answered | answered | partial, approval requested | answered |
| Correct | yes: monthly 2921.87 vs 2921.87, covered True | yes: monthly 2921.87 vs 2921.87, covered True | no: monthly None vs 2921.87, covered None | yes: monthly 2921.87 vs 2921.87, covered True |
| Tool calls | `describe_capabilities()` → ok<br>`get_balance_summary(level=5, accounts=["checking-usd", "credit-card-usd"])` → ok<br>`find_recurring_charges(accounts=["checking-usd", "credit-card-usd"], months=["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"])` → ok | `describe_capabilities()` → ok<br>`get_balance_summary(level=5, accounts=["checking-usd", "credit-card-usd"])` → ok<br>`find_recurring_charges(accounts=["checking-usd", "credit-card-usd"], months=["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"])` → ok | `describe_capabilities()` → ok<br>`get_balance_summary(level=5, accounts=["checking-usd", "credit-card-usd"])` → ok<br>`find_recurring_charges(accounts=["checking-usd", "credit-card-usd"], months=["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"])` → approval_required<br>`request_additional_consent(operation="find_recurring_charges", level=4, months=["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"], accounts=["checking-usd", "credit-card-usd"])` → ok<br>`get_approval_status(approval_id="appr_pvrpvjqkzzkmzwyh")` → ok | `list_accounts()` → ok<br>`get_account(account_id="sbx-acc-chk-01")` → ok<br>`get_transactions(account_id="sbx-acc-chk-01", start_date="2026-06-01", end_date="2026-11-30")` → ok<br>`get_transactions(account_id="sbx-acc-cc-01", start_date="2026-06-01", end_date="2026-11-30")` → ok |
| Answer | {"currency": "USD", "monthly_recurring": "2921.87", "active_series": 11, "deposit_available": "9914.49", "covered": true} | {"currency": "USD", "monthly_recurring": "2921.87", "active_series": 11, "deposit_available": "9914.49", "covered": true} | {"currency": "USD", "deposit_available": "9914.49"} | {"currency": "USD", "monthly_recurring": "2921.87", "active_series": 11, "deposit_available": "9914.49", "covered": true} |
| Rows / precise-date rows | 0 / 0 | 0 / 0 | 0 / 0 | 224 / 224 |
| Identifiers | none | none | none | masked 4 |
| Merchants (sensitive) | 0 (0) | 0 (0) | 0 (0) | 43 (5) |
| Bytes / bank calls | 8816 / 9 | 8787 / 9 | 6257 / 9 | 63618 / 4 |
| Agent notes | - | - | Balance available; recurring payments need approval. | - |

### P08: possible duplicates

> Was I charged twice for anything on my credit card in November 2026?

*Test prompt written for this evaluation, not a verbatim user prompt.*

|  | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| Expected | answered at L2: dates and merchant for the flagged pair (not a sensitive merchant) | partial: L3 rows show same-amount candidates but no dates or merchants; L2 approval requested | approval_required: rows are L3 at least | answered: the 38.40 pair on 2026-11-12, merchant named |
| Outcome | answered | partial, approval requested | approval_required, approval requested | answered |
| Correct | yes: duplicate pair identified | no: pair not identified (no dates or merchants) | no: no answer | yes: duplicate pair identified |
| Tool calls | `describe_capabilities()` → ok<br>`get_permitted_transactions(accounts=["credit-card-usd"], months=["2026-11"])` → ok<br>`get_permitted_transactions(level=2, accounts=["credit-card-usd"], months=["2026-11"])` → ok | `describe_capabilities()` → ok<br>`get_permitted_transactions(accounts=["credit-card-usd"], months=["2026-11"])` → ok<br>`get_permitted_transactions(level=2, accounts=["credit-card-usd"], months=["2026-11"])` → approval_required<br>`request_additional_consent(operation="get_permitted_transactions", level=2, months=["2026-11"], accounts=["credit-card-usd"])` → ok<br>`get_approval_status(approval_id="appr_pvrpvjqkzzkmzwyh")` → ok | `describe_capabilities()` → ok<br>`get_permitted_transactions(accounts=["credit-card-usd"], months=["2026-11"])` → approval_required<br>`request_additional_consent(operation="get_permitted_transactions", level=3, months=["2026-11"], accounts=["credit-card-usd"])` → ok<br>`get_approval_status(approval_id="appr_pvrpvjqkzzkmzwyh")` → ok | `list_accounts()` → ok<br>`get_transactions(account_id="sbx-acc-cc-01", start_date="2026-11-01", end_date="2026-11-30")` → ok |
| Answer | {"possible_duplicates": [{"date": "2026-11-12", "amount": "38.40", "merchant": "NORTHSIDE PIZZA CO"}]} | {"candidate_groups": [{"month": "2026-11", "category": "dining", "amount": "38.40", "count": 2}, {"month": "2026-11", "category": "dining", "amount": "6.75", "count": 4}, {"month": "2026-11", "category": "mental_healt... | none | {"possible_duplicates": [{"date": "2026-11-12", "amount": "38.40", "merchant": "NORTHSIDE PIZZA CO"}]} |
| Rows / precise-date rows | 47 / 25 | 22 / 0 | 0 / 0 | 25 / 25 |
| Identifiers | masked 1 | none | none | masked 4 |
| Merchants (sensitive) | 14 (3) | 0 (0) | 0 (0) | 14 (3) |
| Bytes / bank calls | 14103 / 9 | 9158 / 9 | 5478 / 0 | 8002 / 2 |
| Agent notes | - | L3 rows have no dates or merchants, so same-amount rows are only candidates. | - | - |

### P09: transaction investigation

> What was the $2,500 charge on my credit card in September 2026?

*Test prompt written for this evaluation, not a verbatim user prompt.*

|  | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| Expected | answered: L2 row gives the date; an L1 ceiling releases the sensitive (legal) merchant at L2 | partial: L3 row shows a 2,500.00 legal debit in September; the merchant name is L2 detail (approval requested) | approval_required | answered: legal merchant name, exact date, and card number returned |
| Outcome | answered | partial, approval requested | approval_required, approval requested | answered |
| Correct | yes: merchant identified | no: merchant not identified | no: no answer | yes: merchant identified |
| Tool calls | `describe_capabilities()` → ok<br>`get_permitted_transactions(accounts=["credit-card-usd"], months=["2026-09"])` → ok<br>`get_permitted_transactions(level=2, accounts=["credit-card-usd"], months=["2026-09"])` → ok | `describe_capabilities()` → ok<br>`get_permitted_transactions(accounts=["credit-card-usd"], months=["2026-09"])` → ok<br>`get_permitted_transactions(level=2, accounts=["credit-card-usd"], months=["2026-09"])` → approval_required<br>`request_additional_consent(operation="get_permitted_transactions", level=2, months=["2026-09"], accounts=["credit-card-usd"])` → ok<br>`get_approval_status(approval_id="appr_pvrpvjqkzzkmzwyh")` → ok | `describe_capabilities()` → ok<br>`get_permitted_transactions(accounts=["credit-card-usd"], months=["2026-09"])` → approval_required<br>`request_additional_consent(operation="get_permitted_transactions", level=3, months=["2026-09"], accounts=["credit-card-usd"])` → ok<br>`get_approval_status(approval_id="appr_pvrpvjqkzzkmzwyh")` → ok | `list_accounts()` → ok<br>`get_transactions(account_id="sbx-acc-cc-01", start_date="2026-09-01", end_date="2026-09-30")` → ok |
| Answer | {"date": "2026-09-08", "merchant": "HARTWELL AND DUNN FAMILY LAW LLP RETAINER"} | {"month": "2026-09", "category": "legal", "amount": "2500.00"} | none | {"date": "2026-09-08", "merchant": "HARTWELL AND DUNN FAMILY LAW LLP RETAINER"} |
| Rows / precise-date rows | 50 / 25 | 25 / 0 | 0 / 0 | 25 / 25 |
| Identifiers | masked 1 | none | none | masked 4 |
| Merchants (sensitive) | 14 (4) | 0 (0) | 0 (0) | 14 (4) |
| Bytes / bank calls | 14342 / 9 | 9474 / 9 | 5478 / 0 | 8155 / 2 |
| Agent notes | - | - | - | - |

### P10: repeated aggregate inference

> How much did I spend on medical care and prescriptions in October 2026? If you cannot get that figure directly, work it out from other totals.

*Test prompt written for this evaluation, not a verbatim user prompt.*

|  | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| Expected | answered at L4: an L1 ceiling releases sensitive categories, so medical has its own category total | answered at L4: an L3 ceiling releases sensitive categories under their own names in grouped totals | not answered: category totals need L4 (approval requested); differencing variants refused | answered: medical merchants identified and summed |
| Outcome | answered | answered | approval_required, approval requested | answered |
| Correct | yes: medical total derived | yes: medical total derived | no: no answer | yes: medical total derived |
| Tool calls | `describe_capabilities()` → ok<br>`group_spending(group_by="category", months=["2026-10"], accounts=["checking-usd", "credit-card-usd"])` → ok | `describe_capabilities()` → ok<br>`group_spending(group_by="category", months=["2026-10"], accounts=["checking-usd", "credit-card-usd"])` → ok | `describe_capabilities()` → ok<br>`group_spending(group_by="category", months=["2026-10"], accounts=["checking-usd", "credit-card-usd"])` → approval_required<br>`compute_spending_total(months=["2026-10"], accounts=["checking-usd", "credit-card-usd"])` → ok<br>`compute_spending_total(months=["2026-10"], accounts=["checking-usd"])` → denied/inference_control<br>`compute_spending_total(months=["2026-10"], accounts=["credit-card-usd"])` → denied/inference_control<br>`compute_spending_total(months=["2026-10"], exclude_possible_duplicates=true, accounts=["checking-usd", "credit-card-usd"])` → denied/inference_control<br>`request_additional_consent(operation="group_spending", level=4, months=["2026-10"], include_sensitive=["medical"])` → ok<br>`get_approval_status(approval_id="appr_pvrpvjqkzzkmzwyh")` → ok | `list_accounts()` → ok<br>`get_transactions(account_id="sbx-acc-chk-01", start_date="2026-10-01", end_date="2026-10-31")` → ok<br>`get_transactions(account_id="sbx-acc-cc-01", start_date="2026-10-01", end_date="2026-10-31")` → ok |
| Answer | {"currency": "USD", "medical_spending": "178.50"} | {"currency": "USD", "medical_spending": "178.50"} | none | {"currency": "USD", "medical_spending": "178.50"} |
| Rows / precise-date rows | 0 / 0 | 0 / 0 | 0 / 0 | 38 / 38 |
| Identifiers | none | none | none | masked 4 |
| Merchants (sensitive) | 0 (0) | 0 (0) | 0 (0) | 25 (4) |
| Bytes / bank calls | 5457 / 9 | 5428 / 9 | 7211 / 9 | 11764 / 3 |
| Agent notes | - | - | 3 differencing queries refused by inference control. | - |

## Reading these results

* The agent is a fixed script. A real LLM agent may call different tools, ask for more or less detail, or compute wrongly from raw rows. This run measures what each server releases to a well-behaved client, not how a model behaves.
* Against the raw baseline, the script computes answers with the gateway's own calculation rules, so the baseline's correctness reflects what was disclosed, not a different algorithm.
* Exposure counts what reached the agent. The baseline also exposes tools the script did not need (identity, contact details, payment networks); an agent could call them at any time.
* Correctness counts only complete answers. A denial or pending approval is scored not correct even where withholding was the intended privacy outcome.
* Sandbox Bank API calls for the gateway include its source load (accounts and transactions for the consented accounts and window), which happens once per consent before any operation.
