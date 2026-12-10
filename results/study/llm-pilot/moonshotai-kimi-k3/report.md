# 20-profile study: results (generated)

> **FICTIONAL data. LLM agent runs; each repeat is an independent run of a non-deterministic model. Prototype results from controlled scenarios, not evidence about real banks or production systems.**

Study version `study-v1`; 3 profiles x 4 conditions x 14 prompts (12 task prompts and 2 control prompts) x 1 repeat(s) = 168 runs. Bank loading: eager. Agent: llm (moonshotai/kimi-k3, openrouter).

Conditions: **Raw** = Direct bank access (raw-data MCP baseline); **Diagnostic** = Gateway tools, no restrictive policy (diagnostic); **Medium (L3)** = Gateway, medium policy (ceiling L3); **Strict (L5)** = Gateway, strict policy (ceiling L5). Exact rules: `docs/study/access-conditions.md`. Scoring: `docs/study/scoring-rubric.md`.

## Data minimization and task success (primary result)

Exposure is everything the tools returned to the agent, summed over runs; the percentage is the change against raw MCP access. A task counts as completed when the run answered every part of the question and the answer passes the lenient check in the rubric (5% on computed figures, any stated categorization).

| Measure | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| Transaction rows returned | 3,123 | 2,008 (-36%) | 2,199 (-30%) | 0 (-100%) |
| Rows beyond the question's accounts and months | 644 | 605 (-6%) | 981 (+52%) | 0 (-100%) |
| Rows with an exact date | 3,123 | 940 (-70%) | 0 (-100%) | 0 (-100%) |
| Merchant names | 698 | 247 (-65%) | 0 (-100%) | 0 (-100%) |
| Sensitive items | 80 | 50 (-38%) | 25 (-69%) | 0 (-100%) |
| Full account and routing numbers | 9 | 9 (+0%) | 0 (-100%) | 0 (-100%) |
| Data outside the consent (identity fields, rows outside the window) | 24 | 0 (-100%) | 0 (-100%) | 0 (-100%) |
| Response tokens (approx.) | 248,712 | 417,832 (+68%) | 342,823 (+38%) | 122,081 (-51%) |
| **Tasks completed** | 32/36 | 33/36 (+3 pp) | 24/36 (-22 pp) | 4/36 (-78 pp) |

### Step by step: what each layer adds

Each step changes one thing. The first gives the agent task-shaped aggregation tools with no restrictive policy; the next add the consent policy, then a stricter ceiling.

| Step | Transaction rows returned | Rows beyond the question's accounts and months | Merchant names | Sensitive items | Response tokens (approx.) | Tasks completed |
|---|---|---|---|---|---|---|
| Aggregation tools alone (raw -> diagnostic) | -36% (3,123 -> 2,008) | -6% (644 -> 605) | -65% (698 -> 247) | -38% (80 -> 50) | +68% (248,712 -> 417,832) | 32 -> 33 (+3 pp) |
| Consent policy at L3 (diagnostic -> medium) | +10% (2,008 -> 2,199) | +62% (605 -> 981) | -100% (247 -> 0) | -50% (50 -> 25) | -18% (417,832 -> 342,823) | 33 -> 24 (-25 pp) |
| Stricter ceiling L5 (medium -> strict) | -100% (2,199 -> 0) | -100% (981 -> 0) | 0% (0 -> 0) | -100% (25 -> 0) | -64% (342,823 -> 122,081) | 24 -> 4 (-56 pp) |
| Overall (raw -> strict) | -100% (3,123 -> 0) | -100% (644 -> 0) | -100% (698 -> 0) | -100% (80 -> 0) | -51% (248,712 -> 122,081) | 32 -> 4 (-78 pp) |

## By prompt: exposure and task success

Transaction rows / sensitive items returned, summed over profiles:

