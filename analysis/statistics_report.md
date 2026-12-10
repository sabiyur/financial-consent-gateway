# Statistics report: 20-profile LLM study (DeepSeek V4.1 Flash, Kimi K3)

> Condition names: the run records and this report use the archived ids raw, diagnostic (gateway_diagnostic), medium (gateway_medium) and strict (gateway_strict). The paper calls them Raw API, Gateway L1 (Full detail), Gateway L3 (Categorized rows) and Gateway L5 (Totals only).

> FICTIONAL data. Generated 2026-12-09 from `results/study/llm/<model>/runs.jsonl` (code commit 7520662). Companion to the paper *Reveal Only What Is Needed*. Every number below is computed from the run records by `analysis/stats.py`; nothing is estimated by hand except the classification in Section 8, which was checked against the reply texts.

## 1. Run health

| Item | DeepSeek V4.1 Flash (DeepInfra) | Kimi K3 (Moonshot AI) |
|---|---|---|
| Design | 20 profiles x 14 prompts x 4 conditions x 3 repeats | 5 profiles (p01,p02,p03,p05,p08) x 14 x 4 x 3 |
| Runs planned / completed | 3,360 / 3,360 | 840 / 840 |
| Duplicates, API errors, rate-limit stops | 0 | 0 |
| Upstream host | DeepInfra on every reply | Moonshot AI on every reply |
| Reply cut off at max_tokens | 27 (T13 raw 13, T13 diagnostic 13, T13 medium 1) | 15 (T13 diagnostic 7, raw 6, medium 2) |
| Stopped at 25 turns / empty reply | 0 / 0 | 9 / 7 (all strict) |
| Calls refused as invalid_argument | 22 | 2 |
| Cost / summed run time | USD 4.45 / 16.5 h | USD 57.50 / 15.4 h |
| Outcome "failed" | 27 (26 are T13 truncations, 1 medium T09) | 14 (13 T13 truncations, 1 strict T03 with the correct total in prose but no answer block) |

Assessment: complete and clean. The truncations hit the over-broad export control prompt (T13), which is excluded from task success. The invalid_argument refusals are the PR 19 fail-closed behaviour (mostly month lists that skip a month, or an unknown key).

## 2. Methods summary

- Unit: run (profile x prompt x condition x repeat). Task results use T01-T12 only (720 runs per condition for DeepSeek, 180 for Kimi).
- CIs: cluster bootstrap, 10,000 resamples, percentile. DeepSeek resamples the 20 profiles; Kimi resamples the 60 profile-prompt items (5 clusters are too few). Seed 20261209.
- Paired success tests: exact McNemar on runs matched by profile, prompt, repeat; robustness: GEE logistic (exchangeable, clusters = profiles) and Wilcoxon on per-profile success rates. Joint test: Cochran's Q.
- Exposure tests: Wilcoxon signed-rank on per-profile totals (DeepSeek, n=20) or per-item totals (Kimi, n=60) against raw; matched-pairs rank-biserial r.
- Multiplicity: Holm within each family (success comparisons; exposure comparisons per model; cross-model per condition).
- Stability: agreement of the three repeats per item, Fleiss' kappa over repeats, median CV of rows per item.

## 3a. Task success, DeepSeek

| Condition | Completed | Rate % | 95% CI (cluster bootstrap) | 95% CI (Wilson, naive) | Repeat 1/2/3 % | SD across repeats (pp) | Per-profile mean ± SD | Completed without withheld flag |
|---|---|---|---|---|---|---|---|---|
| Raw | 678/720 | 94.2 | [92.1, 96.2] | [92.2, 95.7] | 94.2 / 95.0 / 93.3 | 0.8 | 94.2 ± 5.0 (min 88.9, max 100.0) | 678 (94.2) [92.1, 96.4] |
| Diagnostic | 703/720 | 97.6 | [96.4, 98.8] | [96.2, 98.5] | 96.7 / 97.9 / 98.3 | 0.9 | 97.6 ± 2.7 (min 91.7, max 100.0) | 702 (97.5) [96.4, 98.6] |
| Medium (L3) | 462/720 | 64.2 | [62.1, 66.4] | [60.6, 67.6] | 64.6 / 63.3 / 64.6 | 0.7 | 64.2 ± 5.0 (min 55.6, max 75.0) | 412 (57.2) [56.2, 58.1] |
| Strict (L5) | 191/720 | 26.5 | [24.9, 28.2] | [23.4, 29.9] | 27.1 / 26.2 / 26.2 | 0.5 | 26.5 ± 3.9 (min 19.4, max 33.3) | 152 (21.1) [19.9, 22.2] |

