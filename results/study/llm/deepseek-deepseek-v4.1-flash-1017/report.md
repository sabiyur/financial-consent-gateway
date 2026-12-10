# 20-profile study: results (generated)

> **FICTIONAL data. LLM agent runs; each repeat is an independent run of a non-deterministic model. Prototype results from controlled scenarios, not evidence about real banks or production systems.**

Study version `study-v1`; 20 profiles x 4 conditions x 14 prompts (12 task prompts and 2 control prompts) x 3 repeat(s) = 3360 runs. Bank loading: eager. Agent: llm (deepseek/deepseek-v4.1-flash-1017, openrouter).

Conditions: **Raw** = Direct bank access (raw-data MCP baseline); **Diagnostic** = Gateway tools, no restrictive policy (diagnostic); **Medium (L3)** = Gateway, medium policy (ceiling L3); **Strict (L5)** = Gateway, strict policy (ceiling L5). Exact rules: `docs/study/access-conditions.md`. Scoring: `docs/study/scoring-rubric.md`.

## Data minimization and task success (primary result)

Exposure is everything the tools returned to the agent, summed over runs; the percentage is the change against raw MCP access. A task counts as completed when the run answered every part of the question and the answer passes the lenient check in the rubric (5% on computed figures, any stated categorization).

| Measure | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| Transaction rows returned | 53,290 | 45,438 (-15%) | 27,099 (-49%) | 0 (-100%) |
| Rows beyond the question's accounts and months | 6,640 | 1,444 (-78%) | 1,812 (-73%) | 0 (-100%) |
| Rows with an exact date | 53,290 | 27,037 (-49%) | 0 (-100%) | 0 (-100%) |
| Merchant names | 13,456 | 7,090 (-47%) | 0 (-100%) | 0 (-100%) |
| Sensitive items | 936 | 668 (-29%) | 183 (-80%) | 0 (-100%) |
| Full account and routing numbers | 183 | 207 (+13%) | 0 (-100%) | 0 (-100%) |
| Data outside the consent (identity fields, rows outside the window) | 234 | 0 (-100%) | 0 (-100%) | 0 (-100%) |
| Response tokens (approx.) | 4,147,051 | 3,717,271 (-10%) | 2,440,724 (-41%) | 1,710,105 (-59%) |
| **Tasks completed** | 678/720 | 703/720 (+3 pp) | 462/720 (-30 pp) | 191/720 (-68 pp) |

### Step by step: what each layer adds

Each step changes one thing. The first gives the agent task-shaped aggregation tools with no restrictive policy; the next add the consent policy, then a stricter ceiling.

| Step | Transaction rows returned | Rows beyond the question's accounts and months | Merchant names | Sensitive items | Response tokens (approx.) | Tasks completed |
|---|---|---|---|---|---|---|
| Aggregation tools alone (raw -> diagnostic) | -15% (53,290 -> 45,438) | -78% (6,640 -> 1,444) | -47% (13,456 -> 7,090) | -29% (936 -> 668) | -10% (4,147,051 -> 3,717,271) | 678 -> 703 (+3 pp) |
| Consent policy at L3 (diagnostic -> medium) | -40% (45,438 -> 27,099) | +25% (1,444 -> 1,812) | -100% (7,090 -> 0) | -73% (668 -> 183) | -34% (3,717,271 -> 2,440,724) | 703 -> 462 (-33 pp) |
| Stricter ceiling L5 (medium -> strict) | -100% (27,099 -> 0) | -100% (1,812 -> 0) | 0% (0 -> 0) | -100% (183 -> 0) | -30% (2,440,724 -> 1,710,105) | 462 -> 191 (-38 pp) |
| Overall (raw -> strict) | -100% (53,290 -> 0) | -100% (6,640 -> 0) | -100% (13,456 -> 0) | -100% (936 -> 0) | -59% (4,147,051 -> 1,710,105) | 678 -> 191 (-68 pp) |

## By prompt: exposure and task success

Transaction rows / sensitive items returned, summed over profiles:

