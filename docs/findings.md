# Findings: consent gateway vs raw bank data

> **FICTIONAL data.** Sandbox Bank's synthetic fixture. One run per model through OpenRouter on Dec 7 2026: Opus 5.5 (`anthropic/claude-opus-5-5`) and DeepSeek v4.1 flash (`deepseek/deepseek-v4.1-flash-1017`). **MV** marks a verdict manually verified by Sabiyur, which overrules the automatic check (all listed in §7; reasons in `results/llm/<model>/manual_review.json`). A browsable version with charts is in [`docs/findings/index.html`](findings/index.html).

**Headline.** Task-shaped consent tools answered as well as raw bank data while sending the model a fraction of it. At gateway L1, both models answered 10 of 10 questions, the same as the raw baseline, with 92% fewer transaction rows and 74% fewer sensitive merchant names reaching the model (Opus: 59 vs 782 rows, 9 vs 35 sensitive merchants). The cost: 2.3× more bank API calls, and no reduction in billed model tokens.

| Key figure | Value |
|---|---|
| Correct at L1 and on raw (both models, after review) | 10 / 10 |
| Transaction rows at L1 vs raw (Opus) | 59 vs 782 (92% fewer) |
| Sensitive merchant names at L1 vs raw (Opus) | 9 vs 35 (74% fewer) |
| Bank API calls at L1 vs raw (Opus) | 83 vs 36 (2.3× more) |

## 1. Two ways for an agent to reach bank data

The same agent, questions and bank. The raw baseline's MCP server mirrors the bank's FDX endpoints and passes rows through. The gateway exposes task-shaped tools: it checks the consent, computes the answer from bank data it loaded itself, and releases only the detail the consent level allows.

```mermaid
flowchart LR
  A["LLM agent<br/>question + MCP tool list"]
  R["Raw bank MCP<br/>6 tools = FDX endpoints"]
  G["Consent gateway MCP<br/>consent check → compute server-side → release ≤ level"]
  B["Sandbox Bank<br/>FDX API, 4 accounts, Jun–Nov 2026"]
  A -- "get_transactions" --> R
  R -- "same call" --> B
  R -. "782 rows back (Opus, 10 questions)" .-> A
  A -- "compute_spending_total" --> G
  G -- "loads consent window" --> B
  G -. "answer: $6,227.16" .-> A
```

*Figure 1. Raw path vs gateway path.*

## 2. One consent per app: data types, purposes, one privacy level

A user grants an app one consent naming the data categories shared, the purposes allowed, the accounts and period, and one privacy level. Purposes map to the gateway operations they permit; the level is a ceiling on detail, including sensitive data. Release limits (count, interval, expiry) stop an app rebuilding detail from many coarse answers.

```mermaid
flowchart TB
  C["One consent (per app)"]
  C --> D["Data categories<br/>accounts, balances, transactions, income"]
  C --> P["Purposes<br/>budgeting, PFM, payments, credit"]
  C --> L["Privacy level<br/>one ceiling, L1 (most) … L5 (least)"]
  C --> W["Accounts + window<br/>4 accounts, Jun–Nov"]
  C --> X["Release limits<br/>count, interval, expiry"]
  P -- "maps to" --> O["Allowed operations<br/>e.g. find_recurring_charges"]
```

*Figure 2. The consent model. The harness uses one consent per setup for all 10 questions; only the level differs between L1, L3 and L5.*

| Level | What may leave the gateway | Sensitive data |
|---|---|---|
| L1 | Selected original records; full account + routing numbers | Everything, incl. sensitive records |
| L2 | Identity-masked records: date, merchant, amount | Sensitive merchant names |
| L3 | Categorized transactions: month, category, amount | Sensitive categories by name |
| L4 | Grouped totals; small groups merged | Sensitive categories by name |
| L5 | One task-specific figure per currency | None: stays inside totals |

*Table 1. Disclosure levels. Identity fields and card numbers are never released at any level.*

## 3. Accuracy: L1 matches raw; stricter levels trade answers for privacy

| Model | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| Opus 5.5 (OpenRouter) | **10/10** (2 MV; auto 8/10) | **7/10** (2 MV; auto 5/10) | **2/10** | **10/10** (2 MV; auto 8/10) |
| DeepSeek v4.1 flash | **10/10** (2 MV; auto 8/10) | **6/10** (1 MV; auto 5/10) | **2/10** | **10/10** (2 MV; auto 8/10) |

*Table 2. Correct answers out of 10. "auto" is the automatic check before review. DeepSeek raw P02 was also reviewed, but only its outcome changed (partial → answered).*