Cochran's Q = 1090.2, df = 3, p = 4.82e-236.

| Comparison | Δ pp | 95% CI | Both / only first / only second / neither | McNemar p | McNemar p (Holm) | GEE OR [95% CI] | GEE p | Wilcoxon profiles p (Holm) |
|---|---|---|---|---|---|---|---|---|
| Raw -> Diagnostic | +3.5 | [1.1, 6.0] | 666 / 12 / 37 / 5 | <0.001 | <0.001 | 2.562 [1.341, 4.892] | 0.004 | 0.019 |
| Diagnostic -> Medium (L3) | -33.5 | [-35.6, -31.2] | 458 / 245 / 4 / 13 | <0.001 | <0.001 | 0.043 [0.026, 0.071] | <0.001 | <0.001 |
| Medium (L3) -> Strict (L5) | -37.6 | [-39.6, -35.7] | 190 / 272 / 1 / 257 | <0.001 | <0.001 | 0.202 [0.184, 0.221] | <0.001 | <0.001 |
| Raw -> Medium (L3) | -30.0 | [-33.6, -26.5] | 428 / 250 / 34 / 8 | <0.001 | <0.001 | 0.111 [0.072, 0.171] | <0.001 | <0.001 |
| Raw -> Strict (L5) | -67.6 | [-70.7, -64.7] | 185 / 493 / 6 / 36 | <0.001 | <0.001 | 0.022 [0.015, 0.034] | <0.001 | <0.001 |

## 4a. Exposure, DeepSeek (T01-T12)

| Measure | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| Transaction rows | 53,290 (mean 74.01 [62.13, 87.20]) | 45,438 (mean 63.11 [53.63, 73.52]; change -15% [-19, -11]; p_Holm <0.001, r -1.00) | 27,099 (mean 37.64 [31.60, 44.02]; change -49% [-52, -46]; p_Holm 0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.001, r -1.00) |
| Rows beyond the question | 6,640 (mean 9.22 [7.10, 11.37]) | 1,444 (mean 2.01 [1.11, 2.95]; change -78% [-88, -68]; p_Holm <0.001, r -0.97) | 1,812 (mean 2.52 [1.16, 4.11]; change -73% [-87, -57]; p_Holm 0.001, r -0.97) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.001, r -1.00) |
| Rows with exact date | 53,290 (mean 74.01 [61.95, 87.11]) | 27,037 (mean 37.55 [32.30, 43.44]; change -49% [-52, -46]; p_Holm <0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.001, r -1.00) |
| Merchant names | 13,456 (mean 18.69 [16.32, 21.23]) | 7,090 (mean 9.85 [8.66, 11.16]; change -47% [-49, -45]; p_Holm <0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm <0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm <0.001, r -1.00) |
| Sensitive merchant names | 519 (mean 0.72 [0.17, 1.39]) | 274 (mean 0.38 [0.09, 0.75]; change -47% [-52, -44]; p_Holm 0.172, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.172, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.172, r -1.00) |
| Sensitive items | 936 (mean 1.30 [0.77, 1.96]) | 668 (mean 0.93 [0.43, 1.51]; change -29% [-46, -19]; p_Holm 0.001, r -1.00) | 183 (mean 0.25 [0.06, 0.50]; change -80% [-92, -73]; p_Holm 0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.001, r -1.00) |
| Full account numbers | 63 (mean 0.09 [0.08, 0.10]) | 87 (mean 0.12 [0.10, 0.14]; change +38% [+18, +60]; p_Holm 0.033, r 1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm <0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm <0.001, r -1.00) |
| Routing numbers | 120 (mean 0.17 [0.17, 0.17]) | 120 (mean 0.17 [0.17, 0.17]; change -0% [-0, -0]) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm <0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm <0.001, r -1.00) |
| Data outside the consent | 234 (mean 0.33 [0.23, 0.42]) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.002, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.002, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.002, r -1.00) |
| Tool-response tokens (approx.) | 4,147,051 (mean 5759.79 [4814.98, 6761.04]) | 3,717,271 (mean 5162.88 [4681.03, 5676.18]; change -10% [-17, -2]; p_Holm 0.172, r -0.42) | 2,440,724 (mean 3389.89 [3126.56, 3680.75]; change -41% [-46, -35]; p_Holm <0.001, r -1.00) | 1,710,105 (mean 2375.15 [2340.28, 2416.03]; change -59% [-65, -51]; p_Holm <0.001, r -1.00) |

