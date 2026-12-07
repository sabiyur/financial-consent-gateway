"""Compare LLM-agent runs across models (FICTIONAL data).

Each model's run lives in ``results/llm/<model-folder>/`` (see
``providers.model_folder``). This module reads every ``runs.json`` there and
builds one side-by-side table: per model and case, the correct answers,
sensitive items that reached the agent, transaction rows, response tokens,
and the model's own token use (plus cost when the API reports it).

It also moves a run left directly in ``results/llm/`` by an older version of
the harness into its model's folder, so nothing is overwritten.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .providers import model_folder
from .report import CASE_SHORT, _md_table

RUN_FILES = ("runs.json", "summary.csv", "report.md", "comparison.md")
SUMMARY_FILE = "models.md"


def migrate_legacy(llm_root: Path) -> Path | None:
    """Move ``results/llm/runs.json`` (and its reports) into ``results/llm/<model>/``."""
    legacy = llm_root / "runs.json"
    if not legacy.exists():
        return None
    model = json.loads(legacy.read_text()).get("agent", {}).get("model") or "unknown-model"
    dest = llm_root / model_folder(model)
    if (dest / "runs.json").exists():
        dest = llm_root / (model_folder(model) + "-earlier")
    dest.mkdir(parents=True, exist_ok=True)
    for name in RUN_FILES:
        if (llm_root / name).exists():
            shutil.move(str(llm_root / name), str(dest / name))
    return dest


def load_model_runs(llm_root: Path) -> list[dict]:
    """Every per-model run under ``llm_root``, sorted by folder name."""
    out = []
    for path in sorted(llm_root.glob("*/runs.json")):
        data = json.loads(path.read_text())
        if data.get("agent", {}).get("kind") == "llm":
            out.append({"folder": path.parent.name, **data})
    return out


def model_rows(results: dict) -> dict:
    """Totals per case for one model's run."""
    a = results.get("agent", {})
    cases = list(results["cases"])
    per_case = {}
    for c in cases:
        rs = [r for r in results["runs"] if r["case"] == c]
        per_case[c] = {
            "runs": len(rs),
            "correct": sum(1 for r in rs if r["correct"]),
            "reviewed": sum(1 for r in rs if "manual_review" in r),
            # runs made before sensitive_items was counted show n/a, not 0
            "sensitive_items": (sum(r["exposure"]["sensitive_items"] for r in rs)
                                if all("sensitive_items" in r["exposure"] for r in rs) else None),
            "rows": sum(r["exposure"]["transaction_rows"] for r in rs),
            "approx_tokens": sum(r["exposure"]["approx_tokens"] for r in rs),
        }
    usage = [r["llm"]["usage"] for r in results["runs"] if "llm" in r]
    costs = [u["cost"] for u in usage if "cost" in u]
    return {
        "model": a.get("model") or results.get("folder"),
        "provider": a.get("provider", "anthropic"),
        "effort": a.get("effort"),
        "folder": results.get("folder"),
        "cases": per_case,
        "input_tokens": sum(u.get("input_tokens", 0) for u in usage),
        "output_tokens": sum(u.get("output_tokens", 0) for u in usage),
        "cost": round(sum(costs), 4) if costs else None,
        "incomplete": bool(results.get("stopped")),
    }


def summarize(llm_root: Path) -> tuple[str, list[dict]]:
    """The Markdown side-by-side table and the rows behind it."""
    rows = [model_rows(r) for r in load_model_runs(llm_root)]
    cases = list(dict.fromkeys(c for m in rows for c in m["cases"]))
    lines = [
        "# LLM agents compared across models (generated)",
        "",
        "> **FICTIONAL data.** Built by `python -m harness --agent llm` from every `results/llm/<model>/runs.json`. "
        "Each model ran the same 10 prompts in the same cases and saw only the question and each server's tool "
        "list. One run per model: a model's results can differ between runs. Prototype results from controlled "
        "scenarios, not evidence about real banks or production systems.",
        "",
    ]
    if not rows:
        return "\n".join(lines + ["No model runs found.", ""]), rows
    hdr = ["Model"] + [CASE_SHORT.get(c, c) for c in cases]
    lines += ["## Correct answers", "", _md_table(hdr, [
        [_name(m)] + [_correct_cell(m["cases"][c]) if c in m["cases"] else "-" for c in cases] for m in rows]), ""]
    if any(x["reviewed"] for m in rows for x in m["cases"].values()):
        lines += ["\\* includes answers manually verified by a person (see the model's `report.md`, "
                  "\"Manually verified answers\").", ""]
    lines += ["## Sensitive items that reached the agent", "",
              "Identifiers, full account and routing numbers, sensitive merchants, and sensitive categories, "
              "summed over prompts.", "",
              _md_table(hdr, [[_name(m)] + [_or_na(m["cases"][c]["sensitive_items"]) if c in m["cases"] else "-"
                                            for c in cases] for m in rows]), ""]
    lines += ["## Transaction rows returned", "",
              _md_table(hdr, [[_name(m)] + [m["cases"][c]["rows"] if c in m["cases"] else "-" for c in cases]
                              for m in rows]), ""]
    lines += ["## Model usage", "",
              _md_table(["Model", "Provider", "Effort", "Input tokens", "Output tokens", "Cost (USD)", "Folder"], [
                  [_name(m), m["provider"], m["effort"] or "-", m["input_tokens"], m["output_tokens"],
                   "-" if m["cost"] is None else f"{m['cost']:.4f}", f"`{m['folder']}/`"] for m in rows]), ""]
    return "\n".join(lines), rows


def _or_na(v):
    return "n/a (older run)" if v is None else v


def _correct_cell(x: dict) -> str:
    cell = f"{x['correct']} of {x['runs']}"
    return cell + (f" ({x['reviewed']} manually verified)\\*" if x["reviewed"] else "")


def print_summary(rows: list[dict]) -> None:
    if not rows:
        return
    cases = list(dict.fromkeys(c for m in rows for c in m["cases"]))
    width = max(len(_name(m)) for m in rows)
    print("\nCorrect answers / sensitive items, by model and case")
    print(" " * width + "  " + "  ".join(f"{CASE_SHORT.get(c, c):>14s}" for c in cases))
    for m in rows:
        cells = []
        for c in cases:
            x = m["cases"].get(c)
            cells.append(f"{x['correct']:>2d}/{x['runs']:<2d} sens {'n/a' if x['sensitive_items'] is None else x['sensitive_items']:>3}" if x else f"{'-':>14s}")
        print(f"{_name(m):<{width}s}  " + "  ".join(f"{s:>14s}" for s in cells))


def write_summary(llm_root: Path) -> list[dict]:
    text, rows = summarize(llm_root)
    llm_root.mkdir(parents=True, exist_ok=True)
    (llm_root / SUMMARY_FILE).write_text(text)
    return rows


def _name(m: dict) -> str:
    return m["model"] + (" (incomplete)" if m["incomplete"] else "")