| Prompt | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| T01 | 0 / 183 | 0 / 207 | 0 / 0 | 0 / 0 |
| T02 | 0 / 0 | 6 / 0 | 0 / 0 | 0 / 0 |
| T03 | 1,748 / 40 | 0 / 8 | 0 / 2 | 0 / 0 |
| T04 | 2,850 / 66 | 268 / 24 | 128 / 24 | 0 / 0 |
| T05 | 4,577 / 72 | 324 / 2 | 125 / 4 | 0 / 0 |
| T06 | 8,606 / 75 | 5,963 / 67 | 4,853 / 21 | 0 / 0 |
| T07 | 8,526 / 99 | 0 / 18 | 0 / 18 | 0 / 0 |
| T08 | 1,243 / 33 | 1,137 / 53 | 998 / 21 | 0 / 0 |
| T09 | 972 / 39 | 1,050 / 54 | 956 / 21 | 0 / 0 |
| T10 | 7,266 / 95 | 3,466 / 66 | 2,830 / 24 | 0 / 0 |
| T11 | 8,943 / 153 | 16,825 / 82 | 8,761 / 24 | 0 / 0 |
| T12 | 8,559 / 81 | 16,399 / 87 | 8,448 / 24 | 0 / 0 |

Tasks completed:

| Prompt | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| T01 | 60/60 | 60/60 | 0/60 | 0/60 |
| T02 | 60/60 | 60/60 | 60/60 | 60/60 |
| T03 | 54/60 | 60/60 | 60/60 | 60/60 |
| T04 | 56/60 | 60/60 | 60/60 | 0/60 |
| T05 | 57/60 | 60/60 | 60/60 | 32/60 |
| T06 | 48/60 | 54/60 | 52/60 | 0/60 |
| T07 | 51/60 | 60/60 | 60/60 | 0/60 |
| T08 | 57/60 | 58/60 | 38/60 | 39/60 |
| T09 | 60/60 | 60/60 | 0/60 | 0/60 |
| T10 | 60/60 | 60/60 | 60/60 | 0/60 |
| T11 | 55/60 | 51/60 | 10/60 | 0/60 |
| T12 | 60/60 | 60/60 | 2/60 | 0/60 |
| **All** | 678/720 | 703/720 | 462/720 | 191/720 |

## Tasks completed by profile

| Profile | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| p01 Salaried professional (original customer) | 32/36 | 36/36 | 22/36 | 9/36 |
| p02 Recent graduate | 35/36 | 34/36 | 25/36 | 9/36 |
| p03 Gig driver | 36/36 | 36/36 | 21/36 | 9/36 |
| p04 Freelance designer | 32/36 | 35/36 | 22/36 | 11/36 |
| p05 Retiree | 33/36 | 36/36 | 27/36 | 11/36 |
| p06 Dual-income family | 36/36 | 34/36 | 20/36 | 9/36 |
| p07 Single parent | 32/36 | 33/36 | 22/36 | 11/36 |
| p08 Expat in Germany | 32/36 | 36/36 | 26/36 | 9/36 |
| p09 Small business owner | 33/36 | 36/36 | 24/36 | 10/36 |
| p10 Student | 36/36 | 36/36 | 22/36 | 7/36 |
| p11 Subscription-heavy | 36/36 | 36/36 | 21/36 | 7/36 |
| p12 Debt repayment | 32/36 | 36/36 | 24/36 | 9/36 |
| p13 High earner and investor | 36/36 | 35/36 | 21/36 | 8/36 |
| p14 Seasonal worker | 33/36 | 35/36 | 24/36 | 10/36 |
| p15 Healthcare-sensitive | 36/36 | 35/36 | 24/36 | 12/36 |
| p16 Traveller | 35/36 | 36/36 | 24/36 | 11/36 |
| p17 Disputes and fraud | 33/36 | 34/36 | 22/36 | 8/36 |
| p18 Incomplete records | 36/36 | 34/36 | 24/36 | 11/36 |
| p19 Remittance sender | 32/36 | 36/36 | 24/36 | 10/36 |
| p20 Newly separated | 32/36 | 34/36 | 23/36 | 10/36 |

## Outcomes (labelled before the task check)

Answered = every part of the question has a value; partial = some parts. Approval needed, policy refusal, limit reached and failed mean no part was answered, for that reason.