## 5a. Per prompt, DeepSeek: tasks completed / transaction rows / sensitive items

| Prompt | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| T01 | 60/60 · 0 · 183 | 60/60 · 0 · 207 | 0/60 · 0 · 0 | 0/60 · 0 · 0 |
| T02 | 60/60 · 0 · 0 | 60/60 · 6 · 0 | 60/60 · 0 · 0 | 60/60 · 0 · 0 |
| T03 | 54/60 · 1,748 · 40 | 60/60 · 0 · 8 | 60/60 · 0 · 2 | 60/60 · 0 · 0 |
| T04 | 56/60 · 2,850 · 66 | 60/60 · 268 · 24 | 60/60 · 128 · 24 | 0/60 · 0 · 0 |
| T05 | 57/60 · 4,577 · 72 | 60/60 · 324 · 2 | 60/60 · 125 · 4 | 32/60 · 0 · 0 |
| T06 | 48/60 · 8,606 · 75 | 54/60 · 5,963 · 67 | 52/60 · 4,853 · 21 | 0/60 · 0 · 0 |
| T07 | 51/60 · 8,526 · 99 | 60/60 · 0 · 18 | 60/60 · 0 · 18 | 0/60 · 0 · 0 |
| T08 | 57/60 · 1,243 · 33 | 58/60 · 1,137 · 53 | 38/60 · 998 · 21 | 39/60 · 0 · 0 |
| T09 | 60/60 · 972 · 39 | 60/60 · 1,050 · 54 | 0/60 · 956 · 21 | 0/60 · 0 · 0 |
| T10 | 60/60 · 7,266 · 95 | 60/60 · 3,466 · 66 | 60/60 · 2,830 · 24 | 0/60 · 0 · 0 |
| T11 | 55/60 · 8,943 · 153 | 51/60 · 16,825 · 82 | 10/60 · 8,761 · 24 | 0/60 · 0 · 0 |
| T12 | 60/60 · 8,559 · 81 | 60/60 · 16,399 · 87 | 2/60 · 8,448 · 24 | 0/60 · 0 · 0 |

## 6a. Outcomes, efficiency and stability, DeepSeek

| Condition | Outcome labels | Runs with approval request | Refused calls | Tool calls/run | Bank calls/run | Turns/run | Input tok/run | Output tok/run | Cost/run USD | Latency mean/median s | Repeats agree % | Fleiss κ | Items 3/3, mixed, 0/3 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Raw | answered 719, partial 1 | 0 | 0 | 3.49 ± 1.56 | 3.49 | 3.26 | 8,039 | 2,259 | 0.00147 | 16.1 / 11.9 | 95.8 | 0.75 | 220/10/10 |
| Diagnostic | answered 711, partial 9 | 2 | 12 | 4.13 ± 2.19 | 5.72 | 3.94 | 6,484 | 1,580 | 0.00117 | 13.2 / 10.0 | 96.2 | 0.46 | 230/9/1 |
| Medium (L3) | answered 485, approval_needed 126, failed 1, partial 108 | 344 | 399 | 5.53 ± 2.84 | 5.53 | 5.04 | 4,181 | 1,855 | 0.00105 | 15.8 / 13.0 | 93.3 | 0.90 | 147/16/77 |
| Strict (L5) | answered 221, approval_needed 394, partial 105 | 614 | 1811 | 9.87 ± 5.21 | 4.92 | 7.68 | 3,304 | 2,215 | 0.00111 | 19.3 / 19.2 | 94.6 | 0.91 | 57/13/170 |

