"""Write the run output: full traces (JSON), a flat summary (CSV), and a
generated report (Markdown). Everything here is derived from the run, except
manual reviews: a person can overrule the automatic correctness check for a
(prompt, case) in ``manual_review.json`` next to ``runs.json``. The automatic
verdict is kept beside the reviewed one and every report says which answers
were reviewed by hand."""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

SUMMARY_COLUMNS = [
    "prompt_id", "case", "outcome", "correct", "approval_requested", "levels_released", "tool_calls",
    "denials", "bank_calls", "identity_fields", "full_account_numbers", "routing_numbers",
    "masked_account_numbers", "transaction_rows", "precise_date_rows", "merchant_names",
    "sensitive_merchants", "sensitive_category_values", "sensitive_items", "response_bytes", "bytes_excluding_discovery",
    "response_fields", "approx_tokens",
]
CASE_SHORT = {"gateway_l1": "Gateway L1", "gateway_l3": "Gateway L3", "gateway_l5": "Gateway L5", "raw_baseline": "Raw baseline"}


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
            "sensitive_items": e["sensitive_items"],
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


def agent_label(results: dict) -> str:
    """Who answered: the scripted test client, or the LLM agent's model."""
    return f"LLM agent: {results['agent']['model']}" if is_llm(results) else "scripted test client"


def to_markdown(results: dict) -> str:
    runs = results["runs"]
    cases = list(results["cases"])
    by = {(r["prompt_id"], r["case"]): r for r in runs}
    pids = list(results["prompts"])
    pids = [p for p in pids if any((p, c) in by for c in cases)]
    yes = lambda b: "yes" if b else "no"  # noqa: E731

    lines = [
        f"# Workload results, {agent_label(results)} (generated)",
        "",
        "> **FICTIONAL data.** " + agent_sentence(results) + " These are prototype results from controlled "
        "scenarios on Sandbox Bank's synthetic fixture. They are not evidence about real banks, real AI agents, "
        "or production systems. Expected behavior is in `prompts/workload.json`; this file is actual run output "
        "only.",
        "",
        "Cases:",
        "",
    ]
    lines += [f"* **{CASE_SHORT[c]}**: {results['cases'][c]}" for c in cases]
    if results.get("stopped"):
        st = results["stopped"]
        lines += ["", f"> **Incomplete run.** Stopped at {st['case']} {st['prompt_id']}: {st['error']}. "
                  "Only finished runs are shown; `--resume` runs the rest."]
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
        ("**Sensitive items** (identifiers + full account and routing numbers + sensitive merchants "
         "+ sensitive categories)", lambda r: r["exposure"]["sensitive_items"]),
        ("Prompts with any sensitive item", lambda r: r["exposure"]["sensitive_items"] > 0),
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

    lines += review_lines(results)
    lines += ["## Reading these results", "",
              *agent_caveats(results),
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


# ---------------------------------------------------------------------------
# Side-by-side view of the data each setup shared
# ---------------------------------------------------------------------------

MAX_ROWS = 4  # rows shown per list; the full lists are in runs.json


def shared_view(call: dict, body: dict, highlight: set[str] | None = None) -> dict:
    """The part of one response that carries data to the agent, with long row
    lists cut to MAX_ROWS. Boilerplate (basis text, schema names, exclusions)
    is dropped; status and refusal reasons are kept."""
    if "status" in body and call["tool"] not in ("list_accounts",):  # gateway envelope
        if body["status"] != "ok":
            return {k: body[k] for k in ("status", "reason", "message") if k in body}
        if call["tool"] == "describe_capabilities":
            g = body.get("grants", [{}])[0] if body.get("grants") else {}
            return {"consent": {k: g.get(k) for k in ("purposes", "accounts", "data_window", "restriction_level",
                                                      "data_categories")},
                    "never_released": body.get("non_overridable")}
        if call["tool"] in ("request_additional_consent", "get_approval_status"):
            return {k: body[k] for k in ("approval_status", "mfa_required", "prompt") if k in body}
        out = {"level": body.get("level")}
        res = dict(body.get("result", {}))
        res.pop("basis", None)
        res.pop("period", None)
        out.update(_trim(res, highlight or set()))
        cov = body.get("coverage", {})
        if cov:
            out["coverage"] = cov.get("status")
        return out
    return _trim(body, highlight or set())


def _trim(node, highlight: set[str]):
    """Cut long row lists to MAX_ROWS, keeping rows that hold a value from the
    reference answer (for example the $2,500 charge) so the relevant row shows."""
    if isinstance(node, dict):
        return {k: _trim(v, highlight) for k, v in node.items() if k != "page"}
    if isinstance(node, list):
        if len(node) > MAX_ROWS and all(isinstance(x, dict) for x in node):
            keep = list(range(MAX_ROWS))
            keep += [i for i, x in enumerate(node) if i >= MAX_ROWS
                     and highlight & {str(v) for v in x.values()}][:MAX_ROWS]
            out = [_trim(node[i], highlight) for i in sorted(keep)]
            return out + [f"... {len(node) - len(keep)} more"]
        return [_trim(x, highlight) for x in node]
    return node


def reference_values(ref) -> set[str]:
    """Values worth keeping visible when rows are cut: amounts and dates in the
    reference answer."""
    vals: set[str] = set()
    def walk(n):
        if isinstance(n, dict):
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)
        elif isinstance(n, str) and any(ch.isdigit() for ch in n) and "-" not in n[:1]:
            vals.add(n)
    walk(ref)
    return vals


