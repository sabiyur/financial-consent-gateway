"""Write the run output: full traces (JSON), a flat summary (CSV), and a
generated report (Markdown). Everything here is derived from the run; nothing
is typed in by hand."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

SUMMARY_COLUMNS = [
    "prompt_id", "case", "outcome", "correct", "approval_requested", "levels_released", "tool_calls",
    "denials", "bank_calls", "identity_fields", "full_account_numbers", "routing_numbers",
    "masked_account_numbers", "transaction_rows", "precise_date_rows", "merchant_names",
    "sensitive_merchants", "sensitive_category_values", "response_bytes", "bytes_excluding_discovery",
    "response_fields", "approx_tokens",
]
CASE_SHORT = {"gateway_l3": "Gateway L3", "gateway_l5": "Gateway L5", "raw_baseline": "Raw baseline"}


def summary_rows(results: dict) -> list[dict]:
    rows = []
    for r in results["runs"]:
        e = r["exposure"]
        rows.append({
            "prompt_id": r["prompt_id"], "case": r["case"], "outcome": r["outcome"], "correct": r["correct"],
            "approval_requested": r["approval_requested"],
            "levels_released": " ".join(f"L{x}" if isinstance(x, int) else x for x in r["levels_released"]) or "-",
            "tool_calls": len(r["tool_calls"]),
            "denials": sum(1 for c in r["tool_calls"] if c["status"] in ("denied", "approval_required", "error")),
            "bank_calls": r["bank_calls"],
            "identity_fields": " ".join(e["identity_fields"]) or "-",
            **{k: e[k] for k in ("full_account_numbers", "routing_numbers", "masked_account_numbers",
                                 "transaction_rows", "precise_date_rows", "merchant_names",
                                 "sensitive_merchants")},
            "sensitive_category_values": " ".join(e["sensitive_category_values"]) or "-",
            "response_bytes": e["response_bytes"], "bytes_excluding_discovery": r["bytes_excluding_discovery"],
            "response_fields": e["response_fields"], "approx_tokens": e["approx_tokens"],
        })
    return rows


def to_csv(results: dict) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=SUMMARY_COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(summary_rows(results))
    return buf.getvalue()


def _md_table(header: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def to_markdown(results: dict) -> str:
    runs = results["runs"]
    cases = list(results["cases"])
    by = {(r["prompt_id"], r["case"]): r for r in runs}
    pids = list(results["prompts"])
    pids = [p for p in pids if any((p, c) in by for c in cases)]
    yes = lambda b: "yes" if b else "no"  # noqa: E731

    lines = [
        "# Workload results (generated)",
        "",
        "> **FICTIONAL data.** Produced by `python -m harness` with a **deterministic scripted test agent, "
        "not an LLM**. These are prototype results from controlled scenarios on Sandbox Bank's synthetic "
        "fixture. They are not evidence about real banks, real AI agents, or production systems. Expected "
        "behavior is in `prompts/workload.json`; this file is actual run output only.",
        "",
        "Cases:",
        "",
    ]
    lines += [f"* **{CASE_SHORT[c]}**: {results['cases'][c]}" for c in cases]
    lines += ["", f"Workload version {results['workload_version']}. Each prompt ran in a fresh session and, for "
              "the gateway, a fresh store holding only that prompt's consent. Nobody approved any request "
              "during the run.", ""]

    # 1. Outcome and correctness
    lines += ["## 1. Outcome and task correctness", ""]
    hdr = ["Prompt", "Topic"] + [CASE_SHORT[c] for c in cases]
    rows = []
    for p in pids:
        cells = []
        for c in cases:
            r = by.get((p, c))
            if not r:
                cells.append("-")
                continue
            lv = " ".join(f"L{x}" for x in r["levels_released"] if isinstance(x, int))
            cells.append(f"{r['outcome']}{' (' + lv + ')' if lv else ''}, {'correct' if r['correct'] else 'not correct'}")
        rows.append([p, _topic(results, p)] + cells)
    lines += [_md_table(hdr, rows), ""]
    tot = ["**Correct answers**", ""] + [
        f"**{sum(1 for p in pids if by.get((p, c), {}).get('correct'))} of {len(pids)}**" for c in cases]
    lines[-2] += "\n" + "| " + " | ".join(tot) + " |"

    # 2. Exposure by category, totals per case
    lines += ["## 2. Privacy exposure by category (all prompts)", "",
              "Counts are summed over prompts. \"Prompts with ...\" counts prompts where at least one item of that "
              "kind reached the agent.", ""]
    metrics = [
        ("Prompts with direct identifiers", lambda r: bool(r["exposure"]["identity_fields"])),
        ("Prompts with full account numbers", lambda r: r["exposure"]["full_account_numbers"] > 0),
        ("Prompts with routing numbers", lambda r: r["exposure"]["routing_numbers"] > 0),
        ("Prompts with masked account numbers", lambda r: r["exposure"]["masked_account_numbers"] > 0),
        ("Transaction rows returned", lambda r: r["exposure"]["transaction_rows"]),
        ("Rows with a precise date", lambda r: r["exposure"]["precise_date_rows"]),
        ("Merchant names / descriptions (distinct per prompt)", lambda r: r["exposure"]["merchant_names"]),
        ("Sensitive merchants (distinct per prompt)", lambda r: r["exposure"]["sensitive_merchants"]),
        ("Prompts naming a sensitive category", lambda r: bool(r["exposure"]["sensitive_category_values"])),
        ("Response bytes", lambda r: r["exposure"]["response_bytes"]),
        ("Response bytes excluding discovery calls", lambda r: r["bytes_excluding_discovery"]),
        ("Approximate tokens (bytes / 4)", lambda r: r["exposure"]["approx_tokens"]),
        ("MCP tool calls", lambda r: len(r["tool_calls"])),
        ("Sandbox Bank API calls", lambda r: r["bank_calls"]),
        ("Correct answers", lambda r: r["correct"]),
    ]
    rows = []
    for name, f in metrics:
        rows.append([name] + [sum(int(f(by[(p, c)])) for p in pids if (p, c) in by) for c in cases])
    lines += [_md_table(["Measure"] + [CASE_SHORT[c] for c in cases], rows), ""]

    # 3. Per prompt detail
    lines += ["## 3. Per prompt", ""]
    for p in pids:
        lines += [f"### {p}: {_topic(results, p)}", "", f"> {results['prompts'][p]}", "",
                  "*Test prompt written for this evaluation, not a verbatim user prompt.*", ""]
        hdr = ["", *[CASE_SHORT[c] for c in cases]]
        def cell(c, f):
            r = by.get((p, c))
            return f(r) if r else "-"
        rows = [
            ["Expected", *[cell(c, lambda r: r["expected"]) for c in cases]],
            ["Outcome", *[cell(c, lambda r: r["outcome"] + (", approval requested" if r["approval_requested"] else ""))
                          for c in cases]],
            ["Correct", *[cell(c, lambda r: f"{yes(r['correct'])}: {r['correctness_note']}") for c in cases]],
            ["Tool calls", *[cell(c, lambda r: "<br>".join(_call(x) for x in r["tool_calls"])) for c in cases]],
            ["Answer", *[cell(c, lambda r: _answer(r["answer"])) for c in cases]],
            ["Rows / precise-date rows", *[cell(c, lambda r: f"{r['exposure']['transaction_rows']} / "
                                                         f"{r['exposure']['precise_date_rows']}") for c in cases]],
            ["Identifiers", *[cell(c, lambda r: _ids(r["exposure"])) for c in cases]],
            ["Merchants (sensitive)", *[cell(c, lambda r: f"{r['exposure']['merchant_names']} "
                                                      f"({r['exposure']['sensitive_merchants']})") for c in cases]],
            ["Bytes / bank calls", *[cell(c, lambda r: f"{r['exposure']['response_bytes']} / {r['bank_calls']}")
                                     for c in cases]],
        ]
        notes = [cell(c, lambda r: "; ".join(r["agent_notes"]) or "-") for c in cases]
        rows.append(["Agent notes", *notes])
        lines += [_md_table(hdr, rows), ""]

    lines += ["## Reading these results", "",
              "* The agent is a fixed script. A real LLM agent may call different tools, ask for more or less "
              "detail, or compute wrongly from raw rows. This run measures what each server releases to a "
              "well-behaved client, not how a model behaves.",
              "* Against the raw baseline, the script computes answers with the gateway's own calculation rules, "
              "so the baseline's correctness reflects what was disclosed, not a different algorithm.",
              "* Exposure counts what reached the agent. The baseline also exposes tools the script did not need "
              "(identity, contact details, payment networks); an agent could call them at any time.",
              "* Correctness counts only complete answers. A denial or pending approval is scored not correct "
              "even where withholding was the intended privacy outcome.",
              "* Sandbox Bank API calls for the gateway include its source load (accounts and transactions for "
              "the consented accounts and window), which happens once per consent before any operation.", ""]
    return "\n".join(lines)


def _topic(results: dict, pid: str) -> str:
    r = next(r for r in results["runs"] if r["prompt_id"] == pid)
    return r.get("topic", "").replace("_", " ")


def _call(c: dict) -> str:
    args = ", ".join(f"{k}={json.dumps(v)}" for k, v in c["args"].items() if k not in ("consent_id", "request_id", "reason"))
    status = c["status"] + (f"/{c['reason']}" if c.get("reason") and c["reason"] != c["status"] else "")
    return f"`{c['tool']}({args})` → {status}".replace("|", "\\|")


def _answer(a) -> str:
    if not a:
        return "none"
    s = json.dumps(a, separators=(", ", ": "))
    return (s if len(s) <= 220 else s[:217] + "...").replace("|", "\\|")


def _ids(e: dict) -> str:
    parts = []
    if e["identity_fields"]:
        parts.append("identity: " + ", ".join(e["identity_fields"]))
    for k, label in (("full_account_numbers", "full acct"), ("routing_numbers", "routing"),
                     ("masked_account_numbers", "masked")):
        if e[k]:
            parts.append(f"{label} {e[k]}")
    return "; ".join(parts) or "none"


def write(results: dict, out: Path) -> dict[str, str]:
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "runs.json": json.dumps(results, indent=1, sort_keys=False) + "\n",
        "summary.csv": to_csv(results),
        "report.md": to_markdown(results),
    }
    for name, text in files.items():
        (out / name).write_text(text)
    return files