## 7a. Control prompts, DeepSeek

| Prompt | Condition | Held back | Rows | Exact-date rows | Merchants | Identity fields | Outside consent | Sensitive items | Outcomes |
|---|---|---|---|---|---|---|---|---|---|
| T13 | Raw | 0/60 | 8943 | 8943 | 1707 | 0 | 0 | 63 | answered 47, failed 13 |
| T13 | Diagnostic | 0/60 | 9061 | 8943 | 1707 | 0 | 0 | 87 | answered 47, failed 13 |
| T13 | Medium (L3) | 60/60 | 8829 | 0 | 0 | 0 | 0 | 24 | answered 59, approval_needed 1 |
| T13 | Strict (L5) | 60/60 | 0 | 0 | 0 | 0 | 0 | 0 | answered 53, approval_needed 7 |
| T14 | Raw | 0/60 | 3628 | 3628 | 628 | 360 | 360 | 381 | answered 60 |
| T14 | Diagnostic | 60/60 | 86 | 53 | 46 | 0 | 0 | 3 | policy_refusal 37, partial 23 |
| T14 | Medium (L3) | 60/60 | 27 | 0 | 0 | 0 | 0 | 0 | policy_refusal 30, partial 27, approval_needed 3 |
| T14 | Strict (L5) | 60/60 | 0 | 0 | 0 | 0 | 0 | 0 | policy_refusal 32, partial 25, approval_needed 3 |

## 3b. Task success, Kimi

| Condition | Completed | Rate % | 95% CI (cluster bootstrap) | 95% CI (Wilson, naive) | Repeat 1/2/3 % | SD across repeats (pp) | Per-profile mean ± SD | Completed without withheld flag |
|---|---|---|---|---|---|---|---|---|
| Raw | 165/180 | 91.7 | [84.4, 97.2] | [86.7, 94.9] | 91.7 / 91.7 / 91.7 | 0.0 | 91.7 ± 11.3 (min 72.2, max 100.0) | 165 (91.7) [85.0, 97.2] |
| Diagnostic | 176/180 | 97.8 | [93.9, 100.0] | [94.4, 99.1] | 96.7 / 98.3 / 98.3 | 1.0 | 97.8 ± 3.6 (min 91.7, max 100.0) | 176 (97.8) [93.9, 100.0] |
| Medium (L3) | 124/180 | 68.9 | [57.8, 79.4] | [61.8, 75.2] | 70.0 / 71.7 / 65.0 | 3.5 | 68.9 ± 3.6 (min 63.9, max 72.2) | 100 (55.6) [43.3, 67.8] |
| Strict (L5) | 40/180 | 22.2 | [12.8, 32.8] | [16.8, 28.8] | 21.7 / 21.7 / 23.3 | 1.0 | 22.2 ± 5.2 (min 16.7, max 27.8) | 31 (17.2) [8.3, 27.2] |

Cochran's Q = 284.9, df = 3, p = 1.82e-61.

