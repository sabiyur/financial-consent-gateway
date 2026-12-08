"""Run the 20-profile study.

    python -m study                          # scripted client, all profiles and conditions
                                             #   -> results/study/scripted/ (+ scripted-lazy-bank/)
    python -m study --check                  # re-run the scripted batch and compare with the committed files
    python -m study --profiles p01,p05 --prompts T03,T10 --out /tmp/s
    python -m study --agent llm --provider openrouter --model deepseek/<model> --pin-provider <provider> \\
        --profiles p01,p02,p03 --repeats 1   # pilot -> results/study/llm/<model>/
    python -m study --agent llm --models deepseek/<a>,moonshotai/<b> ...   # one folder per model + models.md
    python -m study --agent llm ... --resume # continue after a rate limit or exhausted credit

The scripted client is not an AI agent; it checks the setup. See docs/study/.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import tempfile
from pathlib import Path

from .profiles import ROOT
from .report import load_runs, write
from .run import run_study
from .runtime import CONDITIONS, set_limits
from .score import CONTROL


def _list(v):
    return [x.strip() for x in v.split(",") if x.strip()] if v else None


def validation() -> dict[str, list[str]]:
    from .profiles import load_all
    from .validate import check
    return {p.pid: check(p) for p in load_all()}


def scripted(args) -> int:
    out = args.out or ROOT / "results" / "study" / "scripted"
    lazy_out = out.parent / (out.name + "-lazy-bank")
    sel = dict(profiles=_list(args.profiles), conditions=_list(args.conditions), prompts=_list(args.prompts),
               repeats=args.repeats)
    if args.check:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            a = run_study(t / "e", **sel)
            b = run_study(t / "l", lazy=True, **sel)
            write(t / "e", a["meta"], a["runs"], validation(), b["runs"])
            write(t / "l", b["meta"], b["runs"])
            stale = [f"{d.name}/{n}" for src, d in ((t / "e", out), (t / "l", lazy_out))
                     for n in ("runs.jsonl", "metadata.json", "summary.csv", "report.md")
                     if not (d / n).exists() or (d / n).read_text() != (src / n).read_text()]
        if stale:
            print("study results out of date: " + ", ".join(stale) + " (run python -m study)", file=sys.stderr)
            return 1
        print("study results are current")
        return 0
    a = run_study(out, **sel)
    b = run_study(lazy_out, lazy=True, **sel)
    write(out, a["meta"], a["runs"], validation(), b["runs"])
    write(lazy_out, b["meta"], b["runs"])
    print_totals(a["runs"])
    print(f"wrote {out}/ and {lazy_out}/")
    return 0


def print_totals(runs):
    for c in CONDITIONS:
        rs = [r for r in runs if r["condition"] == c and r["prompt_id"] not in CONTROL]
        if rs:
            print(f"{c:20s} correct {sum(r['correct'] for r in rs):4d}/{len(rs):<4d} rows "
                  f"{sum(r['exposure']['transaction_rows'] for r in rs):6d}  sensitive "
                  f"{sum(r['exposure']['sensitive_items'] for r in rs):4d}  bank calls {sum(r['bank_calls'] for r in rs)}")


def model_list(args) -> list[str]:
    from harness.providers import DEFAULT_MODELS
    names = list(args.model or [])
    for group in args.models or []:
        names += _list(group)
    return list(dict.fromkeys(names)) or [DEFAULT_MODELS[args.provider]]


def llm(args, ap) -> int:
    """One batch per model, each in results/study/llm/<model>/ (or --out/<model>/), then models.md."""
    from harness.llm_agent import DEFAULT_EFFORT, MAX_TURNS
    from harness.providers import client_factory, default_pin, model_folder
    root = args.out or ROOT / "results" / "study" / "llm"
    if args.rescore:
        return rescore(root, args)
    models = model_list(args)
    for model in models:
        folder = root / model_folder(model)
        if (folder / "runs.jsonl").exists() and not (args.resume or args.fresh):
            ap.error(f"{folder}/runs.jsonl already has runs: add --resume to keep them and run only the rest, "
                     "or --fresh to start over")
    status = 0
    for model in models:
        print(f"\n=== {model} ({args.provider}) ===")
        opts = {"client_factory": client_factory(args.provider), "model": model,
                "effort": args.effort or DEFAULT_EFFORT, "fallbacks": not args.no_fallbacks,
                "provider": args.provider, "max_turns": MAX_TURNS}
        pin = _list(args.pin_provider) if args.pin_provider else default_pin(args.provider, model)
        if pin:
            opts["pin_provider"] = pin
            print(f"pinned to upstream provider(s) {', '.join(pin)} (no fallback)")
        status |= run_model(args, opts, root / model_folder(model))
    rows = write_models_summary(root)
    print(f"wrote {root}/models.md ({len(rows)} model runs)")
    return status


def rescore(root: Path, args) -> int:
    """--rescore: the named models' folders (or every model folder under root)."""
    from harness.providers import model_folder
    from .run import rescore_runs
    folders = ([root / model_folder(m) for m in model_list(args)] if (args.model or args.models)
               else sorted(p.parent for p in root.glob("*/runs.jsonl")))
    for folder in folders:
        res = rescore_runs(folder)
        write(folder, res["meta"], res["runs"])
        print(f"\n=== {folder.name}: rescored {len(res['runs'])} runs ===")
        print_totals(res["runs"])
    rows = write_models_summary(root)
    print(f"wrote {root}/models.md ({len(rows)} model runs)")
    return 0


