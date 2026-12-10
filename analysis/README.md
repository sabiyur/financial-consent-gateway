# Statistical analysis for the paper

> **FICTIONAL data.** Everything here is computed from the synthetic study's run records.

These scripts produce every inferential statistic and the data figures (Figures 3-6 and S1) in
*Reveal Only What Is Needed: A Consent Gateway for Sharing Financial Data with AI Agents in Open
Finance*. They read only `results/study/llm/<model>/runs.jsonl` and call no model or tool.

| File | What it is |
|---|---|
| `extract.py` | Flattens both models' `runs.jsonl` into `runs_flat.csv` (one row per run) |
| `stats.py` | Bootstrap CIs, exact McNemar, GEE, Wilcoxon, Cochran's Q, Holm, repeat stability; writes `stats.json` |
| `report.py` | Writes `statistics_report.md`, which lists every test reported in the paper |
| `figs.py` | Redraws the data figures into `figures/` |
| `withheld_class.json` | Classification of answers flagged for withheld data (aggregate metadata, inference, unsupported); see report Section 9 |

The committed `stats.json`, `statistics_report.md`, `runs_flat.csv` and `figures/` are the outputs used
in the paper. Figures 1-2 are diagrams and are not generated here.

```bash
pip install pandas numpy scipy statsmodels matplotlib
python analysis/extract.py      # -> analysis/runs_flat.csv
python analysis/stats.py        # -> analysis/stats.json (seed 20261209, 10,000 bootstrap resamples)
python analysis/report.py       # -> analysis/statistics_report.md
python analysis/figs.py         # -> analysis/figures/*.png
```

Re-running `extract.py` and `stats.py` on the committed run records reproduces `stats.json` exactly.
Figure files can differ byte for byte across matplotlib versions while showing the same values.

**Condition names.** The run records keep the archived ids `raw`, `gateway_diagnostic`,
`gateway_medium` and `gateway_strict`. The paper calls them Raw API, Gateway L1 (Full detail),
Gateway L3 (Categorized rows) and Gateway L5 (Totals only).

**Review flags.** All reported figures are automatic rubric scores; runs flagged for review were not
manually re-graded, and the rubric's two-reviewer check was not carried out. The run records are
released in full so anyone can re-adjudicate them.