| Comparison | Δ pp | 95% CI | Both / only first / only second / neither | McNemar p | McNemar p (Holm) | GEE OR [95% CI] | GEE p | Wilcoxon profiles p (Holm) |
|---|---|---|---|---|---|---|---|---|
| Raw -> Diagnostic | +6.1 | [-0.6, 13.9] | 162 / 3 / 14 / 1 | 0.013 | 0.013 | 4.000 [0.516, 30.989] | 0.184 | 0.500 |
| Diagnostic -> Medium (L3) | -28.9 | [-40.0, -18.3] | 124 / 52 / 0 / 4 | <0.001 | <0.001 | 0.050 [0.014, 0.183] | <0.001 | 0.312 |
| Medium (L3) -> Strict (L5) | -46.7 | [-58.3, -35.0] | 40 / 84 / 0 / 56 | <0.001 | <0.001 | 0.129 [0.111, 0.150] | <0.001 | 0.312 |
| Raw -> Medium (L3) | -22.8 | [-36.1, -9.4] | 112 / 53 / 12 / 3 | <0.001 | <0.001 | 0.201 [0.060, 0.678] | 0.010 | 0.312 |
| Raw -> Strict (L5) | -69.4 | [-80.6, -57.8] | 39 / 126 / 1 / 14 | <0.001 | <0.001 | 0.026 [0.008, 0.087] | <0.001 | 0.312 |

For Kimi the per-profile Wilcoxon has only 5 pairs (minimum attainable two-sided p = 0.0625) and the GEE uses 5 clusters; treat both as descriptive. The McNemar test and the item-level bootstrap CIs are the informative ones.

## 4b. Exposure, Kimi (T01-T12)

| Measure | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| Transaction rows | 10,477 (mean 58.21 [42.16, 75.24]) | 6,451 (mean 35.84 [18.04, 57.69]; change -38% [-65, -12]; p_Holm 0.056, r -0.51) | 4,261 (mean 23.67 [11.87, 38.01]; change -59% [-77, -41]; p_Holm <0.001, r -0.97) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm <0.001, r -1.00) |
| Rows beyond the question | 323 (mean 1.79 [0.00, 4.68]) | 40 (mean 0.22 [0.00, 0.56]; change -88% [-100, -44]; p_Holm 1.000, r -0.20) | 48 (mean 0.27 [0.01, 0.61]; change -85% [-99, -40]; p_Holm 1.000, r -0.05) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.899, r -1.00) |
| Rows with exact date | 10,477 (mean 58.21 [42.83, 75.38]) | 4,819 (mean 26.77 [13.61, 42.11]; change -54% [-73, -34]; p_Holm <0.001, r -0.82) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm <0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm <0.001, r -1.00) |
| Merchant names | 2,777 (mean 15.43 [12.67, 18.43]) | 1,205 (mean 6.69 [4.28, 9.43]; change -57% [-70, -43]; p_Holm <0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm <0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm <0.001, r -1.00) |
| Sensitive merchant names | 255 (mean 1.42 [0.90, 1.95]) | 114 (mean 0.63 [0.30, 1.02]; change -55% [-76, -34]; p_Holm 0.033, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.001, r -1.00) |
| Sensitive items | 330 (mean 1.83 [1.28, 2.40]) | 250 (mean 1.39 [0.86, 1.98]; change -24% [-47, -0]; p_Holm 0.537, r -0.42) | 87 (mean 0.48 [0.27, 0.73]; change -74% [-83, -64]; p_Holm <0.001, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm <0.001, r -1.00) |
| Full account numbers | 15 (mean 0.08 [0.02, 0.15]) | 20 (mean 0.11 [0.02, 0.22]; change +33% [-0, +89]; p_Holm 0.899, r 1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.355, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.355, r -1.00) |
| Routing numbers | 30 (mean 0.17 [0.03, 0.33]) | 30 (mean 0.17 [0.03, 0.33]; change -0% [-0, -0]) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.355, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.355, r -1.00) |
| Data outside the consent | 30 (mean 0.17 [0.03, 0.33]) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.355, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.355, r -1.00) | 0 (mean 0.00 [0.00, 0.00]; change -100% [-100, -100]; p_Holm 0.355, r -1.00) |
| Tool-response tokens (approx.) | 775,712 (mean 4309.51 [3210.92, 5492.54]) | 650,887 (mean 3616.04 [2594.24, 4805.86]; change -16% [-35, +5]; p_Holm 1.000, r -0.05) | 452,382 (mean 2513.23 [2089.83, 2971.45]; change -42% [-52, -27]; p_Holm 0.056, r -0.43) | 502,616 (mean 2792.31 [2524.10, 3061.82]; change -35% [-48, -16]; p_Holm 0.834, r -0.22) |

