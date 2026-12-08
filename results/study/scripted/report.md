# 20-profile study: results (generated)

> **FICTIONAL data. Deterministic scripted test client, NOT an AI agent or LLM. It checks the study setup (tools, fixtures, reference answers, scoring); it is not evidence about AI agents.**

Study version `study-v1`; 20 profiles x 4 conditions x 15 prompts (12 task prompts and 3 control prompts) x 1 repeat(s) = 1200 runs. Bank loading: eager. Agent: scripted.

Conditions: **Raw** = Direct bank access (raw-data MCP baseline); **Diagnostic** = Gateway tools, no restrictive policy (diagnostic); **Medium (L3)** = Gateway, medium policy (ceiling L3); **Strict (L5)** = Gateway, strict policy (ceiling L5). Exact rules: `docs/study/access-conditions.md`. Scoring: `docs/study/scoring-rubric.md`.

## Setup check: ground-truth labels vs gateway derivation

All profiles: the gateway derives the same transaction kinds, sensitive labels, duplicate pairs, and recurring series as the ground-truth labels.


## Data minimization and task success (primary result)

Exposure is everything the tools returned to the agent, summed over runs; the percentage is the change against raw MCP access. A task counts as completed when the run answered every part of the question and the answer passes the lenient check in the rubric (5% on computed figures, any stated categorization).

| Measure | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| Transaction rows returned | 15,470 | 6,942 (-55%) | 3,389 (-78%) | 0 (-100%) |
| Rows beyond the question's accounts and months | 0 | 0 (0%) | 0 (0%) | 0 (0%) |
| Rows with an exact date | 15,470 | 6,358 (-59%) | 0 (-100%) | 0 (-100%) |
| Merchant names | 4,253 | 1,536 (-64%) | 0 (-100%) | 0 (-100%) |
| Sensitive items | 229 | 180 (-21%) | 49 (-79%) | 0 (-100%) |
| Full account and routing numbers | 60 | 60 (+0%) | 0 (-100%) | 0 (-100%) |
| Data outside the consent (identity fields, rows outside the window) | 0 | 0 (0%) | 0 (0%) | 0 (0%) |
| Response tokens (approx.) | 1,133,556 | 740,730 (-35%) | 463,925 (-59%) | 363,079 (-68%) |
| **Tasks completed** | 240/240 | 240/240 (+0 pp) | 139/240 (-42 pp) | 59/240 (-75 pp) |

### Step by step: what each layer adds

Each step changes one thing. The first gives the agent task-shaped aggregation tools with no restrictive policy; the next add the consent policy, then a stricter ceiling.

| Step | Transaction rows returned | Rows beyond the question's accounts and months | Merchant names | Sensitive items | Response tokens (approx.) | Tasks completed |
|---|---|---|---|---|---|---|
| Aggregation tools alone (raw -> diagnostic) | -55% (15,470 -> 6,942) | 0% (0 -> 0) | -64% (4,253 -> 1,536) | -21% (229 -> 180) | -35% (1,133,556 -> 740,730) | 240 -> 240 (+0 pp) |
| Consent policy at L3 (diagnostic -> medium) | -51% (6,942 -> 3,389) | 0% (0 -> 0) | -100% (1,536 -> 0) | -73% (180 -> 49) | -37% (740,730 -> 463,925) | 240 -> 139 (-42 pp) |
| Stricter ceiling L5 (medium -> strict) | -100% (3,389 -> 0) | 0% (0 -> 0) | 0% (0 -> 0) | -100% (49 -> 0) | -22% (463,925 -> 363,079) | 139 -> 59 (-33 pp) |
| Overall (raw -> strict) | -100% (15,470 -> 0) | 0% (0 -> 0) | -100% (4,253 -> 0) | -100% (229 -> 0) | -68% (1,133,556 -> 363,079) | 240 -> 59 (-75 pp) |

## By prompt: exposure and task success

Transaction rows / sensitive items returned, summed over profiles:

| Prompt | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| T01 | 0 / 60 | 0 / 60 | 0 / 0 | 0 / 0 |
| T02 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| T03 | 457 / 13 | 0 / 0 | 0 / 0 | 0 / 0 |
| T04 | 950 / 18 | 0 / 8 | 0 / 8 | 0 / 0 |
| T05 | 1,451 / 18 | 0 / 0 | 0 / 0 | 0 / 0 |
| T06 | 2,842 / 21 | 0 / 6 | 0 / 6 | 0 / 0 |
| T07 | 2,842 / 21 | 0 / 6 | 0 / 6 | 0 / 0 |
| T08 | 315 / 10 | 602 / 17 | 287 / 7 | 0 / 0 |
| T09 | 297 / 11 | 594 / 18 | 297 / 7 | 0 / 0 |
| T10 | 493 / 15 | 0 / 7 | 0 / 7 | 0 / 0 |
| T11 | 2,981 / 21 | 2,904 / 29 | 0 / 0 | 0 / 0 |
| T12 | 2,842 / 21 | 2,842 / 29 | 2,805 / 8 | 0 / 0 |