def compact_json(node, indent: int = 0) -> str:
    """JSON with one line per flat object, so rows read as rows."""
    pad = " " * indent
    if isinstance(node, dict) and node and not all(not isinstance(v, (dict, list)) for v in node.values()):
        items = [f'{pad} {json.dumps(k)}: {compact_json(v, indent + 1).lstrip()}' for k, v in node.items()]
        return pad + "{\n" + ",\n".join(items) + "\n" + pad + "}"
    if isinstance(node, list) and node and any(isinstance(v, (dict, list)) for v in node):
        items = [compact_json(v, indent + 1) for v in node]
        return pad + "[\n" + ",\n".join(items) + "\n" + pad + "]"
    return pad + json.dumps(node, separators=(", ", ": "))


def solved(r: dict) -> tuple[str, str]:
    """Did the response answer what the user asked? (yes / partial / no, reason)."""
    if r["correct"]:
        return "yes", r["correctness_note"]
    verdict = "partial" if r["outcome"] == "partial" else "no"
    if r["agent_notes"]:
        return verdict, " ".join(r["agent_notes"])
    refused = [c for c in r["tool_calls"] if c["status"] in ("approval_required", "denied")]
    if refused:
        c = refused[0]
        return verdict, f"{c['tool']} returned {c['status']}; the user has not approved more detail."
    return verdict, r["correctness_note"]


def computed_by(r: dict) -> str:
    """Who did the work: the gateway, or the agent from raw bank records."""
    if r["case"] != "raw_baseline":
        if not r["answer"]:
            return "Nothing computed: the gateway released no result for this question."
        return "The gateway prepared the result inside its boundary; the agent only read what was released."
    tools = sorted({c["tool"] for c in r["tool_calls"]})
    return ("The wrapper did no logic: it returned the bank's raw records (" + ", ".join(tools) +
            ") and the agent computed the answer from them.")