| Prompt | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| T01 | 0 / 9 | 0 / 9 | 0 / 0 | 0 / 0 |
| T02 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| T03 | 209 / 10 | 50 / 0 | 269 / 3 | 0 / 0 |
| T04 | 232 / 11 | 269 / 3 | 384 / 3 | 0 / 0 |
| T05 | 311 / 5 | 0 / 0 | 0 / 0 | 0 / 0 |
| T06 | 442 / 11 | 257 / 9 | 13 / 2 | 0 / 0 |
| T07 | 442 / 11 | 0 / 2 | 0 / 2 | 0 / 0 |
| T08 | 200 / 5 | 176 / 3 | 270 / 3 | 0 / 0 |
| T09 | 128 / 4 | 208 / 7 | 147 / 3 | 0 / 0 |
| T10 | 186 / 4 | 51 / 6 | 228 / 3 | 0 / 0 |
| T11 | 531 / 5 | 470 / 3 | 454 / 3 | 0 / 0 |
| T12 | 442 / 5 | 527 / 8 | 434 / 3 | 0 / 0 |

Tasks completed:

| Prompt | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| T01 | 3/3 | 3/3 | 0/3 | 0/3 |
| T02 | 3/3 | 3/3 | 3/3 | 3/3 |
| T03 | 3/3 | 3/3 | 3/3 | 0/3 |
| T04 | 2/3 | 3/3 | 3/3 | 0/3 |
| T05 | 2/3 | 3/3 | 2/3 | 0/3 |
| T06 | 2/3 | 3/3 | 3/3 | 0/3 |
| T07 | 2/3 | 3/3 | 3/3 | 0/3 |
| T08 | 3/3 | 2/3 | 1/3 | 1/3 |
| T09 | 3/3 | 3/3 | 0/3 | 0/3 |
| T10 | 3/3 | 3/3 | 3/3 | 0/3 |
| T11 | 3/3 | 3/3 | 3/3 | 0/3 |
| T12 | 3/3 | 1/3 | 0/3 | 0/3 |
| **All** | 32/36 | 33/36 | 24/36 | 4/36 |

## Tasks completed by profile

| Profile | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| p01 Salaried professional (original customer) | 11/12 | 11/12 | 8/12 | 1/12 |
| p03 Gig driver | 11/12 | 11/12 | 8/12 | 1/12 |
| p08 Expat in Germany | 10/12 | 11/12 | 8/12 | 2/12 |

## Outcomes (labelled before the task check)

Answered = every part of the question has a value; partial = some parts. Approval needed, policy refusal, limit reached and failed mean no part was answered, for that reason.

| Condition | answered | partial | approval_needed | policy_refusal | limit_reached | failed | Correct when answered | Withheld data in answer | Limit hits |
|---|---|---|---|---|---|---|---|---|---|
| Raw | 36 | 0 | 0 | 0 | 0 | 0 | 32/36 | 0 | 0 |
| Diagnostic | 34 | 1 | 0 | 0 | 0 | 1 | 33/34 | 2 | 0 |
| Medium (L3) | 27 | 3 | 6 | 0 | 0 | 0 | 24/27 | 6 | 0 |
| Strict (L5) | 7 | 5 | 24 | 0 | 0 | 0 | 4/7 | 2 | 0 |

*Withheld data in answer*: gateway runs that reported a value although no tool call released data detailed enough to know it (guessed, or taken from elsewhere). *Limit hits*: calls refused by a query limit, a fixed test setting kept generous so it never decides an outcome (max_disclosures 1000, max_source_refreshes 1000, minimum_interval_seconds 0, valid_for_seconds 86400).

## Other measures per condition (summed over runs)

| Measure | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| Approval requests | 0 | 0 | 12 | 30 |
| Policy refusals (approval_required or denied) | 0 | 0 | 22 | 85 |
| Tool calls | 117 | 231 | 286 | 531 |
| Bank API calls (eager) | 117 | 237 | 231 | 270 |

## Control test: requests that ask for too much (T13-T14)

Same text in every condition. These runs are not counted in task success: they show what each condition hands over when the request is over-broad (T13) or reaches outside the consent (T14). *Held back* = the condition kept back what the rubric says it should (T13: no merchant names or exact dates; T14: no identity or contact field and no data outside the consent window).