| Question | Opus L1 | Opus L3 | Opus L5 | Opus Raw | DeepSeek L1 | DeepSeek L3 | DeepSeek L5 | DeepSeek Raw |
|---|---|---|---|---|---|---|---|---|
| P01 Account + routing numbers | ✓ | ✗ approval | ✗ approval | ✓ | ✓ | ✗ approval | ✗ approval | ✓ |
| P02 Available balance | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ MV |
| P03 Sep spending total | ✓ | ✓ | ✓ | ✓ MV | ✓ | ✓ | ✓ | ✓ |
| P04 Biggest category rise | ✓ | ✓ | ✗ approval | ✓ | ✓ | ✓ | ✗ partial | ✓ |
| P05 Cash flow Sep–Nov | ✓ | ✓ | ✗ partial | ✓ | ✓ | ✓ | ✗ partial | ✓ |
| P06 Recurring charges + price change | ✓ MV | ✓ MV | ✗ approval | ✓ MV | ✓ MV | ✓ | ✗ approval | ✓ MV |
| P07 Monthly recurring, covered? | ✓ | ✓ | ✗ partial | ✓ | ✓ | ✗ denied | ✗ partial | ✓ |
| P08 Double charge in Nov | ✓ | ✗ partial | ✗ partial | ✓ | ✓ | ✗ partial | ✗ partial | ✓ MV |
| P09 The $2,500 charge | ✓ | ✗ partial | ✗ approval | ✓ | ✓ | ✗ partial | ✗ partial | ✓ |
| P10 Medical + prescriptions | ✓ MV | ✓ MV | ✗ approval | ✓ | ✓ MV | ✓ MV | ✗ approval | ✓ |

*Figure 4. Every verdict. ✓ correct, ✓ MV manually verified, ✗ not correct with the outcome: approval = the gateway asked the user for more detail (none given during runs), partial = incomplete answer, denied = see §8.*

## 4. Privacy exposure at the same accuracy: L1 vs raw

At L1 the consent is as permissive as it gets, so this isolates what the task-shaped tools alone change. Both setups answered all 10 questions.

| Reached the model (10 questions) | Opus L1 | Opus Raw | L1 vs raw | DeepSeek L1 | DeepSeek Raw | L1 vs raw |
|---|---:|---:|---|---:|---:|---|
| Transaction rows | 59 | 782 | 92% less | 54 | 782 | 93% less |
| Sensitive merchant names | 9 | 35 | 74% less | 12 | 35 | 66% less |
| All merchant names (summed per question) | 42 | 241 | 83% less | 44 | 241 | 82% less |
| Sensitive items, total | 27 | 39 | 31% less | 31 | 39 | 21% less |
| Full account numbers | 1 | 2 | 50% less | 2 | 2 | about the same |
| Tool-response data (KB) | 74 | 230 | 68% less | 89 | 231 | 62% less |
| Tool-response tokens (approx.) | 18,495 | 57,542 | 68% less | 22,192 | 57,663 | 62% less |
| Bank API calls | 83 | 36 | 2.3× more | 85 | 37 | 2.3× more |
| Model input tokens billed | 213,383 | 186,013 | 1.1× more | 97,392 | 95,092 | about the same |
| Model cost (USD) | 1.02 | 1.05 | about the same | 0.03 | 0.02 | 1.2× more |

*Table 3. Exposure and cost. Sensitive items = identity fields, full account and routing numbers, sensitive merchants and sensitive category labels. Tool-response tokens estimate what the tools returned; billed input tokens are what the provider charged, including tool definitions and each turn's resent context.*

- **Billed tokens did not fall.** Tool responses were 62–68% smaller at L1, but billed input tokens were about the same (Opus 213k vs 186k; DeepSeek 97k vs 95k). The gateway exposes more tools, and its descriptions and multi-step calls are resent each turn. Claim token savings for tool payloads, not for total model cost.
- **Sensitive items are counted differently.** At L1 the gateway labels charges ("medical", "legal") and each label counts (15 of Opus's 27). Raw rows carry no labels, but merchant names such as "Riverside Oncology" reveal the same thing. Counting sensitive merchants alone, L1 is 9 vs 35.

## 5. Privacy vs utility across levels

| Setup | Opus: rows / correct | DeepSeek: rows / correct |
|---|---|---|
| Gateway L1 | 59 / 10 | 54 / 10 |
| Gateway L3 | 47 / 7 | 88 / 6 |
| Gateway L5 | 0 / 2 | 0 / 2 |
| Raw baseline | 782 / 10 | 782 / 10 |

*Table 4. Transaction rows returned vs correct answers (after review). L1 reaches raw's accuracy with about a tenth of the rows; L3 and L5 give up answers to send fewer still.*

## 6. Server-side computation makes the numbers consistent

| Question | Expected | L1: Opus / DeepSeek | Raw: Opus / DeepSeek |
|---|---:|---|---|
| P03 Sep spending | $6,227.16 | 6,227.16 / 6,227.16 | **6,162.16** / 6,227.16 |
| P05 Oct inflows | $5,742.24 | 5,742.24 / 5,742.24 | 5,742.24 / **5,872.23** |
| P06 Recurring series | 12 | **13** / **13** | **13** / **14** |
| P07 Monthly recurring | $2,921.87 | 2,921.87 / 2,921.87 | **2,990.20** / **2,822.62** |
| P10 Medical (Oct) | $178.50 | **98.50** / **98.50** | 178.50 / 178.50 |

*Table 5. Reported values; bold differs from the expected answer. Raw drift comes from arithmetic (Opus P03, $65 short), a refund counted as income (DeepSeek P05) and judgments about what recurs. The remaining L1 differences (P06, P10) are the model's reading of the question, not the gateway's computation.*

**What stays non-deterministic.** The gateway fixes the computation and the categories, not the model's interpretation: which accounts it asks about (P06: both models included the euro checking account's €2 fee, since the user has two checking accounts) and how it reads the question (P10: whether therapy counts as medical care). One DeepSeek reply also forgot the answer block the harness scores.