def to_comparison(results: dict) -> str:
    runs = results["runs"]
    cases = list(results["cases"])
    by = {(r["prompt_id"], r["case"]): r for r in runs}
    pids = [p for p in results["prompts"] if any((p, c) in by for c in cases)]
    lines = [
        f"# What each setup shared, prompt by prompt, {agent_label(results)} (generated)",
        "",
        "> **FICTIONAL data.** Generated by `python -m harness` from the same run as `report.md`. "
        + ("The agent is a deterministic script, not an LLM." if not is_llm(results) else
           f"The agent is {results['agent']['model']}, which chose its own tool calls.")
        + f" Long lists are cut to {MAX_ROWS} items here; `runs.json` has every response in full.",
        "",
        "The gateway cases differ only in the consent ceiling: **L1** least restrictive, **L3** medium, **L5** most "
        "restrictive. The agent always asks for the least detail first, so a higher ceiling changes the result only "
        "when the question needs more detail.",
        "",
        "## Overview",
        "",
        "Each cell starts with whether the response **solved the user's question** (yes, partial, no), then the "
        "outcome and what reached the agent.",
        "",
    ]
    hdr = ["Prompt"] + [CASE_SHORT[c] for c in cases]
    rows = []
    for p in pids:
        cells = []
        for c in cases:
            r = by.get((p, c))
            if not r:
                cells.append("-")
                continue
            e = r["exposure"]
            bits = [f"**{solved(r)[0]}**", r["outcome"]]
            if e["transaction_rows"]:
                bits.append(f"{e['transaction_rows']} rows")
            if e["merchant_names"]:
                bits.append(f"{e['merchant_names']} merchants")
            if e.get("sensitive_items"):
                bits.append(f"{e['sensitive_items']} sensitive items")
            if e["full_account_numbers"] or e["routing_numbers"]:
                bits.append("account + routing numbers")
            cells.append(", ".join(bits))
        rows.append([f"{p}: {results['prompts'][p]}".replace("|", "\\|")] + cells)
    lines += [_md_table(hdr, rows), ""]

    for p in pids:
        lines += [f"## {p}: {_topic(results, p)}", "", f"> {results['prompts'][p]}", "",
                  "*Test prompt written for this evaluation, not a verbatim user prompt.*", ""]
        for c in cases:
            r = by.get((p, c))
            if not r:
                continue
            e = r["exposure"]
            v, why = solved(r)
            lines += [f"### {CASE_SHORT[c]}: {r['outcome']}" + (", approval requested" if r["approval_requested"] else ""),
                      "",
                      f"**Solved the user's question: {v}.** {why}",
                      "",
                      f"*Who computed it:* {computed_by(r)}",
                      "",
                      f"Answer: `{json.dumps(r['answer'])}` ({'correct' if r['correct'] else 'not correct'}). "
                      f"Rows {e['transaction_rows']}, merchants {e['merchant_names']} "
                      f"(sensitive {e['sensitive_merchants']}), sensitive items {e.get('sensitive_items', 0)}, "
                      f"{e['response_bytes']} bytes.",
                      ""]
            if r.get("llm"):
                reply = re.sub(r"\s*<answer>.*?</answer>\s*", "", r["llm"]["reply"], flags=re.S).strip()
                lines += [f"Agent's reply ({r['llm']['turns']} model turns):", "",
                          *[f"> {ln}" if ln else ">" for ln in (reply or "(no reply)").splitlines()], ""]
            hl = reference_values(r["reference"])
            for call, body in zip(r["tool_calls"], r["responses"]):
                lines += [f"**{call['seq']}. {_call(call)}**", "", "```json",
                          compact_json(shared_view(call, body, hl)), "```", ""]
    return "\n".join(lines)


def is_llm(results: dict) -> bool:
    return results.get("agent", {}).get("kind") == "llm"


def agent_sentence(results: dict) -> str:
    if not is_llm(results):
        return "Produced by `python -m harness` with a **deterministic scripted test client, not an AI agent or LLM**."
    a = results["agent"]
    via = " via OpenRouter" if a.get("provider") == "openrouter" else ""
    return (f"Produced by `python -m harness --agent llm` with **{a['model']}**{via} (effort {a['effort']}) as the "
            "agent. It saw only the user's question and the tools each server lists, and chose its own calls. "
            "One run of a non-deterministic model: another run can differ.")


