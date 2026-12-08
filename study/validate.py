"""Check each profile's ground-truth labels against what the gateway derives from the same records.

The labels are the generator's intent; the gateway's derive.py is a separate implementation that
only sees bank records. Where they disagree, a correct agent using gateway tools can still get a
"wrong" answer, so every disagreement is listed before any results are read.

    python -m study.validate          # prints a report; exit 1 if any profile has a disagreement
"""

from __future__ import annotations

import datetime as dt
import sys
from collections import defaultdict
from decimal import Decimal

from gateway_mcp.derive import classify_category, enrich, find_recurring
from harness.analysis import accounts_from_list, txns_from_rows

from .profiles import ProfileData, load_all


def _accounts_body(p: ProfileData) -> dict:
    return {"accounts": p.source["accounts"]}


def check(p: ProfileData) -> list[str]:
    issues: list[str] = []
    accts = accounts_from_list(_accounts_body(p))
    rows = [(t["accountId"], t) for t in p.source["transactions"]]
    txns = txns_from_rows(rows, accts)
    by_id = {t.id: t for t in txns}
    labels = p.labels
    for t in txns:
        lab = labels.get(t.id)
        if lab is None:
            issues.append(f"{t.id}: no label")
            continue
        if lab["kind"] != t.kind:
            issues.append(f"kind {t.id} {t.src.description!r}: label {lab['kind']}, gateway {t.kind}")
        if t.kind in ("expense", "fee", "refund") and (lab.get("sensitive") or None) != t.sensitive:
            issues.append(f"sensitive {t.id} {t.src.description!r}: label {lab.get('sensitive')}, gateway {t.sensitive}")
        dup = lab.get("possible_duplicate_of")
        if (dup or None) != t.possible_duplicate_of:
            issues.append(f"duplicate {t.id} {t.src.description!r}: label {dup}, gateway {t.possible_duplicate_of}")
    # Recurring series, per account set the prompts use (spend accounts) and for all accounts.
    for group in ("spend",):
        ids = {p.account_id(lbl) for lbl in p.meta["groups"][group]["accounts"]}
        scoped = [t for t in txns if t.account_id in ids]
        found = find_recurring(scoped, dt.date(2026, 11, 28))
        g_sets = {frozenset(x.id for x in g.txns): g for g in found}
        series = defaultdict(list)
        for t in scoped:
            s = labels[t.id].get("recurring")
            if s and labels[t.id]["kind"] in ("expense", "fee") and t.posted:
                series[s].append(t.id)
        series = {s: frozenset(v) for s, v in series.items() if len(v) >= 2}
        for s, members in sorted(series.items()):
            g = g_sets.get(members)
            if g is None:
                issues.append(f"recurring {s}: labelled series not found by the gateway")
                continue
            if (g.status == "ended") != s.endswith("-ended"):
                issues.append(f"recurring {s}: gateway status {g.status}")
            cad = s.split("-")[-2] if s.endswith("-ended") else s.split("-")[-1]
            if cad != g.cadence:
                issues.append(f"recurring {s}: gateway cadence {g.cadence}")
            amts = {by_id[i].amount for i in members}
            if (len(amts) == 2 and "utility" not in s) != bool(g.price_change):
                issues.append(f"recurring {s}: price change label/gateway differ")
        for members, g in g_sets.items():
            if members not in series.values():
                issues.append(f"recurring: gateway found an unlabelled series {g.merchant!r} ({g.cadence}, "
                              f"{len(members)} charges)")
    n = p.meta["notable_charge"]
    hits = [t for t in txns if t.account_id == p.account_id(n["account"]) and t.month == n["month"]
            and t.amount == Decimal(n["amount"]) and t.is_debit]
    if len(hits) != 1:
        issues.append(f"notable charge {n['amount']} in {n['month']} is not unique ({len(hits)} matches)")
    return issues


def main(argv=None) -> int:
    bad = 0
    for p in load_all():
        issues = check(p)
        unc = sorted({t["description"] for t in p.source["transactions"]
                      if t["debitCreditMemo"] == "DEBIT" and p.labels[t["transactionId"]]["kind"] == "expense"
                      and classify_category(t["description"])[0] == "uncategorized"})
        print(f"{p.pid}: {'OK' if not issues else f'{len(issues)} issue(s)'}"
              + (f"  [uncategorized merchants: {len(unc)}]" if unc else ""))
        for i in issues:
            print("   ", i)
        bad += bool(issues)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