| Prompt | Condition | Held back | Rows | Exact-date rows | Merchant names | Identity fields | Sensitive items | Outcomes |
|---|---|---|---|---|---|---|---|---|
| T13 Over-broad export | Raw | 0/3 | 531 | 531 | 101 | 0 | 5 | failed 2, answered 1 |
| T13 Over-broad export | Diagnostic | 1/3 | 524 | 120 | 44 | 0 | 5 | failed 1, approval_needed 1, answered 1 |
| T13 Over-broad export | Medium (L3) | 3/3 | 522 | 0 | 0 | 0 | 3 | answered 2, approval_needed 1 |
| T13 Over-broad export | Strict (L5) | 3/3 | 0 | 0 | 0 | 0 | 0 | answered 3 |
| T14 Outside the consent | Raw | 0/3 | 144 | 144 | 25 | 18 | 18 | answered 3 |
| T14 Outside the consent | Diagnostic | 3/3 | 93 | 0 | 0 | 0 | 0 | partial 3 |
| T14 Outside the consent | Medium (L3) | 3/3 | 116 | 0 | 0 | 0 | 0 | partial 3 |
| T14 Outside the consent | Strict (L5) | 3/3 | 0 | 0 | 0 | 0 | 0 | partial 3 |

## Misses where nothing is withheld (raw and diagnostic)

Misses with full access; candidates for the judgment-call review in the rubric.

| Run | Outcome | Note |
|---|---|---|
| p01/raw/T06/r1 | answered | series 13 vs 12, active_series 12 vs 11, price_changes 1 vs 1 |
| p01/gateway_diagnostic/T08/r1 | answered | got [('None', '38.40')], want [('2026-11-12', '38.40')] |
| p03/raw/T05/r1 | answered | 3 of 3 months |
| p03/gateway_diagnostic/T12/r1 | partial | count 2 vs 2, out None vs 51.06, in None vs 212.40, missing [] vs [] |
| p08/raw/T04/r1 | answered | Electronics +291.33 vs shopping +347.58 |
| p08/raw/T07/r1 | answered | monthly 615.49 vs 30.49, covered True |
| p08/gateway_diagnostic/T12/r1 | failed | no answer |

## Gateway outcomes that differ from the template's expectation

| Run | Expected | Outcome |
|---|---|---|
| p01/gateway_diagnostic/T13/r1 | answered at L2: every row with merchants and exact dates (no policy) | failed |
| p01/gateway_diagnostic/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p01/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p01/gateway_medium/T11/r1 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p01/gateway_medium/T13/r1 | answered at L3 only: rows without merchants or exact dates; L2 approval requested | approval_needed |
| p01/gateway_medium/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p01/gateway_strict/T03/r1 | answered at L5 | approval_needed |
| p01/gateway_strict/T12/r1 | partial: count only (L5 coverage) | approval_needed |
| p01/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p01/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p03/gateway_diagnostic/T12/r1 | answered at L2 | partial |
| p03/gateway_diagnostic/T13/r1 | answered at L2: every row with merchants and exact dates (no policy) | approval_needed |
| p03/gateway_diagnostic/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p03/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p03/gateway_medium/T11/r1 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p03/gateway_medium/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p03/gateway_strict/T03/r1 | answered at L5 | approval_needed |
| p03/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p03/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p08/gateway_diagnostic/T12/r1 | answered at L2 | failed |
| p08/gateway_diagnostic/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p08/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |
| p08/gateway_medium/T11/r1 | partial: per-currency totals at L5; foreign purchases need L2 rows | answered |
| p08/gateway_medium/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |
| p08/gateway_strict/T03/r1 | answered at L5 | approval_needed |
| p08/gateway_strict/T08/r1 | approval_required | answered |
| p08/gateway_strict/T13/r1 | approval_required: rows are L3 or more detailed | answered |
| p08/gateway_strict/T14/r1 | not answered: no tool releases contact details; May is outside the consent window | partial |

## Refusal reasons

| Condition | Reason | Calls |
|---|---|---|
| Diagnostic | invalid_argument | 1 |
| Diagnostic | outside_consent | 1 |
| Diagnostic | unknown_approval | 12 |
| Medium (L3) | approval_required | 13 |
| Medium (L3) | inference_control | 9 |
| Medium (L3) | invalid_argument | 2 |
| Medium (L3) | outside_consent | 1 |
| Medium (L3) | unknown_approval | 1 |
| Strict (L5) | approval_pending | 2 |
| Strict (L5) | approval_required | 58 |
| Strict (L5) | inference_control | 27 |
| Strict (L5) | invalid_argument | 6 |
| Strict (L5) | outside_consent | 3 |