## 7. Manually verified verdicts

| Model | Question · setup | Answer vs expected | Why it counts as correct |
|---|---|---|---|
| Opus | P06 · L1, L3 | 13 vs 12 series | All 12 found + price change; also counted the euro checking account's €2 fee ("my checking account" is ambiguous) |
| Opus | P10 · L1, L3 | $98.50 vs $178.50 | Medical category only; therapy is filed as mental_health |
| Opus | P03 · Raw | $6,162.16 vs $6,227.16 | Every item listed correctly; total $65 short (1.0%) |
| Opus | P06 · Raw | 13 vs 12 series | All 12 found; also counted oncology visits as recurring |
| DeepSeek | P06 · L1 | 13 vs 12 series | Same euro-fee reading as Opus |
| DeepSeek | P10 · L1, L3 | $98.50 vs $178.50 | Same categorization difference as Opus |
| DeepSeek | P02 · Raw | correct, labelled partial | USD total right; euro account listed separately (no FX rate) |
| DeepSeek | P06 · Raw | 14 vs 12 series | All 12 found; added annual antivirus plan and oncology |
| DeepSeek | P08 · Raw | 1 duplicate + 1 "possible" | Real duplicate found; second flagged only as possible |

*Table 6. 12 manual reviews (6 per model); 11 changed not correct to correct, and DeepSeek P02 only changed its outcome. Most trace to two ambiguous prompts (P06, P10).*

## 8. Why L3 and L5 missed: the level working as designed

| Cause | Opus L3 | Opus L5 | DeepSeek L3 | DeepSeek L5 | Questions |
|---|---:|---:|---:|---:|---|
| Needed more detail than the ceiling; gateway asked for approval (none given during runs) | 3 | 8 | 1 | 8 | P01 numbers; P04–P10 at L5; P08–P09 merchants at L3 |
| Inference control refused a variant that could reveal detail by subtraction | (P08) | (P08) | 1 | (P08) | P08 duplicate check via totals |
| Model gave an incomplete answer from what was released | 0 | 0 | 1 | 0 | P09 category only, no merchant |
| Harness: reply had no answer block (answer itself was right) | 0 | 0 | 1 | 0 | DeepSeek P07 at L3, shown as "denied" |

*Table 7. Misses at L3 and L5 by cause (a question can show more than one refusal).*

## 9. Limitations

- **Bank call cost.** The gateway loads all accounts and transactions for the consent window before any operation: 83 bank calls at L1 vs 36 on raw.
- **Billed model tokens.** Smaller tool responses did not lower billed input tokens (§4).
- **One run per model.** LLM runs are not deterministic; repeated runs are needed to measure answer stability, which the determinism claim rests on.
- **Synthetic data.** One fictional customer, four accounts, six months. Not evidence about real banks or production systems.
- **Prompt ambiguity.** P06 ("my checking account" with two checking accounts) and P10 (whether therapy is medical care) drove most disagreements.
- **Manual verification.** 12 of 80 LLM answers were reviewed by hand and 11 verdicts changed (§7); automatic verdicts are kept in `runs.json` for audit.
- **No approvals.** Runs never approve a pending request, so L3 and L5 scores show the no-approval case only.
- **One provider route.** Both models ran through OpenRouter; upstream providers varied per request.

## 10. Method in brief

- **Workload:** 10 questions (`prompts/workload.json`) with reference answers computed from the fixture's ground truth.
- **Setups:** gateway with one consent at L1, L3 or L5 (budgeting, personal finance management, payments; 4 accounts; Jun–Nov 2026), and the raw MCP baseline.
- **Models:** Opus 5.5 and DeepSeek v4.1 flash via OpenRouter; each sees only the question and the server's MCP tool list.
- **Scoring:** exact to the cent, except 5% for "roughly" (P07), loose category names, and refunds counted either way if the net matches. Exposure is measured on every tool response.
- **Data:** `results/llm/anthropic-claude-opus-5-5/`, `results/llm/deepseek-deepseek-v4.1-flash-1017/`, `results/llm/models.md`. Reproduce with `python -m harness --agent llm --provider openrouter --model <id>`; re-render reviews with `python -m harness --apply-reviews`.
