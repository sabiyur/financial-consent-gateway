"""Run the workload and write results/.

    python -m harness                      # all prompts, all three cases -> results/
    python -m harness --check              # re-run and compare with committed results/
    python -m harness --case gateway_l5 --prompt P03 --out /tmp/r
    python -m harness --bank-url http://127.0.0.1:8100   # use a running Sandbox Bank
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .report import write
from .run import ROOT, run_all
from .runtime import CASES


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m harness", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "results", help="output folder (default results/)")
    ap.add_argument("--case", action="append", choices=list(CASES), help="run only this case (repeatable)")
    ap.add_argument("--prompt", action="append", help="run only this prompt id (repeatable)")
    ap.add_argument("--bank-url", help="Sandbox Bank base URL (default: in-process)")
    ap.add_argument("--check", action="store_true", help="fail if the committed results differ from a fresh run")
    args = ap.parse_args(argv)
    logging.disable(logging.INFO)  # quiet the in-process bank client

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
    runs = results["runs"]
    for case in dict.fromkeys(r["case"] for r in runs):
        rs = [r for r in runs if r["case"] == case]
        print(f"{case:13s} correct {sum(r['correct'] for r in rs)}/{len(rs)}  "
              f"rows {sum(r['exposure']['transaction_rows'] for r in rs):4d}  "
              f"sensitive merchants {sum(r['exposure']['sensitive_merchants'] for r in rs):3d}  "
              f"bytes {sum(r['exposure']['response_bytes'] for r in rs)}")
    print(f"wrote {args.out}/runs.json, summary.csv, report.md, comparison.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