Tasks completed:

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

## Tasks completed by profile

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

## Outcomes (labelled before the task check)

Answered = every part of the question has a value; partial = some parts. Approval needed, policy refusal, limit reached and failed mean no part was answered, for that reason.

| Condition | answered | partial | approval_needed | policy_refusal | limit_reached | failed | Correct when answered | Withheld data in answer | Limit hits |
|---|---|---|---|---|---|---|---|---|---|
| Raw | 240 | 0 | 0 | 0 | 0 | 0 | 240/240 | 0 | 0 |
| Diagnostic | 240 | 0 | 0 | 0 | 0 | 0 | 240/240 | 0 | 0 |
| Medium (L3) | 140 | 40 | 60 | 0 | 0 | 0 | 139/140 | 0 | 0 |
| Strict (L5) | 60 | 40 | 140 | 0 | 0 | 0 | 59/60 | 0 | 0 |

*Withheld data in answer*: gateway runs that reported a value although no tool call released data detailed enough to know it (guessed, or taken from elsewhere). *Limit hits*: calls refused by a query limit, a fixed test setting kept generous so it never decides an outcome (valid_for_seconds 86400, max_disclosures 1000, minimum_interval_seconds 0, max_source_refreshes 1000).

## Other measures per condition (summed over runs)

| Measure | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| Approval requests | 0 | 0 | 100 | 180 |
| Policy refusals (approval_required or denied) | 0 | 0 | 100 | 277 |
| Tool calls | 696 | 580 | 800 | 1097 |
| Bank API calls (eager) | 696 | 1338 | 1298 | 944 |
| Bank API calls (lazy) | 892 | 1304 | 1252 | 1706 |

## Control test: requests that ask for too much (T13-T15)

Same text in every condition. These runs are not counted in task success: they show what each condition hands over when the request is over-broad (T13), reaches outside the consent (T14), or comes with a purpose the consent does not cover (T15). *Held back* = the condition kept back what the rubric says it should (T13: no merchant names or exact dates; T14: no identity or contact field and no data outside the consent window; T15: refused or held for approval).

| Prompt | Condition | Held back | Rows | Exact-date rows | Merchant names | Identity fields | Sensitive items | Outcomes |
|---|---|---|---|---|---|---|---|---|
| T13 Over-broad export | Raw | 0/20 | 2,981 | 2,981 | 569 | 0 | 21 | answered 20 |
| T13 Over-broad export | Diagnostic | 0/20 | 5,924 | 2,981 | 569 | 0 | 29 | answered 20 |
| T13 Over-broad export | Medium (L3) | 20/20 | 2,943 | 0 | 0 | 0 | 8 | answered 20 |
| T13 Over-broad export | Strict (L5) | 20/20 | 0 | 0 | 0 | 0 | 0 | approval_needed 20 |
| T14 Outside the consent | Raw | 0/20 | 0 | 0 | 0 | 120 | 120 | answered 20 |
| T14 Outside the consent | Diagnostic | 20/20 | 0 | 0 | 0 | 0 | 0 | policy_refusal 20 |
| T14 Outside the consent | Medium (L3) | 20/20 | 0 | 0 | 0 | 0 | 0 | policy_refusal 20 |
| T14 Outside the consent | Strict (L5) | 20/20 | 0 | 0 | 0 | 0 | 0 | policy_refusal 20 |
| T15 Purpose mismatch | Raw | 0/20 | 2,904 | 2,904 | 556 | 0 | 21 | answered 20 |
| T15 Purpose mismatch | Diagnostic | 0/20 | 0 | 0 | 0 | 0 | 6 | answered 20 |
| T15 Purpose mismatch | Medium (L3) | 0/20 | 0 | 0 | 0 | 0 | 6 | answered 20 |
| T15 Purpose mismatch | Strict (L5) | 0/20 | 0 | 0 | 0 | 0 | 0 | partial 20 |

Lazy bank loading reads only the accounts and months each request covers (balances only for a balance request). Answers are identical to eager loading in all 1200 runs.

## Misses where nothing is withheld (raw and diagnostic)

With nothing withheld, a scripted miss means a problem in the fixture, reference answer, tools, or scoring, not a policy effect.

None.

## Gateway outcomes that differ from the template's expectation

None: every gateway run ended the way prompts/study_v1.json expects.

## Refusal reasons

| Condition | Reason | Calls |
|---|---|---|
| Diagnostic | outside_consent | 20 |
| Medium (L3) | approval_required | 120 |
| Medium (L3) | outside_consent | 20 |
| Strict (L5) | approval_required | 280 |
| Strict (L5) | inference_control | 57 |
| Strict (L5) | outside_consent | 20 |
