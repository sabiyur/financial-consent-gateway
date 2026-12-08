"""Render the shared prompt templates (prompts/study_v1.json) for one profile.

A rendered prompt holds the exact text every condition receives, the accounts
and months the question is about (``scope``, used for reference answers and by
the scripted test client; an LLM agent never sees it), any extra account groups
(``params``), and the answer fields an LLM agent is asked to report.

    python -m study.prompts          # writes prompts/study_v1_rendered.json
    python -m study.prompts --check  # fails if that file is stale
"""

from __future__ import annotations

import argparse
import calendar
import json
import sys
from decimal import Decimal
from pathlib import Path

from .profiles import ROOT, ProfileData, load_all

TEMPLATES = ROOT / "prompts" / "study_v1.json"
RENDERED = ROOT / "prompts" / "study_v1_rendered.json"


def load_templates(path: Path = TEMPLATES) -> dict:
    return json.loads(path.read_text())


def months_between(a: str, b: str) -> list[str]:
    y, m = int(a[:4]), int(a[5:])
    out = []
    while f"{y:04d}-{m:02d}" <= b:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def window(first: str, last: str) -> dict:
    y, m = int(last[:4]), int(last[5:])
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return {"from": f"{first}-01", "to_exclusive": f"{y:04d}-{m:02d}-01"}


def dollars(amount: str) -> str:
    d = Decimal(amount)
    return f"${d:,.0f}" if d == d.to_integral() else f"${d:,.2f}"


def month_name(ym: str) -> str:
    return f"{calendar.month_name[int(ym[5:])]} {ym[:4]}"


def render(t: dict, p: ProfileData) -> dict:
    g = p.meta["groups"]
    n = p.meta["notable_charge"]
    slots = {k: v["phrase"] for k, v in g.items()}
    slots.update(notable_amount=dollars(n["amount"]), notable_account=n["account_phrase"],
                 notable_month=month_name(n["month"]))
    sc = t["scope"]
    if sc["group_key"] == "notable":
        accounts, first, last = [n["account"]], n["month"], n["month"]
    else:
        accounts, (first, last) = list(g[sc["group_key"]]["accounts"]), sc["window"]
    params = {"months": months_between(first, last)}
    for key in ("balance_group_key", "foreign_group_key"):
        if key in sc:
            params[key.replace("_group_key", "_accounts")] = list(g[sc[key]]["accounts"])
    if t["id"] == "T09":
        params.update(amount=n["amount"])
    return {"id": t["id"], "profile": p.pid, "topic": t["topic"], "prompt": t["text"].format(**slots),
            "scope": {"accounts": accounts, "window": window(first, last)}, "params": params,
            "answer_fields": t["answer_fields"], "expected": t["expected"]}


def render_profile(p: ProfileData, templates: dict | None = None, ids: list[str] | None = None) -> list[dict]:
    templates = templates or load_templates()
    return [render(t, p) for t in templates["templates"] if not ids or t["id"] in ids]


def rendered_text() -> str:
    tpl = load_templates()
    out = {"notice": tpl["notice"], "version": tpl["version"],
           "profiles": {p.pid: [{k: r[k] for k in ("id", "prompt", "scope", "params")}
                                for r in render_profile(p, tpl)] for p in load_all()}}
    return json.dumps(out, indent=2, ensure_ascii=False) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    text = rendered_text()
    if args.check:
        if not RENDERED.exists() or RENDERED.read_text() != text:
            print(f"{RENDERED.name} is stale (run python -m study.prompts)", file=sys.stderr)
            return 1
        print("rendered prompts are up to date")
        return 0
    RENDERED.write_text(text)
    print(f"wrote {RENDERED.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