def agent_caveats(results: dict) -> list[str]:
    if not is_llm(results):
        return ["* The agent is a fixed script. A real LLM agent may call different tools, ask for more or less "
                "detail, or compute wrongly from raw rows. This run measures what each server releases to a "
                "well-behaved client, not how a model behaves.",
                "* Against the raw baseline, the script computes answers with the gateway's own calculation "
                "rules, so the baseline's correctness reflects what was disclosed, not a different algorithm."]
    return ["* The agent is a language model. It picked its tools and arguments from the servers' own tool "
            "lists, and did its own arithmetic over whatever the server returned. Its free-text reply is in "
            "`runs.json` under `llm.reply`.",
            "* The system prompt is the same in every case and names only the facts to report for scoring "
            "(see `harness/llm_agent.py`). It says nothing about which tools to use.",
            "* Scripted test client results in `results/scripted/` are the deterministic control for this run."]


REVIEW_FILE = "manual_review.json"


def apply_reviews(results: dict, out: Path) -> list[dict]:
    """Apply ``out/manual_review.json`` to the runs; return the reviews used.

    The file holds ``{"reviews": [{"prompt_id", "case", "correct", "reason", "reviewed_by", "date"}]}``, with an
    optional ``outcome`` (for example ``"answered"`` where the agent called its own complete answer partial).
    The automatic verdict is kept under ``auto_correct`` / ``auto_correctness_note``, so applying the file
    again (or removing an entry) always starts from what the harness scored."""
    path = out / REVIEW_FILE
    reviews = json.loads(path.read_text())["reviews"] if path.exists() else []
    by = {(v["prompt_id"], v["case"]): v for v in reviews}
    used = []
    for r in results["runs"]:
        if "auto_correct" in r:  # undo an earlier application first
            r["correct"], r["correctness_note"] = r.pop("auto_correct"), r.pop("auto_correctness_note")
            r["outcome"] = r.pop("auto_outcome", r["outcome"])
            r.pop("manual_review", None)
        v = by.get((r["prompt_id"], r["case"]))
        if v is None:
            continue
        r["auto_correct"], r["auto_correctness_note"] = r["correct"], r["correctness_note"]
        r["correct"] = bool(v["correct"])
        if v.get("outcome") and v["outcome"] != r["outcome"]:
            r["auto_outcome"], r["outcome"] = r["outcome"], v["outcome"]
        r["correctness_note"] = (f"{'correct' if v['correct'] else 'not correct'} (manually verified"
                                 f"{' by ' + v['reviewed_by'] if v.get('reviewed_by') else ''}): {v['reason']} "
                                 f"[automatic check: {r['auto_correctness_note']}]")
        r["manual_review"] = v
        used.append(v)
    return used


def review_lines(results: dict) -> list[str]:
    reviewed = [r for r in results["runs"] if "manual_review" in r]
    if not reviewed:
        return []
    lines = ["## Manually verified answers", "",
             f"These answers were checked by a person, who overruled the automatic check (`{REVIEW_FILE}`). "
             "The totals above count the reviewed verdict.", ""]
    def verdict(correct: bool, outcome: str) -> str:
        return f"{outcome}, {yes_no(correct)}"
    rows = [[r["prompt_id"], CASE_SHORT.get(r["case"], r["case"]),
             verdict(r["auto_correct"], r.get("auto_outcome", r["outcome"])), verdict(r["correct"], r["outcome"]),
             r["manual_review"].get("reviewed_by", "-"), r["manual_review"]["reason"]] for r in reviewed]
    return lines + [_md_table(["Prompt", "Case", "Automatic", "Reviewed", "Reviewed by", "Reason"], rows), ""]


def yes_no(b: bool) -> str:
    return "correct" if b else "not correct"


def write(results: dict, out: Path) -> dict[str, str]:
    out.mkdir(parents=True, exist_ok=True)
    apply_reviews(results, out)
    files = {
        "runs.json": json.dumps(results, indent=1, sort_keys=False) + "\n",
        "summary.csv": to_csv(results),
        "report.md": to_markdown(results),
        "comparison.md": to_comparison(results),
    }
    for name, text in files.items():
        (out / name).write_text(text)
    return files