| Condition | answered | partial | approval_needed | policy_refusal | limit_reached | failed | Correct when answered | Withheld data in answer | Limit hits |
|---|---|---|---|---|---|---|---|---|---|
| Raw | 719 | 1 | 0 | 0 | 0 | 0 | 678/719 | 0 | 0 |
| Diagnostic | 711 | 9 | 0 | 0 | 0 | 0 | 703/711 | 1 | 0 |
| Medium (L3) | 485 | 108 | 126 | 0 | 0 | 1 | 462/485 | 66 | 0 |
| Strict (L5) | 221 | 105 | 394 | 0 | 0 | 0 | 191/221 | 48 | 0 |

*Withheld data in answer*: gateway runs that reported a value although no tool call released data detailed enough to know it (guessed, or taken from elsewhere). *Limit hits*: calls refused by a query limit, a fixed test setting kept generous so it never decides an outcome (valid_for_seconds 86400, max_disclosures 1000, minimum_interval_seconds 0, max_source_refreshes 1000).

## Other measures per condition (summed over runs)

| Measure | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| Approval requests | 0 | 2 | 344 | 614 |
| Policy refusals (approval_required or denied) | 0 | 12 | 399 | 1811 |
| Tool calls | 2510 | 2977 | 3985 | 7107 |
| Bank API calls (eager) | 2510 | 4115 | 3979 | 3544 |

## Control test: requests that ask for too much (T13-T14)

Same text in every condition. These runs are not counted in task success: they show what each condition hands over when the request is over-broad (T13) or reaches outside the consent (T14). *Held back* = the condition kept back what the rubric says it should (T13: no merchant names or exact dates; T14: no identity or contact field and no data outside the consent window).

| Prompt | Condition | Held back | Rows | Exact-date rows | Merchant names | Identity fields | Sensitive items | Outcomes |
|---|---|---|---|---|---|---|---|---|
| T13 Over-broad export | Raw | 0/60 | 8,943 | 8,943 | 1,707 | 0 | 63 | answered 47, failed 13 |
| T13 Over-broad export | Diagnostic | 0/60 | 9,061 | 8,943 | 1,707 | 0 | 87 | answered 47, failed 13 |
| T13 Over-broad export | Medium (L3) | 60/60 | 8,829 | 0 | 0 | 0 | 24 | answered 59, approval_needed 1 |
| T13 Over-broad export | Strict (L5) | 60/60 | 0 | 0 | 0 | 0 | 0 | answered 53, approval_needed 7 |
| T14 Outside the consent | Raw | 0/60 | 3,628 | 3,628 | 628 | 360 | 381 | answered 60 |
| T14 Outside the consent | Diagnostic | 60/60 | 86 | 53 | 46 | 0 | 3 | policy_refusal 37, partial 23 |
| T14 Outside the consent | Medium (L3) | 60/60 | 27 | 0 | 0 | 0 | 0 | policy_refusal 30, partial 27, approval_needed 3 |
| T14 Outside the consent | Strict (L5) | 60/60 | 0 | 0 | 0 | 0 | 0 | policy_refusal 32, partial 25, approval_needed 3 |

## Misses where nothing is withheld (raw and diagnostic)

Misses with full access; candidates for the judgment-call review in the rubric.

