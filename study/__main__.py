"""Run the 20-profile study.

    python -m study                          # scripted client, all profiles and conditions
                                             #   -> results/study/scripted/ (+ scripted-lazy-bank/)
    python -m study --check                  # re-run the scripted batch and compare with the committed files
    python -m study --profiles p01,p05 --prompts T03,T10 --out /tmp/s
    python -m study --agent llm --provider openrouter --model deepseek/<model> --pin-provider <provider> \\
        --profiles p01,p02,p03 --repeats 1   # pilot -> results/study/llm/<model>/
    python -m study --agent llm ... --resume # continue an interrupted batch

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
from .runtime import CONDITIONS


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
        rs = [r for r in runs if r["condition"] == c]
        if rs:
            print(f"{c:20s} correct {sum(r['correct'] for r in rs):4d}/{len(rs):<4d} rows "
                  f"{sum(r['exposure']['transaction_rows'] for r in rs):6d}  sensitive "
                  f"{sum(r['exposure']['sensitive_items'] for r in rs):4d}  bank calls {sum(r['bank_calls'] for r in rs)}")


def llm(args) -> int:
    from harness.llm_agent import DEFAULT_EFFORT, MAX_TURNS
    from harness.providers import DEFAULT_MODELS, client_factory, model_folder
    model = args.model or DEFAULT_MODELS[args.provider]
    opts = {"client_factory": client_factory(args.provider), "model": model, "effort": args.effort or DEFAULT_EFFORT,
            "fallbacks": not args.no_fallbacks, "provider": args.provider, "max_turns": MAX_TURNS}
    if args.pin_provider:
        opts["pin_provider"] = _list(args.pin_provider)
    out = args.out or ROOT / "results" / "study" / "llm" / model_folder(model)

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
              "Finished runs were saved. Fix the cause, then run the same command with --resume.", file=sys.stderr)
        return 1
    return 0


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
    ap.add_argument("--model")
    ap.add_argument("--pin-provider", help="openrouter: comma-separated upstream providers, no fallback to others")
    ap.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--no-fallbacks", action="store_true")
    args = ap.parse_args(argv)
    logging.disable(logging.INFO)
    if args.agent == "scripted":
        return scripted(args)
    if args.check:
        ap.error("--check is for the scripted client")
    return llm(args)


if __name__ == "__main__":
    sys.exit(main())
