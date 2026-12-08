"""Write summary.csv and report.md for a study batch (FICTIONAL data)."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from harness.report import _md_table

from .runtime import CONDITIONS

SHORT = {"raw": "Raw", "gateway_diagnostic": "Diagnostic", "gateway_medium": "Medium (L3)",
         "gateway_strict": "Strict (L5)"}
CSV_FIELDS = ["profile", "condition", "prompt_id", "repeat", "bank_loading", "outcome", "correct",
              "approval_requested", "policy_refusals", "levels_released", "tool_calls", "bank_calls",
              "transaction_rows", "precise_date_rows", "merchant_names", "sensitive_items", "response_bytes",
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
                    "policy_refusals": r["policy_refusals"],
                    "levels_released": " ".join(map(str, r["levels_released"])), "tool_calls": len(r["tool_calls"]),
                    "bank_calls": r["bank_calls"], "transaction_rows": e["transaction_rows"],
                    "precise_date_rows": e["precise_date_rows"], "merchant_names": e["merchant_names"],
                    "sensitive_items": e["sensitive_items"], "response_bytes": e["response_bytes"],
                    "approx_tokens": e["approx_tokens"], "input_tokens": u.get("input_tokens", ""),
                    "output_tokens": u.get("output_tokens", ""), "cost": u.get("cost", ""),
                    "latency_seconds": r.get("latency_seconds", ""), "correctness_note": r["correctness_note"]})
    return buf.getvalue()


def _expected_outcome(text: str) -> str:
    head = text.split(":")[0].split(" ")[0].strip().lower()
    return {"not": "not_answered"}.get(head, head)


def report_md(meta: dict, runs: list[dict], validation: dict[str, list[str]] | None = None,
              lazy_runs: list[dict] | None = None) -> str:
    conds = [c for c in CONDITIONS if any(r["condition"] == c for r in runs)]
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
         f"{len(prompts)} prompts x {reps} repeat(s) = {len(runs)} runs. Bank loading: {meta['bank_loading']}. "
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
    L += ["## Correct answers by prompt", "", _md_table(hdr, [[p] + [frac(cell[(p, c)]) for c in conds]
                                                              for p in prompts] +
                                                       [["**All**"] + [frac([r for r in runs if r["condition"] == c])
                                                                       for c in conds]]), ""]
    L += ["## Correct answers by profile", "",
          _md_table(["Profile"] + [SHORT[c] for c in conds],
                    [[f"{p} {meta['profiles'][p]['title']}"] + [frac(cell[(p, c)]) for c in conds] for p in profiles]),
          ""]
    outs = ["answered", "partial", "approval_required", "denied"]
    L += ["## Outcomes", "", _md_table(["Condition"] + outs, [
        [SHORT[c]] + [sum(1 for r in runs if r["condition"] == c and r["outcome"] == o) for o in outs]
        for c in conds]), ""]

    def tot(c, f):
        return sum(f(r) for r in runs if r["condition"] == c)
    L += ["## Disclosure and cost per condition (summed over runs)", "", _md_table(
        ["Measure"] + [SHORT[c] for c in conds], [
            ["Transaction rows returned"] + [tot(c, lambda r: r["exposure"]["transaction_rows"]) for c in conds],
            ["Rows with an exact date"] + [tot(c, lambda r: r["exposure"]["precise_date_rows"]) for c in conds],
            ["Merchant names"] + [tot(c, lambda r: r["exposure"]["merchant_names"]) for c in conds],
            ["Sensitive items"] + [tot(c, lambda r: r["exposure"]["sensitive_items"]) for c in conds],
            ["Response tokens (approx.)"] + [tot(c, lambda r: r["exposure"]["approx_tokens"]) for c in conds],
            ["Approval requests"] + [tot(c, lambda r: int(r["approval_requested"])) for c in conds],
            ["Policy refusals (approval_required or denied)"] + [tot(c, lambda r: r["policy_refusals"]) for c in conds],
            ["Tool calls"] + [tot(c, lambda r: len(r["tool_calls"])) for c in conds],
            [f"Bank API calls ({meta['bank_loading']})"] + [tot(c, lambda r: r["bank_calls"]) for c in conds],
        ] + ([["Bank API calls (lazy)"] + [sum(r["bank_calls"] for r in lazy_runs if r["condition"] == c)
                                            for c in conds]] if lazy_runs else [])), ""]
    if lazy_runs:
        lz = {(r["profile"], r["condition"], r["prompt_id"], r["repeat"]): r for r in lazy_runs}
        diff = [r["run_id"] for r in runs
                if (k := (r["profile"], r["condition"], r["prompt_id"], r["repeat"])) in lz
                and (lz[k]["answer"] != r["answer"] or lz[k]["correct"] != r["correct"])]
        L += ["Lazy bank loading reads only the accounts and months each request covers (balances only for a "
              "balance request). " + (f"Answers are identical to eager loading in all {len(lz)} runs." if not diff
                                      else f"Answers differ from eager loading in {len(diff)} runs: "
                                           + ", ".join(diff[:20])), ""]
    unexpected = [r for r in runs if r["condition"] != "raw" and _expected_outcome(r["expected"]) != r["outcome"]
                  and not (r["outcome"] == "approval_required" and _expected_outcome(r["expected"]) == "not_answered")]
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
    by_reason = Counter((r["condition"], c["reason"]) for r in runs for c in r["tool_calls"]
                        if c["status"] in ("approval_required", "denied"))
    if by_reason:
        L += ["## Refusal reasons", "", _md_table(["Condition", "Reason", "Calls"],
                                                 [[SHORT[c], reason, n] for (c, reason), n in sorted(by_reason.items())]), ""]
    return "\n".join(L)


def write(folder: Path, meta: dict, runs: list[dict], validation=None, lazy_runs=None) -> None:
    (folder / "summary.csv").write_text(summary_csv(runs))
    (folder / "report.md").write_text(report_md(meta, runs, validation, lazy_runs))
