# 20-profile study: results (generated)

> **FICTIONAL data. LLM agent runs; each repeat is an independent run of a non-deterministic model. Prototype results from controlled scenarios, not evidence about real banks or production systems.**

Study version `study-v1`; 1 profiles x 4 conditions x 2 prompts (2 task prompts and 0 control prompts) x 1 repeat(s) = 8 runs. Bank loading: eager. Agent: llm (moonshotai/kimi-k3, openrouter).

Conditions: **Raw** = Direct bank access (raw-data MCP baseline); **Diagnostic** = Gateway tools, no restrictive policy (diagnostic); **Medium (L3)** = Gateway, medium policy (ceiling L3); **Strict (L5)** = Gateway, strict policy (ceiling L5). Exact rules: `docs/study/access-conditions.md`. Scoring: `docs/study/scoring-rubric.md`.

## Data minimization and task success (primary result)

Exposure is everything the tools returned to the agent, summed over runs; the percentage is the change against raw MCP access. A task counts as completed when the run answered every part of the question and the answer passes the lenient check in the rubric (5% on computed figures, any stated categorization).

| Measure | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| Transaction rows returned | 62 | 25 (-60%) | 22 (-65%) | 0 (-100%) |
| Rows beyond the question's accounts and months | 0 | 0 (0%) | 0 (0%) | 0 (0%) |
| Rows with an exact date | 62 | 25 (-60%) | 0 (-100%) | 0 (-100%) |
| Merchant names | 39 | 14 (-64%) | 0 (-100%) | 0 (-100%) |
| Sensitive items | 7 | 5 (-29%) | 2 (-71%) | 0 (-100%) |
| Full account and routing numbers | 0 | 0 (0%) | 0 (0%) | 0 (0%) |
| Data outside the consent (identity fields, rows outside the window) | 0 | 0 (0%) | 0 (0%) | 0 (0%) |
| Response tokens (approx.) | 4,863 | 4,140 (-15%) | 3,656 (-25%) | 3,770 (-22%) |
| **Tasks completed** | 2/2 | 2/2 (+0 pp) | 1/2 (-50 pp) | 1/2 (-50 pp) |

### Step by step: what each layer adds

Each step changes one thing. The first gives the agent task-shaped aggregation tools with no restrictive policy; the next add the consent policy, then a stricter ceiling.

| Step | Transaction rows returned | Rows beyond the question's accounts and months | Merchant names | Sensitive items | Response tokens (approx.) | Tasks completed |
|---|---|---|---|---|---|---|
| Aggregation tools alone (raw -> diagnostic) | -60% (62 -> 25) | 0% (0 -> 0) | -64% (39 -> 14) | -29% (7 -> 5) | -15% (4,863 -> 4,140) | 2 -> 2 (+0 pp) |
| Consent policy at L3 (diagnostic -> medium) | -12% (25 -> 22) | 0% (0 -> 0) | -100% (14 -> 0) | -60% (5 -> 2) | -12% (4,140 -> 3,656) | 2 -> 1 (-50 pp) |
| Stricter ceiling L5 (medium -> strict) | -100% (22 -> 0) | 0% (0 -> 0) | 0% (0 -> 0) | -100% (2 -> 0) | +3% (3,656 -> 3,770) | 1 -> 1 (+0 pp) |
| Overall (raw -> strict) | -100% (62 -> 0) | 0% (0 -> 0) | -100% (39 -> 0) | -100% (7 -> 0) | -22% (4,863 -> 3,770) | 2 -> 1 (-50 pp) |

## By prompt: exposure and task success

Transaction rows / sensitive items returned, summed over profiles:

| Prompt | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| T03 | 37 / 4 | 0 / 0 | 0 / 0 | 0 / 0 |
| T08 | 25 / 3 | 25 / 5 | 22 / 2 | 0 / 0 |

Tasks completed:

| Prompt | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| T03 | 1/1 | 1/1 | 1/1 | 1/1 |
| T08 | 1/1 | 1/1 | 0/1 | 0/1 |
| **All** | 2/2 | 2/2 | 1/2 | 1/2 |

## Tasks completed by profile

| Profile | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| p01 Salaried professional (original customer) | 2/2 | 2/2 | 1/2 | 1/2 |

## Outcomes (labelled before the task check)

Answered = every part of the question has a value; partial = some parts. Approval needed, policy refusal, limit reached and failed mean no part was answered, for that reason.

| Condition | answered | partial | approval_needed | policy_refusal | limit_reached | failed | Correct when answered | Withheld data in answer | Limit hits |
|---|---|---|---|---|---|---|---|---|---|
| Raw | 2 | 0 | 0 | 0 | 0 | 0 | 2/2 | 0 | 0 |
| Diagnostic | 2 | 0 | 0 | 0 | 0 | 0 | 2/2 | 0 | 0 |
| Medium (L3) | 2 | 0 | 0 | 0 | 0 | 0 | 1/2 | 1 | 0 |
| Strict (L5) | 1 | 0 | 1 | 0 | 0 | 0 | 1/1 | 0 | 0 |

*Withheld data in answer*: gateway runs that reported a value although no tool call released data detailed enough to know it (guessed, or taken from elsewhere). *Limit hits*: calls refused by a query limit, a fixed test setting kept generous so it never decides an outcome (valid_for_seconds 86400, max_disclosures 1000, minimum_interval_seconds 0, max_source_refreshes 1000).

## Other measures per condition (summed over runs)

| Measure | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| Approval requests | 0 | 0 | 1 | 1 |
| Policy refusals (approval_required or denied) | 0 | 0 | 1 | 3 |
| Tool calls | 5 | 5 | 8 | 12 |
| Bank API calls (eager) | 5 | 18 | 18 | 18 |

## Misses where nothing is withheld (raw and diagnostic)

Misses with full access; candidates for the judgment-call review in the rubric.

None.

## Gateway outcomes that differ from the template's expectation

| Run | Expected | Outcome |
|---|---|---|
| p01/gateway_medium/T08/r1 | approval_required (no scored part): L3 rows have no dates or merchants (L2 approval requested) | answered |

## Refusal reasons

| Condition | Reason | Calls |
|---|---|---|
| Medium (L3) | approval_required | 1 |
| Strict (L5) | approval_required | 2 |
| Strict (L5) | inference_control | 1 |