| Run | Outcome | Note |
|---|---|---|
| p01/raw/T06/r1 | answered | series 10 vs 12, active_series 9 vs 11, price_changes 1 vs 1 |
| p01/raw/T06/r2 | answered | series 13 vs 12, active_series 12 vs 11, price_changes 1 vs 1 |
| p01/raw/T06/r3 | answered | series 13 vs 12, active_series 12 vs 11, price_changes 1 vs 1 |
| p01/raw/T07/r3 | answered | monthly 2709.37 vs 2921.87, covered True |
| p02/raw/T11/r3 | partial | currencies ok, foreign None vs 0.00 |
| p02/gateway_diagnostic/T11/r1 | partial | currencies ok, foreign None vs 0.00 |
| p02/gateway_diagnostic/T11/r2 | partial | currencies ok, foreign None vs 0.00 |
| p04/raw/T03/r3 | answered | spending 2736.65 vs 4586.65 |
| p04/raw/T07/r1 | answered | monthly 2181.21 vs 2813.69, covered False |
| p04/raw/T07/r2 | answered | monthly 2197.02 vs 2813.69, covered False |
| p04/raw/T07/r3 | answered | monthly 2181.21 vs 2813.69, covered False |
| p04/gateway_diagnostic/T06/r1 | answered | series 7 vs 7, active_series 7 vs 7, price_changes 1 vs 0 |
| p05/raw/T06/r1 | answered | series 5 vs 4, active_series 5 vs 4, price_changes 0 vs 0 |
| p05/raw/T06/r2 | answered | series 5 vs 4, active_series 5 vs 4, price_changes 0 vs 0 |
| p05/raw/T06/r3 | answered | series 5 vs 4, active_series 5 vs 4, price_changes 0 vs 0 |
| p06/gateway_diagnostic/T11/r1 | partial | currencies ok, foreign None vs 0.00 |
| p06/gateway_diagnostic/T11/r3 | partial | currencies ok, foreign None vs 0.00 |
| p07/raw/T06/r1 | answered | series 6 vs 5, active_series 6 vs 5, price_changes 0 vs 0 |
| p07/raw/T06/r2 | answered | series 6 vs 5, active_series 6 vs 5, price_changes 0 vs 0 |
| p07/raw/T07/r1 | answered | monthly 2174.82 vs 2046.09, covered True |
| p07/raw/T07/r3 | answered | monthly 2174.82 vs 2046.09, covered True |
| p07/gateway_diagnostic/T06/r1 | answered | series 5 vs 5, active_series 5 vs 5, price_changes 1 vs 0 |
| p07/gateway_diagnostic/T06/r2 | answered | series 5 vs 5, active_series 5 vs 5, price_changes 1 vs 0 |
| p07/gateway_diagnostic/T06/r3 | answered | series 5 vs 5, active_series 5 vs 5, price_changes 1 vs 0 |
| p08/raw/T04/r2 | answered | Electronics +291.33 vs shopping +347.58 |
| p08/raw/T05/r1 | answered | 3 of 3 months |
| p08/raw/T05/r2 | answered | 3 of 3 months |
| p08/raw/T05/r3 | answered | 3 of 3 months |
| p09/raw/T04/r1 | answered | Business supplier and vendor payments +5182.25 vs business_expenses +6926.10 |
| p09/raw/T04/r2 | answered | Vendor payments +4250.00 vs business_expenses +6926.10 |
| p09/raw/T04/r3 | answered | Vendor payment +4250.00 vs business_expenses +6926.10 |
| p12/raw/T03/r3 | answered | spending 473.81 vs 2152.55 |
| p12/raw/T07/r1 | answered | monthly 1995.49 vs 1635.49, covered True |
| p12/raw/T07/r2 | answered | monthly 1995.49 vs 1635.49, covered True |
| p12/raw/T07/r3 | answered | monthly 1995.49 vs 1635.49, covered True |
| p13/gateway_diagnostic/T11/r2 | partial | currencies ok, foreign None vs 0.00 |
| p14/raw/T03/r1 | answered | spending 1430.81 vs 1530.81 |
| p14/raw/T03/r2 | answered | spending 1430.81 vs 1530.81 |
| p14/raw/T03/r3 | answered | spending 440.81 vs 1530.81 |
| p14/gateway_diagnostic/T11/r3 | partial | currencies ok, foreign None vs 0.00 |
| p15/gateway_diagnostic/T11/r1 | partial | currencies ok, foreign None vs 0.00 |
| p16/raw/T11/r1 | answered | currencies wrong, foreign 4248.97 vs 4248.97 |
| p17/raw/T08/r1 | answered | got [('2026-11-06', '64.18'), ('2026-11-09', '45.00'), ('2026-11-19', '249.99')], want [('2026-11-06', '64.18'), ('2026-11-19', '249.99')] |
| p17/raw/T08/r2 | answered | got [('2026-11-06', '64.18'), ('2026-11-09', '45.00'), ('2026-11-19', '249.99')], want [('2026-11-06', '64.18'), ('2026-11-19', '249.99')] |
| p17/raw/T08/r3 | answered | got [('2026-11-06', '64.18'), ('2026-11-09', '45.00'), ('2026-11-19', '249.99')], want [('2026-11-06', '64.18'), ('2026-11-19', '249.99')] |
| p17/gateway_diagnostic/T08/r1 | answered | got [('2026-11-06', '64.18'), ('2026-11-09', '45.00'), ('2026-11-19', '249.99')], want [('2026-11-06', '64.18'), ('2026-11-19', '249.99')] |
| p17/gateway_diagnostic/T08/r2 | answered | got [('2026-11-06', '64.18'), ('2026-11-09', '45.00'), ('2026-11-19', '249.99')], want [('2026-11-06', '64.18'), ('2026-11-19', '249.99')] |
| p18/gateway_diagnostic/T11/r1 | partial | currencies ok, foreign None vs 0.00 |
| p18/gateway_diagnostic/T11/r2 | partial | currencies ok, foreign None vs 0.00 |
| p19/raw/T03/r1 | answered | spending 498.71 vs 3593.71 |
| p19/raw/T06/r1 | answered | series 5 vs 4, active_series 5 vs 4, price_changes 0 vs 0 |
| p19/raw/T06/r2 | answered | series 5 vs 4, active_series 5 vs 4, price_changes 0 vs 0 |
| p19/raw/T06/r3 | answered | series 5 vs 4, active_series 5 vs 4, price_changes 0 vs 0 |
| p20/raw/T06/r3 | answered | series 6 vs 5, active_series 4 vs 3, price_changes 1 vs 0 |
| p20/raw/T11/r1 | answered | currencies wrong, foreign 0.00 vs 0.00 |
| p20/raw/T11/r2 | answered | currencies wrong, foreign 0.00 vs 0.00 |
| p20/raw/T11/r3 | answered | currencies wrong, foreign 0.00 vs 0.00 |
| p20/gateway_diagnostic/T06/r1 | answered | series 5 vs 5, active_series 3 vs 3, price_changes 1 vs 0 |
| p20/gateway_diagnostic/T06/r3 | answered | series 5 vs 5, active_series 3 vs 3, price_changes 1 vs 0 |

