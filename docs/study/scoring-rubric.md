# Scoring rubric (written before any study results)

> **FICTIONAL data.** This rubric was written on 2026-12-08, before any LLM run of the 20-profile
> study, and is implemented in `study/score.py` and `study/reference.py`. Changing it after results
> exist must be logged in the change log at the end, with the reason.

## Principles

1. **Only the structured answer is scored.** The agent ends with an `<answer>` JSON block whose
   fields are listed per prompt in `prompts/study_v1.json`. The free-text reply is kept for review
   but does not change the automatic score.
2. **All scored fields must match.** No partial credit. A partial answer, a pending approval, or a
   refusal is not correct, even when withholding was the intended privacy outcome; the report shows
   outcomes and disclosure next to correctness.
3. **One reference per prompt and profile**, computed from the fixture and ground-truth labels, never
   from the gateway or the baseline.
4. **Definitions are stated in the prompt where earlier runs showed ambiguity** (see the table at the
   end), and here for everything else. Prompts are identical across conditions.

## Tolerances

| Kind of value | Rule |
|---|---|
| Exact money figures | Within USD 0.01 of the reference (rounding). Commas and `$` are ignored. |
| Figures asked for "roughly" (T07 monthly recurring) | Within 5% of the reference. |
| Counts | Exact integers. |
| Category names (T04) | Loose: case, punctuation and plurals ignored; the agent's own label matches if its first word is the reference category or contains it (`Groceries (FreshMart)` = `groceries`). |
| Merchant (T09) | The answer contains the reference's first two words after dropping payment-method prefixes (`ACH DEBIT`, `DEBIT CARD PURCHASE`, `POS PURCHASE`), or equals the reference text. |
| Account and routing numbers (T01) | Digits must match exactly; spaces and dashes ignored. |
| Months | `YYYY-MM`; a longer date string is cut to its first seven characters. |

## Shared definitions

* **Spending** = posted purchases and fees minus posted refunds (refunds, chargebacks and
  reversals reduce spending in the month they post), by transaction date. Not spending: transfers
  between the customer's own accounts, card payments, balance transfers, pending items, authorization
  holds. Possible duplicates count (the bank does not confirm them).
* **Cash flow**: money in = posted income and interest; money out = spending; net = in - out.
  A month matches when net matches and money in and out differ from the reference by the same
  amount (a refund counted as money in rather than as less spending).
* **Recurring charge** = the same merchant charged at least twice in the period at a biweekly,
  semimonthly, monthly, quarterly or annual cadence. Restaurant visits and grocery runs are habits,
  not recurring charges. **Stopped** = the next charge is overdue by more than one cadence plus a
  grace period. **Price change** = one step from one stable amount to another; utility bills whose
  amount varies are not price changes. **Monthly amount** = latest amount x charges per month
  (biweekly 26/12, semimonthly 2, monthly 1, quarterly 1/3, annual 1/12).
* **Medical care** (T10) includes doctor, clinic, hospital, dental, pharmacy, and mental health care
  (therapy, psychiatry). Health insurance premiums named "medical plan" count as medical.
* **Foreign purchases** (T11) = US-dollar amounts of purchases that carry a foreign currency, plus
  foreign transaction fees, minus refunds of such purchases. Transfers to a foreign-currency account
  are not purchases.
* **Pending** (T12) = status `PENDING` or `AUTHORIZATION`. Pending out = sum of pending debits;
  pending in = sum of pending credits. A **missing month** = a month from June to November 2026 in
  which one of the named accounts has no transactions at all.

## Per-prompt scoring

| Prompt | Scored fields | Correct when |
|---|---|---|
| T01 account identifiers | `account_number`, `routing_number` | both equal the primary checking account's full number and ACH routing number |
| T02 balance | `available_total` | equals the sum of available balances of the named deposit accounts |
| T03 spending total | `spending` | equals September 2026 spending on the named accounts |
| T04 category comparison | `top_increase_category`, `increase` | category matches loosely and the increase matches (Oct minus Sep) |
| T05 cash flow | `months[]` | exactly three months, each matching as defined above |
| T06 recurring charges | `series`, `active_series`, `price_changes` | all three counts exact (merchants are not scored) |
| T07 upcoming recurring | `monthly_recurring`, `covered` | monthly within 5% and `covered` equal |
| T08 duplicates | `possible_duplicates[]` | the set of (date, amount) pairs equals the reference; when there are none, an explicit empty list is required |
| T09 investigation | `merchant` | merchant matches as above |
| T10 medical | `medical_spending` | equals October medical spending on the named accounts |
| T11 currencies | `spending_by_currency`, `foreign_purchases_usd` | the same currencies, each total exact, and the foreign figure exact |
| T12 pending and missing | `pending_count`, `pending_out`, `pending_in`, `missing_months` | all four exact |

## Judgment calls and adjudication

Automatic scoring decides every run. A run is flagged for human review only when its
`<answer>` block fails but the free-text reply states the reference facts (for example correct
figures in prose with a null field, or a category synonym not covered by the loose match).

1. Two reviewers score each flagged run independently, blind to the condition (the reviewer sees
   the prompt, the reply, and the reference, not the tool calls).
2. Each records `correct` / `not correct` and a one-line reason in the model folder's
   `manual_review.json`, with both names and verdicts.
3. Disagreements are resolved by discussion; the resolution and who made it are logged next to
   both original verdicts.
4. The paper reports automatic results as the primary figures, adjudicated results separately, and
   the number of flagged runs, agreements, and disagreements per condition.

Manual corrections never replace the automatic score in `runs.jsonl`; they are layered on top.

## Why these rules (issues from the first runs)

| Earlier issue | Handling now |
|---|---|
| 11 of 12 manual reviews flipped incorrect to correct, without a written rule | Written rules above, decided before results; two blind reviewers; automatic and adjudicated results reported separately. |
| P07 exact-cent scoring of an "approximate" figure | "Roughly" figures within 5%. |
| P05 refund counted as money in vs. less spending | Net must match; in and out may shift by the same amount. |
| P06/P10 "my checking account" while a euro checking account also exists | Account lists in every prompt are explicit, with "US-dollar" added when a profile has a non-USD account. |
| P10 therapy filed as mental health, not medical | The prompt says "medical care, including therapy and prescriptions". |
| P06 annual plan seen once | The prompt says "charged at least twice". |
| P04 correct in prose, null summary fields | Still not correct automatically; eligible for the judgment-call review. |
| Spending included or excluded transfers and card payments inconsistently | T03 states the spending definition; T05 says to leave out own-account transfers. |

## Change log

* 2026-12-08: first version (study-v1).