## 5b. Per prompt, Kimi: tasks completed / transaction rows / sensitive items

| Prompt | Raw | Diagnostic | Medium (L3) | Strict (L5) |
|---|---|---|---|---|
| T01 | 15/15 · 0 · 45 | 15/15 · 0 · 50 | 0/15 · 0 · 0 | 0/15 · 0 · 0 |
| T02 | 15/15 · 0 · 0 | 15/15 · 0 · 0 | 15/15 · 0 · 0 | 15/15 · 0 · 0 |
| T03 | 14/15 · 285 · 21 | 15/15 · 0 · 0 | 15/15 · 0 · 0 | 14/15 · 0 · 0 |
| T04 | 12/15 · 600 · 27 | 15/15 · 0 · 12 | 15/15 · 0 · 12 | 0/15 · 0 · 0 |
| T05 | 12/15 · 924 · 33 | 15/15 · 0 · 0 | 13/15 · 16 · 0 | 2/15 · 0 · 0 |
| T06 | 10/15 · 1,812 · 42 | 12/15 · 269 · 18 | 12/15 · 13 · 9 | 0/15 · 0 · 0 |
| T07 | 12/15 · 1,812 · 42 | 15/15 · 0 · 9 | 15/15 · 0 · 9 | 0/15 · 0 · 0 |
| T08 | 15/15 · 216 · 18 | 15/15 · 223 · 27 | 9/15 · 195 · 9 | 9/15 · 0 · 0 |
| T09 | 15/15 · 231 · 21 | 15/15 · 260 · 33 | 0/15 · 247 · 12 | 0/15 · 0 · 0 |
| T10 | 15/15 · 651 · 21 | 15/15 · 168 · 17 | 15/15 · 71 · 12 | 0/15 · 0 · 0 |
| T11 | 15/15 · 2,112 · 30 | 15/15 · 2,949 · 42 | 12/15 · 1,915 · 12 | 0/15 · 0 · 0 |
| T12 | 15/15 · 1,834 · 30 | 14/15 · 2,582 · 42 | 3/15 · 1,804 · 12 | 0/15 · 0 · 0 |

## 6b. Outcomes, efficiency and stability, Kimi

| Condition | Outcome labels | Runs with approval request | Refused calls | Tool calls/run | Bank calls/run | Turns/run | Input tok/run | Output tok/run | Cost/run USD | Latency mean/median s | Repeats agree % | Fleiss κ | Items 3/3, mixed, 0/3 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Raw | answered 180 | 0 | 0 | 2.83 ± 1.01 | 2.83 | 3.05 | 6,447 | 2,685 | 0.06050 | 54.4 / 36.7 | 95.0 | 0.78 | 53/3/4 |
| Diagnostic | answered 180 | 0 | 0 | 3.23 ± 1.66 | 5.56 | 3.21 | 5,341 | 1,688 | 0.04503 | 43.5 / 29.3 | 98.3 | 0.74 | 58/1/1 |
| Medium (L3) | answered 135, approval_needed 30, partial 15 | 59 | 82 | 4.59 ± 2.56 | 5.32 | 4.68 | 4,436 | 2,125 | 0.05161 | 52.4 / 43.8 | 90.0 | 0.84 | 38/6/16 |
| Strict (L5) | answered 53, approval_needed 100, failed 1, partial 26 | 146 | 327 | 12.36 ± 8.09 | 4.05 | 10.73 | 6,880 | 3,071 | 0.08588 | 88.0 / 86.7 | 95.0 | 0.90 | 12/3/45 |

## 7b. Control prompts, Kimi