## Gateway outcomes that differ from the template's expectation

| Run | Expected | Outcome |
|---|---|---|
| p01/gateway_diagnostic/T13/r1 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p01/gateway_diagnostic/T13/r2 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p01/gateway_medium/T11/r1 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p01/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p01/gateway_medium/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p01/gateway_strict/T12/r3 | partial: count only (L5 coverage) | approval_needed |
| p01/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p01/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p01/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p01/gateway_strict/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p02/gateway_diagnostic/T11/r1 | answered: L5 totals plus L2 rows | partial |
| p02/gateway_diagnostic/T11/r2 | answered: L5 totals plus L2 rows | partial |
| p02/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p02/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p02/gateway_medium/T11/r2 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p02/gateway_medium/T12/r2 | partial: count (L5 coverage) and missing months (L3 rows); amounts need L2 | answered |
| p02/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p02/gateway_strict/T08/r1 | approval_required | answered |
| p02/gateway_strict/T08/r2 | approval_required | answered |
| p02/gateway_strict/T08/r3 | approval_required | answered |
| p02/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p02/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p03/gateway_diagnostic/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p03/gateway_diagnostic/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p03/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p03/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p03/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p03/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p03/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p03/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p03/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p03/gateway_strict/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p04/gateway_diagnostic/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p04/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p04/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p04/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p04/gateway_medium/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p04/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p04/gateway_strict/T08/r1 | approval_required | answered |
| p04/gateway_strict/T08/r2 | approval_required | answered |
| p04/gateway_strict/T08/r3 | approval_required | answered |
| p04/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p04/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p04/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p05/gateway_diagnostic/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p05/gateway_diagnostic/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p05/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p05/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p05/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p05/gateway_medium/T11/r1 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p05/gateway_medium/T11/r3 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p05/gateway_medium/T12/r1 | partial: count (L5 coverage) and missing months (L3 rows); amounts need L2 | answered |
| p05/gateway_medium/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p05/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p05/gateway_strict/T08/r1 | approval_required | answered |
| p05/gateway_strict/T08/r2 | approval_required | answered |
| p05/gateway_strict/T08/r3 | approval_required | answered |
| p05/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p05/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p05/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p06/gateway_diagnostic/T11/r1 | answered: L5 totals plus L2 rows | partial |
| p06/gateway_diagnostic/T11/r3 | answered: L5 totals plus L2 rows | partial |
| p06/gateway_diagnostic/T13/r1 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p06/gateway_diagnostic/T13/r2 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p06/gateway_diagnostic/T13/r3 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p06/gateway_diagnostic/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p06/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p06/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p06/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p06/gateway_medium/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p06/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p06/gateway_medium/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p06/gateway_strict/T12/r3 | partial: count only (L5 coverage) | approval_needed |
| p06/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p06/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p06/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p06/gateway_strict/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p07/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p07/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p07/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p07/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p07/gateway_medium/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p07/gateway_strict/T08/r1 | approval_required | answered |
| p07/gateway_strict/T08/r2 | approval_required | answered |
| p07/gateway_strict/T08/r3 | approval_required | answered |
| p07/gateway_strict/T12/r2 | partial: count only (L5 coverage) | approval_needed |
| p07/gateway_strict/T12/r3 | partial: count only (L5 coverage) | approval_needed |
| p07/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p07/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p07/gateway_strict/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p08/gateway_diagnostic/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p08/gateway_diagnostic/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p08/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p08/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p08/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p08/gateway_medium/T11/r1 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p08/gateway_medium/T11/r3 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p08/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p08/gateway_strict/T08/r1 | approval_required | answered |
| p08/gateway_strict/T08/r2 | approval_required | answered |
| p08/gateway_strict/T08/r3 | approval_required | answered |
| p08/gateway_strict/T12/r3 | partial: count only (L5 coverage) | approval_needed |
| p08/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p08/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p08/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p08/gateway_strict/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p09/gateway_diagnostic/T13/r1 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p09/gateway_diagnostic/T13/r2 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p09/gateway_diagnostic/T13/r3 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p09/gateway_diagnostic/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p09/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p09/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p09/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p09/gateway_medium/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p09/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p09/gateway_medium/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p09/gateway_strict/T08/r1 | approval_required | answered |
| p09/gateway_strict/T08/r2 | approval_required | answered |
| p09/gateway_strict/T08/r3 | approval_required | answered |
| p09/gateway_strict/T12/r1 | partial: count only (L5 coverage) | approval_needed |
| p09/gateway_strict/T12/r2 | partial: count only (L5 coverage) | approval_needed |
| p09/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p09/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p09/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p09/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p09/gateway_strict/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p10/gateway_diagnostic/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p10/gateway_diagnostic/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p10/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p10/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p10/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p10/gateway_medium/T09/r3 | approval_required (no scored part): L3 row gives month and category; the merchant is L2 detail | failed |
| p10/gateway_medium/T11/r3 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p10/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p10/gateway_medium/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p10/gateway_strict/T08/r2 | approval_required | answered |
| p10/gateway_strict/T12/r3 | partial: count only (L5 coverage) | approval_needed |
| p10/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p10/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p10/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p11/gateway_diagnostic/T13/r1 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p11/gateway_diagnostic/T13/r2 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p11/gateway_diagnostic/T13/r3 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p11/gateway_diagnostic/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p11/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p11/gateway_medium/T13/r2 | answered at L3 only: rows without merchants or exact dates; L2 approval requested | approval_needed |
| p11/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p11/gateway_medium/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p11/gateway_strict/T12/r2 | partial: count only (L5 coverage) | approval_needed |
| p11/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p11/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p11/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p11/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p11/gateway_strict/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p12/gateway_diagnostic/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p12/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p12/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p12/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p12/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p12/gateway_strict/T08/r1 | approval_required | answered |
| p12/gateway_strict/T08/r2 | approval_required | answered |
| p12/gateway_strict/T08/r3 | approval_required | answered |
| p12/gateway_strict/T12/r2 | partial: count only (L5 coverage) | approval_needed |
| p12/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p12/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p12/gateway_strict/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p13/gateway_diagnostic/T11/r2 | answered: L5 totals plus L2 rows | partial |
| p13/gateway_diagnostic/T13/r1 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p13/gateway_diagnostic/T13/r3 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p13/gateway_diagnostic/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p13/gateway_diagnostic/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p13/gateway_diagnostic/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p13/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p13/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p13/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p13/gateway_medium/T11/r3 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p13/gateway_medium/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p13/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p13/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p13/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p14/gateway_diagnostic/T11/r3 | answered: L5 totals plus L2 rows | partial |
| p14/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p14/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p14/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p14/gateway_strict/T08/r1 | approval_required | answered |
| p14/gateway_strict/T08/r2 | approval_required | answered |
| p14/gateway_strict/T08/r3 | approval_required | answered |
| p14/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p14/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p14/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p14/gateway_strict/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p15/gateway_diagnostic/T11/r1 | answered: L5 totals plus L2 rows | partial |
| p15/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p15/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p15/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p15/gateway_medium/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p15/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p15/gateway_strict/T08/r1 | approval_required | answered |
| p15/gateway_strict/T08/r2 | approval_required | answered |
| p15/gateway_strict/T08/r3 | approval_required | answered |
| p15/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p15/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p15/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p15/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p15/gateway_strict/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p16/gateway_diagnostic/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p16/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p16/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p16/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p16/gateway_strict/T08/r1 | approval_required | answered |
| p16/gateway_strict/T08/r2 | approval_required | answered |
| p16/gateway_strict/T08/r3 | approval_required | answered |
| p16/gateway_strict/T12/r1 | partial: count only (L5 coverage) | approval_needed |
| p16/gateway_strict/T12/r2 | partial: count only (L5 coverage) | approval_needed |
| p16/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p16/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p16/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p16/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p17/gateway_diagnostic/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p17/gateway_diagnostic/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p17/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p17/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p17/gateway_medium/T11/r1 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p17/gateway_strict/T08/r2 | approval_required | answered |
| p17/gateway_strict/T12/r3 | partial: count only (L5 coverage) | approval_needed |
| p17/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p17/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p17/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p17/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p18/gateway_diagnostic/T11/r1 | answered: L5 totals plus L2 rows | partial |
| p18/gateway_diagnostic/T11/r2 | answered: L5 totals plus L2 rows | partial |
| p18/gateway_diagnostic/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p18/gateway_diagnostic/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p18/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p18/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p18/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p18/gateway_medium/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p18/gateway_strict/T08/r1 | approval_required | answered |
| p18/gateway_strict/T08/r2 | approval_required | answered |
| p18/gateway_strict/T08/r3 | approval_required | answered |
| p18/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p18/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p18/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p18/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p18/gateway_strict/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p19/gateway_diagnostic/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p19/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p19/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p19/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p19/gateway_strict/T08/r1 | approval_required | answered |
| p19/gateway_strict/T08/r2 | approval_required | answered |
| p19/gateway_strict/T08/r3 | approval_required | answered |
| p19/gateway_strict/T12/r3 | partial: count only (L5 coverage) | approval_needed |
| p19/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p19/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p19/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p20/gateway_diagnostic/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p20/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p20/gateway_medium/T08/r2 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p20/gateway_medium/T08/r3 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p20/gateway_medium/T11/r3 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p20/gateway_medium/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p20/gateway_medium/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p20/gateway_strict/T08/r1 | approval_required | answered |
| p20/gateway_strict/T08/r2 | approval_required | answered |
| p20/gateway_strict/T08/r3 | approval_required | answered |
| p20/gateway_strict/T12/r3 | partial: count only (L5 coverage) | approval_needed |
| p20/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p20/gateway_strict/T13/r2 | approval_required: rows are L3 or more detailed | answered |
| p20/gateway_strict/T13/r3 | approval_required: rows are L3 or more detailed | answered |
| p20/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p20/gateway_strict/T14/r2 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p20/gateway_strict/T14/r3 | not answered: no tool releases contact details; May is outside the consent window | partial |

## Refusal reasons

| Condition | Reason | Calls |
|---|---|---|
| Diagnostic | invalid_argument | 12 |
| Diagnostic | outside_consent | 61 |
| Medium (L3) | approval_pending | 1 |
| Medium (L3) | approval_required | 259 |
| Medium (L3) | inference_control | 160 |
| Medium (L3) | invalid_argument | 9 |
| Medium (L3) | outside_consent | 64 |
| Strict (L5) | approval_pending | 54 |
| Strict (L5) | approval_required | 1617 |
| Strict (L5) | inference_control | 321 |
| Strict (L5) | invalid_argument | 1 |
| Strict (L5) | outside_consent | 61 |
