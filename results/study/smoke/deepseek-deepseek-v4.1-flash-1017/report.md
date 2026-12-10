# 20-profile study: results (generated)

> **FICTIONAL data. LLM agent runs; each repeat is an independent run of a non-deterministic model. Prototype results from controlled scenarios, not evidence about real banks or production systems.**

Study version `study-v1`; 0 profiles x 0 conditions x 0 prompts (0 task prompts and 0 control prompts) x 1 repeat(s) = 0 runs. Bank loading: eager. Agent: llm (deepseek/deepseek-v4.1-flash-1017, openrouter).

Conditions: . Exact rules: `docs/study/access-conditions.md`. Scoring: `docs/study/scoring-rubric.md`.

## Data minimization and task success (primary result)

Exposure is everything the tools returned to the agent, summed over runs; the percentage is the change against raw MCP access. A task counts as completed when the run answered every part of the question and the answer passes the lenient check in the rubric (5% on computed figures, any stated categorization).

| Measure |
|---|
| Transaction rows returned |
| Rows beyond the question's accounts and months |
| Rows with an exact date |
| Merchant names |
| Sensitive items |
| Full account and routing numbers |
| Data outside the consent (identity fields, rows outside the window) |
| Response tokens (approx.) |
| **Tasks completed** |

## By prompt: exposure and task success

Transaction rows / sensitive items returned, summed over profiles:

| Prompt |
|---|

Tasks completed:

| Prompt |
|---|
| **All** |

## Tasks completed by profile

| Profile |
|---|

## Outcomes (labelled before the task check)

Answered = every part of the question has a value; partial = some parts. Approval needed, policy refusal, limit reached and failed mean no part was answered, for that reason.

| Condition | answered | partial | approval_needed | policy_refusal | limit_reached | failed | Correct when answered | Withheld data in answer | Limit hits |
|---|---|---|---|---|---|---|---|---|---|

*Withheld data in answer*: gateway runs that reported a value although no tool call released data detailed enough to know it (guessed, or taken from elsewhere). *Limit hits*: calls refused by a query limit, a fixed test setting kept generous so it never decides an outcome (valid_for_seconds 86400, max_disclosures 1000, minimum_interval_seconds 0, max_source_refreshes 1000).

## Other measures per condition (summed over runs)

| Measure |
|---|
| Approval requests |
| Policy refusals (approval_required or denied) |
| Tool calls |
| Bank API calls (eager) |

## Misses where nothing is withheld (raw and diagnostic)

Misses with full access; candidates for the judgment-call review in the rubric.

None.

## Gateway outcomes that differ from the template's expectation

None: every gateway run ended the way prompts/study_v1.json expects.