def run_model(args, opts: dict, out: Path) -> int:
    def progress(i, total, r):
        u = r.get("llm", {}).get("usage", {})
        print(f"[{i}/{total}] {r['run_id']:38s} {r['outcome']:17s} {'correct' if r['correct'] else 'not correct':11s} "
              f"tokens in {u.get('input_tokens', 0)} out {u.get('output_tokens', 0)} "
              f"via {','.join(r['llm']['upstream_providers']) or '-'}", flush=True)
    res = run_study(out, profiles=_list(args.profiles), conditions=_list(args.conditions), prompts=_list(args.prompts),
                    repeats=args.repeats, lazy=args.lazy_bank, llm=opts, resume=args.resume, progress=progress)
    write(out, res["meta"], res["runs"])
    print_totals(res["runs"])
    print(f"wrote {out}/")
    if res["meta"].get("stopped"):
        print(f"STOPPED at {res['meta']['stopped']['run']}: {res['meta']['stopped']['error']}\n"
              "Finished runs were saved. Fix the cause (rate limit, credit), then run the same command with --resume.",
              file=sys.stderr)
        return 1
    return 0


def write_models_summary(root: Path) -> list[dict]:
    """results/study/llm/models.md: tasks completed (T01-T12) and transaction rows returned per model and
    condition, side by side."""
    from harness.report import _md_table
    from .report import SHORT
    rows = []
    for meta_path in sorted(root.glob("*/metadata.json")):
        meta = json.loads(meta_path.read_text())
        if meta.get("agent", {}).get("kind") != "llm":
            continue
        runs = load_runs(meta_path.parent)
        cost = sum(r.get("llm", {}).get("usage", {}).get("cost", 0) or 0 for r in runs)
        rows.append({"model": meta["agent"]["model"], "folder": meta_path.parent.name, "runs": runs,
                     "stopped": bool(meta.get("stopped")), "cost": cost,
                     "providers": sorted({p for r in runs for p in r.get("llm", {}).get("upstream_providers", [])})})
    conds = [c for c in CONDITIONS if any(r["condition"] == c for m in rows for r in m["runs"])]

    def cell(m, c):
        rs = [r for r in m["runs"] if r["condition"] == c and r["prompt_id"] not in CONTROL]
        return (f"{sum(r['correct'] for r in rs)}/{len(rs)} ({sum(r['exposure']['transaction_rows'] for r in rs):,} rows)"
                if rs else "-")
    lines = ["# Study: LLM runs compared across models (generated)", "",
             "> **FICTIONAL data.** Each model's folder holds its own runs.jsonl, metadata.json and report.md. "
             "Compare models only on the same profiles, prompts, conditions and repeats. Cells: tasks completed "
             "(T01-T12) and transaction rows returned to the agent.", ""]
    if rows:
        lines += [_md_table(["Model"] + [SHORT[c] for c in conds] + ["Runs", "Cost (USD)", "Upstream providers"],
                            [[m["model"] + (" (incomplete)" if m["stopped"] else "")] + [cell(m, c) for c in conds]
                             + [len(m["runs"]), f"{m['cost']:.4f}", ", ".join(m["providers"]) or "-"] for m in rows]), ""]
    else:
        lines += ["No model runs found.", ""]
    root.mkdir(parents=True, exist_ok=True)
    (root / "models.md").write_text("\n".join(lines))
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m study", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--agent", choices=["scripted", "llm"], default="scripted")
    ap.add_argument("--profiles", help="comma-separated profile ids (default all), e.g. p01,p02")
    ap.add_argument("--conditions", help=f"comma-separated, from {', '.join(CONDITIONS)}")
    ap.add_argument("--prompts", help="comma-separated template ids, e.g. T01,T03")
    ap.add_argument("--repeats", type=int, default=1, help="runs per profile x condition x prompt (study: 3)")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--check", action="store_true", help="scripted only: compare a fresh run with committed results")
    ap.add_argument("--lazy-bank", action="store_true", help="llm only: lazy bank loading in the gateway")
    ap.add_argument("--resume", action="store_true", help="llm only: keep finished runs in the output folder")
    ap.add_argument("--provider", choices=["anthropic", "openrouter"], default="openrouter")
    ap.add_argument("--model", action="append", help="llm model (repeatable): one folder per model")
    ap.add_argument("--models", action="append", help="comma-separated models, same as repeating --model")
    ap.add_argument("--rescore", action="store_true",
                    help="llm only: score the finished runs in each model folder again with the current scoring "
                         "code (no model or tool calls), then rewrite report.md, summary.csv and models.md")
    ap.add_argument("--fresh", action="store_true", help="llm only: discard earlier runs in the model's folder")
    ap.add_argument("--pin-provider", help="openrouter: comma-separated upstream providers, no fallback to others")
    ap.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--no-fallbacks", action="store_true")
    ap.add_argument("--max-releases", type=int, help="gateway release allowance per run (study default 1000)")
    ap.add_argument("--max-source-loads", type=int, help="gateway bank-load allowance per run (study default 1000)")
    args = ap.parse_args(argv)
    logging.disable(logging.INFO)
    set_limits(args.max_releases, args.max_source_loads)
    if args.agent == "scripted":
        return scripted(args)
    if args.check:
        ap.error("--check is for the scripted client")
    return llm(args, ap)


if __name__ == "__main__":
    sys.exit(main())
