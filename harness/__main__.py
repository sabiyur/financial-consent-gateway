"""Run the workload and write results/.

    python -m harness                      # all prompts, all three cases -> results/
    python -m harness --check              # re-run and compare with committed results/
    python -m harness --case gateway_l5 --prompt P03 --out /tmp/r
    python -m harness --bank-url http://127.0.0.1:8100   # use a running Sandbox Bank
    python -m harness --agent llm          # Claude discovers the tools itself -> results/llm/
    python -m harness --agent llm --resume # keep finished runs in results/llm/, run only the rest
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .report import write
from .run import ROOT, run_all
from .runtime import CASES


def llm_options(args) -> dict:
    try:
        import anthropic
    except ImportError:
        sys.exit("--agent llm needs the Claude SDK: pip install anthropic")
    from .llm_agent import DEFAULT_EFFORT, DEFAULT_MODEL
    return {"client_factory": anthropic.AsyncAnthropic,  # reads ANTHROPIC_API_KEY from the environment
            "model": args.model or DEFAULT_MODEL, "effort": args.effort or DEFAULT_EFFORT,
            "fallbacks": not args.no_fallbacks}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m harness", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, help="output folder (default results/, or results/llm/ with --agent llm)")
    ap.add_argument("--agent", choices=["scripted", "llm"], default="scripted",
                    help="scripted: deterministic test agent (default). llm: a Claude agent that discovers "
                         "the MCP tools itself; needs `pip install anthropic` and ANTHROPIC_API_KEY")
    ap.add_argument("--model", default=None, help="Claude model for --agent llm (default claude-opus-5-5; "
                         "claude-haiku-5-5 is the low-cost option)")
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
    args = ap.parse_args(argv)
    logging.disable(logging.INFO)  # quiet the in-process bank client

    llm = None
    if args.agent == "llm":
        if args.check:
            ap.error("--check compares the deterministic scripted run; it cannot be used with --agent llm")
        llm = llm_options(args)
    if args.out is None:
        args.out = ROOT / "results" / ("llm" if llm else "")
    done = None
    if args.resume:
        if not llm:
            ap.error("--resume is for --agent llm")
        prior = args.out / "runs.json"
        done = json.loads(prior.read_text())["runs"] if prior.exists() else []
        print(f"resuming: {len(done)} finished runs kept from {prior}")
    progress = None
    if llm:
        def progress(i, total, r):
            u = r.get("llm", {}).get("usage", {})
            print(f"[{i}/{total}] {r['case']:13s} {r['prompt_id']}  {r['outcome']:17s} "
                  f"{'correct' if r['correct'] else 'not correct':11s} "
                  f"tokens in {u.get('input_tokens', 0)} out {u.get('output_tokens', 0)}", flush=True)
    results = run_all(args.case, args.prompt, args.bank_url, llm=llm, done=done, progress=progress)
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
    runs = results["runs"]
    for case in dict.fromkeys(r["case"] for r in runs):
        rs = [r for r in runs if r["case"] == case]
        print(f"{case:13s} correct {sum(r['correct'] for r in rs)}/{len(rs)}  "
              f"rows {sum(r['exposure']['transaction_rows'] for r in rs):4d}  "
              f"sensitive merchants {sum(r['exposure']['sensitive_merchants'] for r in rs):3d}  "
              f"bytes {sum(r['exposure']['response_bytes'] for r in rs)}")
    print(f"wrote {args.out}/runs.json, summary.csv, report.md, comparison.md")
    if llm:
        usage = [r["llm"]["usage"] for r in runs if "llm" in r]
        print(f"Claude tokens: input {sum(u['input_tokens'] for u in usage)}, "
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
