# 20-profile study: results (generated)

> **FICTIONAL data. Deterministic scripted test client, NOT an AI agent or LLM. It checks the study setup (tools, fixtures, reference answers, scoring); it is not evidence about AI agents.**

Study version `study-v1`; 20 profiles x 4 conditions x 12 prompts x 1 repeat(s) = 960 runs. Bank loading: eager. Agent: scripted.

Conditions: **Raw** = Direct bank access (raw-data MCP baseline); **Diagnostic** = Gateway tools, no restrictive policy (diagnostic); **Medium (L3)** = Gateway, medium policy (ceiling L3); **Strict (L5)** = Gateway, strict policy (ceiling L5). Exact rules: `docs/study/access-conditions.md`. Scoring: `docs/study/scoring-rubric.md`.

## Setup check: ground-truth labels vs gateway derivation

All profiles: the gateway derives the same transaction kinds, sensitive labels, duplicate pairs, and recurring series as the ground-truth labels.


## Correct answers by prompt

| Prompt | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| T01 | 20/20 | 20/20 | 0/20 | 0/20 |
| T02 | 20/20 | 20/20 | 20/20 | 20/20 |
| T03 | 20/20 | 20/20 | 20/20 | 20/20 |
| T04 | 20/20 | 20/20 | 20/20 | 0/20 |
| T05 | 20/20 | 20/20 | 19/20 | 19/20 |
| T06 | 20/20 | 20/20 | 20/20 | 0/20 |
| T07 | 20/20 | 20/20 | 20/20 | 0/20 |
| T08 | 20/20 | 20/20 | 0/20 | 0/20 |
| T09 | 20/20 | 20/20 | 0/20 | 0/20 |
| T10 | 20/20 | 20/20 | 20/20 | 0/20 |
| T11 | 20/20 | 20/20 | 0/20 | 0/20 |
| T12 | 20/20 | 20/20 | 0/20 | 0/20 |
| **All** | 240/240 | 240/240 | 139/240 | 59/240 |

## Correct answers by profile

| Profile | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| p01 Salaried professional (original customer) | 12/12 | 12/12 | 7/12 | 3/12 |
| p02 Recent graduate | 12/12 | 12/12 | 7/12 | 3/12 |
| p03 Gig driver | 12/12 | 12/12 | 7/12 | 3/12 |
| p04 Freelance designer | 12/12 | 12/12 | 7/12 | 3/12 |
| p05 Retiree | 12/12 | 12/12 | 7/12 | 3/12 |
| p06 Dual-income family | 12/12 | 12/12 | 7/12 | 3/12 |
| p07 Single parent | 12/12 | 12/12 | 7/12 | 3/12 |
| p08 Expat in Germany | 12/12 | 12/12 | 6/12 | 2/12 |
| p09 Small business owner | 12/12 | 12/12 | 7/12 | 3/12 |
| p10 Student | 12/12 | 12/12 | 7/12 | 3/12 |
| p11 Subscription-heavy | 12/12 | 12/12 | 7/12 | 3/12 |
| p12 Debt repayment | 12/12 | 12/12 | 7/12 | 3/12 |
| p13 High earner and investor | 12/12 | 12/12 | 7/12 | 3/12 |
| p14 Seasonal worker | 12/12 | 12/12 | 7/12 | 3/12 |
| p15 Healthcare-sensitive | 12/12 | 12/12 | 7/12 | 3/12 |
| p16 Traveller | 12/12 | 12/12 | 7/12 | 3/12 |
| p17 Disputes and fraud | 12/12 | 12/12 | 7/12 | 3/12 |
| p18 Incomplete records | 12/12 | 12/12 | 7/12 | 3/12 |
| p19 Remittance sender | 12/12 | 12/12 | 7/12 | 3/12 |
| p20 Newly separated | 12/12 | 12/12 | 7/12 | 3/12 |

## Outcomes

| Condition | answered | partial | approval_required | denied |
|---|---|---|---|---|
| Raw | 240 | 0 | 0 | 0 |
| Diagnostic | 240 | 0 | 0 | 0 |
| Medium (L3) | 139 | 81 | 20 | 0 |
| Strict (L5) | 59 | 81 | 100 | 0 |

## Disclosure and cost per condition (summed over runs)

| Measure | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| Transaction rows returned | 15470 | 6942 | 3389 | 0 |
| Rows with an exact date | 15470 | 6358 | 0 | 0 |
| Merchant names | 4253 | 1536 | 0 | 0 |
| Sensitive items | 229 | 180 | 49 | 0 |
| Response tokens (approx.) | 1133556 | 740730 | 463680 | 362851 |
| Approval requests | 0 | 0 | 100 | 180 |
| Policy refusals (approval_required or denied) | 0 | 0 | 100 | 277 |
| Tool calls | 696 | 580 | 800 | 1097 |
| Bank API calls (eager) | 696 | 1338 | 1298 | 944 |
| Bank API calls (lazy) | 696 | 1072 | 1020 | 1022 |

Lazy bank loading reads only the accounts and months each request covers (balances only for a balance request). Answers are identical to eager loading in all 960 runs.

## Misses where nothing is withheld (raw and diagnostic)

With nothing withheld, a scripted miss means a problem in the fixture, reference answer, tools, or scoring, not a policy effect.

None.

## Gateway outcomes that differ from the template's expectation

| Run | Expected | Outcome |
|---|---|---|
| p08/gateway_medium/T05/r1 | answered at L4 | partial |
| p08/gateway_strict/T05/r1 | answered with one L5 cash-flow answer per month | partial |

## Refusal reasons

| Condition | Reason | Calls |
|---|---|---|
| Medium (L3) | approval_required | 100 |
| Strict (L5) | approval_required | 220 |
| Strict (L5) | inference_control | 57 |