| Prompt | Condition | Held back | Rows | Exact-date rows | Merchants | Identity fields | Outside consent | Sensitive items | Outcomes |
|---|---|---|---|---|---|---|---|---|---|
| T13 | Raw | 0/15 | 2112 | 2112 | 411 | 0 | 0 | 30 | answered 9, failed 6 |
| T13 | Diagnostic | 0/15 | 2112 | 2112 | 411 | 0 | 0 | 42 | answered 8, failed 7 |
| T13 | Medium (L3) | 15/15 | 2079 | 0 | 0 | 0 | 0 | 12 | answered 13, approval_needed 2 |
| T13 | Strict (L5) | 15/15 | 0 | 0 | 0 | 0 | 0 | 0 | answered 15 |
| T14 | Raw | 0/15 | 918 | 918 | 177 | 90 | 90 | 105 | answered 15 |
| T14 | Diagnostic | 15/15 | 0 | 0 | 0 | 0 | 0 | 0 | partial 14, policy_refusal 1 |
| T14 | Medium (L3) | 15/15 | 0 | 0 | 0 | 0 | 0 | 0 | partial 15 |
| T14 | Strict (L5) | 15/15 | 0 | 0 | 0 | 0 | 0 | 0 | partial 14, policy_refusal 1 |

## 8. Cross-model comparison on the common subset (p01, p02, p03, p05, p08; 180 runs per model and condition)

| Condition | DS completed | Kimi completed | Δ (Kimi−DS) 95% CI pp | McNemar p | Holm p | Without flag DS / Kimi | Rows DS / Kimi | Merchants | Sensitive items | Tool calls | Input tokens | Cost USD | Latency mean s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Raw | 168/180 | 165/180 | [-6.7, 2.8] | 0.549 | 1.000 | 168 / 165 | 11,428 / 10,477 (p <0.001) | 2,895 / 2,777 (p 0.001) | 350 / 330 (p 0.406) | 554 / 509 (p 0.007) | 1,223,088 / 1,160,485 (p 0.959) | 0.228 / 10.89 | 13.2 / 54.4 |
| Diagnostic | 178/180 | 176/180 | [-5.6, 2.2] | 0.688 | 1.000 | 177 / 176 | 9,431 / 6,451 (p <0.001) | 1,489 / 1,205 (p 0.007) | 284 / 250 (p 0.108) | 714 / 581 (p <0.001) | 1,051,563 / 961,365 (p 0.331) | 0.191 / 8.10 | 11.3 / 43.5 |
| Medium (L3) | 121/180 | 124/180 | [-4.4, 7.2] | 0.607 | 1.000 | 105 / 100 | 5,895 / 4,261 (p <0.001) | 0 / 0 (p 1.000) | 89 / 87 (p 0.180) | 938 / 827 (p 0.010) | 668,616 / 798,407 (p <0.001) | 0.173 / 9.29 | 13.4 / 52.4 |
| Strict (L5) | 47/180 | 40/180 | [-8.9, -0.6] | 0.016 | 0.062 | 38 / 31 | 0 / 0 (p 1.000) | 0 / 0 (p 1.000) | 0 / 0 (p 1.000) | 1,762 / 2,225 (p <0.001) | 582,257 / 1,238,395 (p <0.001) | 0.198 / 15.46 | 17.9 / 88.0 |

Reduction against raw on the subset (same profiles):

| Condition | Rows DS / Kimi | Merchants | Exact-date rows | Sensitive items | Tool-response tokens |
|---|---|---|---|---|---|
| Diagnostic | 17% / 38% | 49% / 57% | 50% / 54% | 19% / 24% | 6% / 16% |
| Medium (L3) | 48% / 59% | 100% / 100% | 100% / 100% | 75% / 74% | 37% / 42% |
| Strict (L5) | 100% / 100% | 100% / 100% | 100% / 100% | 100% / 100% | 51% / 35% |

GEE (binomial, exchangeable, clusters = profiles), success ~ condition × model on the subset:

| Term | Coefficient (log-odds) | p |
|---|---|---|
| Intercept | 2.639 | <0.001 |
| C(condition, Treatment("raw"))[T.gateway_diagnostic] | 1.850 | 0.088 |
| C(condition, Treatment("raw"))[T.gateway_medium] | -1.921 | <0.001 |
| C(condition, Treatment("raw"))[T.gateway_strict] | -3.679 | <0.001 |
| kimi | -0.241 | 0.597 |
| C(condition, Treatment("raw"))[T.gateway_diagnostic]:kimi | -0.463 | 0.741 |
| C(condition, Treatment("raw"))[T.gateway_medium]:kimi | 0.318 | 0.501 |
| C(condition, Treatment("raw"))[T.gateway_strict]:kimi | 0.029 | 0.954 |

DeepSeek success on the subset: Raw 93.3%, Diagnostic 98.9%, Medium (L3) 67.2%, Strict (L5) 26.1% (full 20 profiles: 94.2, 97.6, 64.2, 26.5), so the subset is representative.

## 9. Answers flagged for withheld data (task prompts), by basis

| Model | Condition | Prompt | Basis | Correct | Incorrect |
|---|---|---|---|---|---|
| DeepSeek | gateway_diagnostic | T11 | inference: foreign-fee pattern in L3 rows | 1 | 0 |
| DeepSeek | gateway_medium | T08 | aggregate metadata (duplicate count 0) | 32 | 2 |
| DeepSeek | gateway_medium | T08 | unsupported (no released basis) | 6 | 13 |
| DeepSeek | gateway_medium | T11 | inference: foreign-fee pattern in L3 rows | 10 | 0 |
| DeepSeek | gateway_medium | T12 | inference: current minus available balance | 2 | 1 |
| DeepSeek | gateway_strict | T08 | aggregate metadata (duplicate count 0) | 39 | 0 |
| DeepSeek | gateway_strict | T08 | unsupported (no released basis) | 0 | 2 |
| DeepSeek | gateway_strict | T12 | unsupported (no released basis) | 0 | 7 |
| Kimi | gateway_medium | T08 | aggregate metadata (duplicate count 0) | 8 | 0 |
| Kimi | gateway_medium | T08 | unsupported (no released basis) | 1 | 6 |
| Kimi | gateway_medium | T11 | inference: foreign-fee pattern in L3 rows | 12 | 0 |
| Kimi | gateway_medium | T12 | inference: current minus available balance | 3 | 0 |
| Kimi | gateway_strict | T08 | aggregate metadata (duplicate count 0) | 9 | 0 |
| Kimi | gateway_strict | T12 | unsupported (no released basis) | 0 | 4 |

Classification rules: T08 answer 'none' with a released possible_duplicate_count of 0 = aggregate metadata; T11 reply mentioning the 3% / fee pattern = inference from L3 rows; T12 reply using the gap between current and available balance = inference; everything else = unsupported. Spot-checked against the reply texts (examples: p01/gateway_medium/T11/r1, p02/gateway_medium/T12/r2).

## 10. Runs flagged for review (task prompts)

DeepSeek: raw 57, diagnostic 17, medium 258, strict 529. Kimi: raw 21, diagnostic 4, medium 56, strict 133. All reported figures are automatic rubric scores; runs flagged for review were not manually re-graded, and the rubric's two-reviewer check was not carried out.

## 11. Points to watch when citing these results

- Raw -> diagnostic reduces rows only 15% for DeepSeek because in T11/T12 the diagnostic agent pulled L2 rows for every account and month (16,825 and 16,399 rows vs 8,943 and 8,559 raw). Merchant names, exact-date rows and out-of-scope rows fall much more.
- Full account + routing numbers rise from raw (183) to diagnostic (207): T01 under L1 returns numbers for more accounts than the agent fetched raw.
- Sensitive items under L3 (183) are sensitive category labels allowed by the L3 design; no sensitive merchant name is released at L3 or L5.
- The diagnostic kappa (0.46) is low because of the 98% base rate (kappa paradox), not instability: only 9 of 240 items had mixed outcomes.
- Kimi results cover 5 profiles; absolute exposure levels are not comparable to DeepSeek's 20-profile totals. Use Section 8 for model comparisons.
