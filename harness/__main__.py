"""Run the workload and write results/scripted/ (scripted test client) or results/llm/<model>/ (LLM agent).

    python -m harness                      # all prompts, all four cases -> results/scripted/
    python -m harness --check              # re-run and compare with committed results/scripted/
    python -m harness --case gateway_l5 --prompt P03 --out /tmp/r
    python -m harness --bank-url http://127.0.0.1:8100   # use a running Sandbox Bank
    python -m harness --agent llm          # the model discovers the tools itself -> results/llm/claude-opus-5-5/
    python -m harness --agent llm --resume # keep finished runs in that model's folder, run only the rest
    python -m harness --agent llm --model claude-opus-5-5 --model claude-haiku-5-5   # one folder per model
    python -m harness --agent llm --provider openrouter --models anthropic/claude-opus-5-5,openai/<model>
    python -m harness --apply-reviews      # re-render results/llm/*/ after editing a manual_review.json (no API calls)

Each model's run goes to results/llm/<model>/; afterwards every model run found
there is compared in results/llm/models.md and printed.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .models import migrate_legacy, print_summary, write_summary
from .providers import DEFAULT_MODELS, PROVIDERS, client_factory, model_folder
from .report import REVIEW_FILE, write
from .run import ROOT, run_all
from .runtime import CASES


def model_list(args) -> list[str]:
    names = list(args.model or [])
    for group in args.models or []:
        names += [m.strip() for m in group.split(",") if m.strip()]
    return list(dict.fromkeys(names)) or [DEFAULT_MODELS[args.provider]]


def llm_options(args, model: str) -> dict:
    from .llm_agent import DEFAULT_EFFORT
    opts = {"client_factory": client_factory(args.provider), "model": model,
            "effort": args.effort or DEFAULT_EFFORT, "fallbacks": not args.no_fallbacks,
            "provider": args.provider}
    if args.pin_provider:
        opts["pin_provider"] = [p.strip() for p in args.pin_provider.split(",") if p.strip()]
    return opts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m harness", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, help="output folder (default results/scripted/; with --agent llm, the parent of "
                         "the per-model folders, default results/llm/)")
    ap.add_argument("--agent", choices=["scripted", "llm"], default="scripted",
                    help="scripted: deterministic functional-test client, not an AI agent (default). llm: a language-model agent that discovers "
                         "the MCP tools itself; needs `pip install anthropic` and an API key")
    ap.add_argument("--provider", choices=PROVIDERS, default="anthropic",
                    help="--agent llm: anthropic (ANTHROPIC_API_KEY, default) or openrouter (OPENROUTER_API_KEY)")
    ap.add_argument("--model", action="append", default=None,
                    help="model for --agent llm (repeatable). Default claude-opus-5-5, or anthropic/claude-opus-5-5 "
                         "on OpenRouter; claude-haiku-5-5 is the low-cost Claude option")
    ap.add_argument("--models", action="append", default=None, help="comma-separated models, same as repeating --model")
    ap.add_argument("--pin-provider", default=None,
                    help="--provider openrouter: comma-separated upstream providers to use, with no switching")
    ap.add_argument("--effort", default=None, choices=["low", "medium", "high", "xhigh", "max"],
                    help="reasoning effort for --agent llm (default medium)")
    ap.add_argument("--no-fallbacks", action="store_true",
                    help="--agent llm: do not use the API's server-side refusal fallback")
    ap.add_argument("--resume", action="store_true",
                    help="--agent llm: keep the runs already in the output folder and run only the missing ones")
    ap.add_argument("--case", action="append", choices=list(CASES), help="run only this case (repeatable)")
    ap.add_argument("--prompt", action="append", help="run only this prompt id (repeatable)")
    ap.add_argument("--bank-url", help="Sandbox Bank base URL (default: in-process)")
    ap.add_argument("--check", action="store_true", help="fail if the committed results differ from a fresh run")
    ap.add_argument("--apply-reviews", action="store_true",
                    help="re-render every results/llm/<model>/ (or --out) from its runs.json and manual_review.json, "
                         "then models.md; runs nothing and calls no API")
    args = ap.parse_args(argv)
    logging.disable(logging.INFO)  # quiet the in-process bank client
    if args.apply_reviews:
        return apply_reviews_cmd(args.out or ROOT / "results" / "llm")

    if args.agent != "llm":
        for flag in ("resume", "model", "models", "pin_provider"):
            if getattr(args, flag):
                ap.error(f"--{flag.replace('_', '-')} is for --agent llm")
        if args.provider != "anthropic":
            ap.error("--provider is for --agent llm")
        return run_scripted(args)
    if args.check:
        ap.error("--check compares the deterministic scripted run; it cannot be used with --agent llm")
    if args.pin_provider and args.provider != "openrouter":
        ap.error("--pin-provider is for --provider openrouter")
    llm_root = args.out or ROOT / "results" / "llm"
    moved = migrate_legacy(llm_root)
    if moved:
        print(f"moved the earlier run in {llm_root}/ to {moved}/")
    status = 0
    for model in model_list(args):
        print(f"\n=== {model} ({args.provider}) ===")
        status |= run_llm(args, llm_options(args, model), llm_root / model_folder(model))
    rows = write_summary(llm_root)
    print_summary(rows)
    print(f"wrote {llm_root}/models.md")
    return status


def apply_reviews_cmd(llm_root: Path) -> int:
    for path in sorted(llm_root.glob("*/runs.json")):
        results = json.loads(path.read_text())
        if not (path.parent / REVIEW_FILE).exists() and not any("manual_review" in r for r in results["runs"]):
            continue  # nothing to apply or undo: leave the folder as the run wrote it
        write(results, path.parent)
        reviewed = [f"{r['prompt_id']}/{r['case']}" for r in results["runs"] if "manual_review" in r]
        print(f"{path.parent.name}: {len(reviewed)} manually verified{': ' + ', '.join(reviewed) if reviewed else ''}")
    rows = write_summary(llm_root)
    print_summary(rows)
    print(f"wrote {llm_root}/models.md")
    return 0


def run_scripted(args) -> int:
    args.out = args.out or ROOT / "results" / "scripted"
    results = run_all(args.case, args.prompt, args.bank_url)
    if args.check:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            fresh = write(results, Path(tmp))
        stale = [n for n, text in fresh.items()
                 if not (args.out / n).exists() or (args.out / n).read_text() != text]
        if stale:
            print(f"results out of date: {', '.join(stale)} (run python -m harness)", file=sys.stderr)
            return 1
        print("results are current")
        return 0
    write(results, args.out)
    print_totals(results["runs"])
    print(f"wrote {args.out}/runs.json, summary.csv, report.md, comparison.md")
    return 0


def print_totals(runs: list[dict]) -> None:
    for case in dict.fromkeys(r["case"] for r in runs):
        rs = [r for r in runs if r["case"] == case]
        print(f"{case:13s} correct {sum(r['correct'] for r in rs)}/{len(rs)}  "
              f"rows {sum(r['exposure']['transaction_rows'] for r in rs):4d}  "
              f"sensitive items {sum(r['exposure'].get('sensitive_items', 0) for r in rs):3d}  "
              f"bytes {sum(r['exposure']['response_bytes'] for r in rs)}")


def run_llm(args, llm: dict, out: Path) -> int:
    done = None
    if args.resume:
        prior = out / "runs.json"
        done = json.loads(prior.read_text())["runs"] if prior.exists() else []
        print(f"resuming: {len(done)} finished runs kept from {prior}")
    def progress(i, total, r):
        u = r.get("llm", {}).get("usage", {})
        print(f"[{i}/{total}] {r['case']:13s} {r['prompt_id']}  {r['outcome']:17s} "
              f"{'correct' if r['correct'] else 'not correct':11s} "
              f"tokens in {u.get('input_tokens', 0)} out {u.get('output_tokens', 0)}", flush=True)
    results = run_all(args.case, args.prompt, args.bank_url, llm=llm, done=done, progress=progress)
    write(results, out)
    runs = results["runs"]
    print_totals(runs)
    print(f"wrote {out}/runs.json, summary.csv, report.md, comparison.md")
    usage = [r["llm"]["usage"] for r in runs if "llm" in r]
    print(f"model tokens: input {sum(u['input_tokens'] for u in usage)}, "
          f"output {sum(u['output_tokens'] for u in usage)}")
    if results.get("stopped"):
        st = results["stopped"]
        print(f"\nSTOPPED at {st['case']} {st['prompt_id']}: {st['error']}\n"
              f"Finished runs were saved. Fix the cause, then run the same command with --resume.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
