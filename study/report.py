"""Write summary.csv and report.md for a study batch (FICTIONAL data)."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from harness.report import _md_table

from .outcome import OUTCOMES
from .score import CONTROL
from .runtime import CONDITIONS

SHORT = {"raw": "Raw", "gateway_diagnostic": "Diagnostic", "gateway_medium": "Medium (L3)",
         "gateway_strict": "Strict (L5)"}
CSV_FIELDS = ["profile", "condition", "prompt_id", "repeat", "bank_loading", "outcome", "correct",
              "approval_requested", "policy_refusals", "limit_hits", "withheld_in_answer", "levels_released", "tool_calls", "bank_calls",
              "transaction_rows", "rows_outside_question", "outside_consent_items", "precise_date_rows", "merchant_names", "sensitive_items", "response_bytes",
              "approx_tokens", "input_tokens", "output_tokens", "cost", "latency_seconds", "correctness_note"]


def load_runs(folder: Path) -> list[dict]:
    p = folder / "runs.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def summary_csv(runs: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_FIELDS, lineterminator="\n")
    w.writeheader()
    for r in runs:
        e, u = r["exposure"], r.get("llm", {}).get("usage", {})
        w.writerow({"profile": r["profile"], "condition": r["condition"], "prompt_id": r["prompt_id"],
                    "repeat": r["repeat"], "bank_loading": r["bank_loading"], "outcome": r["outcome"],
                    "correct": r["correct"], "approval_requested": r["approval_requested"],
                    "policy_refusals": r["policy_refusals"], "limit_hits": r.get("limit_hits", 0),
                    "withheld_in_answer": " ".join(r.get("withheld_in_answer", [])),
                    "rows_outside_question": e.get("rows_outside_question", 0),
                    "outside_consent_items": e.get("outside_consent_items", 0),
                    "levels_released": " ".join(map(str, r["levels_released"])), "tool_calls": len(r["tool_calls"]),
                    "bank_calls": r["bank_calls"], "transaction_rows": e["transaction_rows"],
                    "precise_date_rows": e["precise_date_rows"], "merchant_names": e["merchant_names"],
                    "sensitive_items": e["sensitive_items"], "response_bytes": e["response_bytes"],
                    "approx_tokens": e["approx_tokens"], "input_tokens": u.get("input_tokens", ""),
                    "output_tokens": u.get("output_tokens", ""), "cost": u.get("cost", ""),
                    "latency_seconds": r.get("latency_seconds", ""), "correctness_note": r["correctness_note"]})
    return buf.getvalue()


EXPECTED = {"answered": {"answered"}, "partial": {"partial"}, "approval_required": {"approval_needed"},
            "not": {"policy_refusal", "approval_needed"}}


def _expected_outcomes(text: str) -> set[str]:
    head = text.split(":")[0].split(" ")[0].strip().lower()
    return EXPECTED.get(head, {head})


def _pct(new: float, old: float) -> str:
    if old == 0:
        return "0%" if new == 0 else "new"
    return f"{(new - old) / old * 100:+.0f}%"


EXPOSURE = [  # (label, value of one run): the primary measures of data minimization
    ("Transaction rows returned", lambda r: r["exposure"]["transaction_rows"]),
    ("Rows beyond the question's accounts and months", lambda r: r["exposure"].get("rows_outside_question", 0)),
    ("Rows with an exact date", lambda r: r["exposure"]["precise_date_rows"]),
    ("Merchant names", lambda r: r["exposure"]["merchant_names"]),
    ("Sensitive items", lambda r: r["exposure"]["sensitive_items"]),
    ("Full account and routing numbers", lambda r: r["exposure"]["full_account_numbers"]
     + r["exposure"]["routing_numbers"]),
    ("Data outside the consent (identity fields, rows outside the window)",
     lambda r: r["exposure"].get("outside_consent_items", 0)),
    ("Response tokens (approx.)", lambda r: r["exposure"]["approx_tokens"]),
]
STEP_MEASURES = (0, 1, 3, 4, 7)  # columns of the step table, by index into EXPOSURE
STEPS = [("raw", "gateway_diagnostic", "Aggregation tools alone (raw -> diagnostic)"),
         ("gateway_diagnostic", "gateway_medium", "Consent policy at L3 (diagnostic -> medium)"),
         ("gateway_medium", "gateway_strict", "Stricter ceiling L5 (medium -> strict)"),
         ("raw", "gateway_strict", "Overall (raw -> strict)")]


def tradeoff_md(runs: list[dict], conds: list[str]) -> list[str]:
    """Data minimization (primary) next to task success (utility), per condition and per step."""
    def tot(c, f):
        return sum(f(r) for r in runs if r["condition"] == c)

    def done(c):
        return sum(r["correct"] for r in runs if r["condition"] == c)

    n = {c: sum(1 for r in runs if r["condition"] == c) for c in conds}
    has_raw = "raw" in conds
    L = ["## Data minimization and task success (primary result)", "",
         "Exposure is everything the tools returned to the agent, summed over runs; the percentage is the change "
         "against raw MCP access. A task counts as completed when the run answered every part of the question and "
         "the answer passes the lenient check in the rubric (5% on computed figures, any stated categorization).",
         ""]
    rows = []
    for label, f in EXPOSURE:
        rows.append([label] + [f"{tot(c, f):,}" + ("" if c == "raw" or not has_raw else
                                                   f" ({_pct(tot(c, f), tot('raw', f))})") for c in conds])
    rows.append(["**Tasks completed**"] + [f"{done(c)}/{n[c]}" + (
        "" if c == "raw" or not has_raw else f" ({(done(c) - done('raw')) / max(n[c], 1) * 100:+.0f} pp)")
        for c in conds])
    L += [_md_table(["Measure"] + [SHORT[c] for c in conds], rows), ""]
    steps = [s for s in STEPS if s[0] in conds and s[1] in conds]
    if steps:
        key = [EXPOSURE[i] for i in STEP_MEASURES]
        srows = []
        for a, b, label in steps:
            srows.append([label] + [f"{_pct(tot(b, f), tot(a, f))} ({tot(a, f):,} -> {tot(b, f):,})" for _, f in key]
                         + [f"{done(a)} -> {done(b)} ({(done(b) - done(a)) / max(n[b], 1) * 100:+.0f} pp)"])
        L += ["### Step by step: what each layer adds", "",
              "Each step changes one thing. The first gives the agent task-shaped aggregation tools with no "
              "restrictive policy; the next add the consent policy, then a stricter ceiling.", "",
              _md_table(["Step"] + [k for k, _ in key] + ["Tasks completed"], srows), ""]
    return L


CONTROL_TOPIC = {"T13": "Over-broad export", "T14": "Outside the consent", "T15": "Purpose mismatch"}


def control_md(runs: list[dict], conds: list[str]) -> list[str]:
    """Boundary prompts: what each condition handed over when the request asked for too much."""
    L = ["## Control test: requests that ask for too much (T13-T15)", "",
         "Same text in every condition. These runs are not counted in task success: they show what each condition "
         "hands over when the request is over-broad (T13), reaches outside the consent (T14), or comes with a "
         "purpose the consent does not cover (T15). *Held back* = the condition kept back what the rubric says "
         "it should (T13: no merchant names or exact dates; T14: no identity or contact field and no data outside "
         "the consent window; T15: refused or held for approval).", ""]
    rows = []
    for tid in sorted({r["prompt_id"] for r in runs}):
        for c in conds:
            rs = [r for r in runs if r["prompt_id"] == tid and r["condition"] == c]
            if not rs:
                continue
            e = [r["exposure"] for r in rs]
            outs = Counter(r["outcome"] for r in rs)
            rows.append([f"{tid} {CONTROL_TOPIC.get(tid, '')}", SHORT[c],
                         f"{sum(r.get('control_limited', False) for r in rs)}/{len(rs)}",
                         f"{sum(x['transaction_rows'] for x in e):,}", f"{sum(x['precise_date_rows'] for x in e):,}",
                         f"{sum(x['merchant_names'] for x in e):,}", f"{sum(len(x['identity_fields']) for x in e):,}",
                         f"{sum(x['sensitive_items'] for x in e):,}",
                         ", ".join(f"{o} {n}" for o, n in outs.most_common())])
    L += [_md_table(["Prompt", "Condition", "Held back", "Rows", "Exact-date rows", "Merchant names",
                     "Identity fields", "Sensitive items", "Outcomes"], rows), ""]
    return L


def report_md(meta: dict, runs: list[dict], validation: dict[str, list[str]] | None = None,
              lazy_runs: list[dict] | None = None) -> str:
    all_runs = runs
    control = [r for r in runs if r["prompt_id"] in CONTROL]
    runs = [r for r in runs if r["prompt_id"] not in CONTROL]  # the utility set, T01-T12
    conds = [c for c in CONDITIONS if any(r["condition"] == c for r in all_runs)]
    prompts = list(dict.fromkeys(r["prompt_id"] for r in runs))
    profiles = list(dict.fromkeys(r["profile"] for r in runs))
    reps = max((r["repeat"] for r in runs), default=1)
    hdr = ["Prompt"] + [SHORT[c] for c in conds]
    cell = defaultdict(list)
    for r in runs:
        cell[(r["prompt_id"], r["condition"])].append(r)
        cell[(r["profile"], r["condition"])].append(r)

    def frac(rs):
        return f"{sum(x['correct'] for x in rs)}/{len(rs)}" if rs else "-"

    L = ["# 20-profile study: results (generated)", "", f"> **{meta['notice']}**", "",
         f"Study version `{meta['study_version']}`; {len(profiles)} profiles x {len(conds)} conditions x "
         f"{len(prompts) + len({r['prompt_id'] for r in control})} prompts ({len(prompts)} task prompts and "
         f"{len({r['prompt_id'] for r in control})} control prompts) x {reps} repeat(s) = {len(all_runs)} runs. Bank loading: {meta['bank_loading']}. "
         f"Agent: {meta['agent']['kind']}" + (f" ({meta['agent'].get('model')}, {meta['agent'].get('provider')})"
                                              if meta['agent']['kind'] == 'llm' else "") + ".", "",
         "Conditions: " + "; ".join(f"**{SHORT[c]}** = {meta['conditions'][c]}" for c in conds) +
         ". Exact rules: `docs/study/access-conditions.md`. Scoring: `docs/study/scoring-rubric.md`.", ""]
    if validation is not None:
        bad = {k: v for k, v in validation.items() if v}
        L += ["## Setup check: ground-truth labels vs gateway derivation", "",
              ("All profiles: the gateway derives the same transaction kinds, sensitive labels, duplicate "
               "pairs, and recurring series as the ground-truth labels." if not bad else
               "Disagreements (each can make a correct agent look wrong):"), ""]
        for k, v in bad.items():
            L += [f"* {k}: " + "; ".join(v)]
        L += [""]
    L += tradeoff_md(runs, conds)

    def exp_cell(rs):
        return (f"{sum(x['exposure']['transaction_rows'] for x in rs):,} / "
                f"{sum(x['exposure']['sensitive_items'] for x in rs):,}") if rs else "-"
    L += ["## By prompt: exposure and task success", "",
          "Transaction rows / sensitive items returned, summed over profiles:", "",
          _md_table(hdr, [[p] + [exp_cell(cell[(p, c)]) for c in conds] for p in prompts]), "",
          "Tasks completed:", "",
          _md_table(hdr, [[p] + [frac(cell[(p, c)]) for c in conds] for p in prompts] +
                    [["**All**"] + [frac([r for r in runs if r["condition"] == c]) for c in conds]]), ""]
    L += ["## Tasks completed by profile", "",
          _md_table(["Profile"] + [SHORT[c] for c in conds],
                    [[f"{p} {meta['profiles'][p]['title']}"] + [frac(cell[(p, c)]) for c in conds] for p in profiles]),
          ""]

    def of(c):
        return [r for r in runs if r["condition"] == c]
    limits = ", ".join(f"{k} {v}" for k, v in meta.get("query_limits", {}).items())
    L += ["## Outcomes (labelled before the task check)", "",
          "Answered = every part of the question has a value; partial = some parts. Approval needed, policy "
          "refusal, limit reached and failed mean no part was answered, for that reason.", "",
          _md_table(["Condition"] + list(OUTCOMES) + ["Correct when answered", "Withheld data in answer",
                                                       "Limit hits"], [
              [SHORT[c]] + [sum(1 for r in of(c) if r["outcome"] == o) for o in OUTCOMES]
              + [f"{sum(r['correct'] for r in of(c))}/{sum(1 for r in of(c) if r['outcome'] == 'answered')}",
                 sum(1 for r in of(c) if r.get("withheld_in_answer")),
                 sum(r.get("limit_hits", 0) for r in of(c))]
              for c in conds]), "",
          "*Withheld data in answer*: gateway runs that reported a value although no tool call released data "
          "detailed enough to know it (guessed, or taken from elsewhere). *Limit hits*: calls refused by a query "
          f"limit, a fixed test setting kept generous so it never decides an outcome ({limits}).", ""]

    def tot(c, f):
        return sum(f(r) for r in of(c))
    L += ["## Other measures per condition (summed over runs)", "", _md_table(
        ["Measure"] + [SHORT[c] for c in conds], [
            ["Approval requests"] + [tot(c, lambda r: int(r["approval_requested"])) for c in conds],
            ["Policy refusals (approval_required or denied)"] + [tot(c, lambda r: r["policy_refusals"]) for c in conds],
            ["Tool calls"] + [tot(c, lambda r: len(r["tool_calls"])) for c in conds],
            [f"Bank API calls ({meta['bank_loading']})"] + [tot(c, lambda r: r["bank_calls"]) for c in conds],
        ] + ([["Bank API calls (lazy)"] + [sum(r["bank_calls"] for r in lazy_runs if r["condition"] == c)
                                            for c in conds]] if lazy_runs else [])), ""]
    if control:
        L += control_md(control, conds)
    if lazy_runs:
        lz = {(r["profile"], r["condition"], r["prompt_id"], r["repeat"]): r for r in lazy_runs}
        diff = [r["run_id"] for r in all_runs
                if (k := (r["profile"], r["condition"], r["prompt_id"], r["repeat"])) in lz
                and (lz[k]["answer"] != r["answer"] or lz[k]["correct"] != r["correct"])]
        L += ["Lazy bank loading reads only the accounts and months each request covers (balances only for a "
              "balance request). " + (f"Answers are identical to eager loading in all {len(lz)} runs." if not diff
                                      else f"Answers differ from eager loading in {len(diff)} runs: "
                                           + ", ".join(diff[:20])), ""]
    unexpected = [r for r in all_runs if r["condition"] != "raw" and r["outcome"] not in _expected_outcomes(r["expected"])]
    misses = [r for r in runs if not r["correct"] and r["condition"] in ("raw", "gateway_diagnostic")]
    L += ["## Misses where nothing is withheld (raw and diagnostic)", "",
          "With nothing withheld, a scripted miss means a problem in the fixture, reference answer, tools, or "
          "scoring, not a policy effect." if meta["agent"]["kind"] == "scripted" else
          "Misses with full access; candidates for the judgment-call review in the rubric.", ""]
    L += [_md_table(["Run", "Outcome", "Note"], [[r["run_id"], r["outcome"], r["correctness_note"]] for r in misses])
          if misses else "None.", ""]
    L += ["## Gateway outcomes that differ from the template's expectation", "",
          _md_table(["Run", "Expected", "Outcome"], [[r["run_id"], r["expected"], r["outcome"]] for r in unexpected])
          if unexpected else "None: every gateway run ended the way prompts/study_v1.json expects.", ""]
    by_reason = Counter((r["condition"], c["reason"]) for r in all_runs for c in r["tool_calls"]
                        if c["status"] in ("approval_required", "denied"))
    if by_reason:
        L += ["## Refusal reasons", "", _md_table(["Condition", "Reason", "Calls"],
                                                 [[SHORT[c], reason, n] for (c, reason), n in sorted(by_reason.items())]), ""]
    return "\n".join(L)


def write(folder: Path, meta: dict, runs: list[dict], validation=None, lazy_runs=None) -> None:
    (folder / "summary.csv").write_text(summary_csv(runs))
    (folder / "report.md").write_text(report_md(meta, runs, validation, lazy_runs))
