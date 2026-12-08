"""Calculations performed inside the gateway (paper sections 3 and 7).

Rules (see docs/gateway.md, which cites docs/sandbox-bank.md section 3):

* Spending = posted purchases and fees, minus posted refunds. Internal
  transfers and card payments are excluded. Pending items and authorization
  holds are excluded. Each item counts in the month of its
  ``transactionTimestamp``; a refund reduces spending in the month it posts.
* Currencies are never mixed or converted; each currency gets its own figure.
* Possible duplicates are included by default and counted in the output, since
  the source does not confirm them.
* Cash flow: inflows = posted income and interest; outflows = spending as
  above; net = inflows - outflows. Internal transfers are excluded.

Every function returns plain dicts shaped for an output schema. Small groups
are merged or suppressed here (MIN_GROUP_SIZE); release.py checks the result.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal

from .derive import CADENCE_DAYS, CADENCE_PER_MONTH, OTHER_SERVICES, RecurringGroup, Txn
from .policy import MIN_GROUP_SIZE

CENT = Decimal("0.01")
SUPPRESSED_LABEL = "other_small_groups"


def money(d: Decimal) -> str:
    return str(d.quantize(CENT))


def released_category(t: Txn, sensitive_allowed: set[str]) -> str:
    if t.sensitive:
        return t.sensitive if t.sensitive in sensitive_allowed else OTHER_SERVICES
    return t.category


def spend_items(txns: list[Txn], exclude_possible_duplicates: bool = False) -> list[tuple[Txn, Decimal]]:
    """(txn, spend contribution) for every posted item that counts as spending."""
    out = []
    seen_dupes: set[str] = set()
    for t in sorted(txns, key=lambda t: (t.src.timestamp, t.id)):
        if not t.posted:
            continue
        if t.kind in ("expense", "fee"):
            if exclude_possible_duplicates and t.possible_duplicate_of:
                if t.possible_duplicate_of in seen_dupes:
                    continue  # keep the first of a possible-duplicate pair
                seen_dupes.add(t.id)
            out.append((t, t.amount))
        elif t.kind == "refund":
            out.append((t, -t.amount))
    return out


def spending_total(txns: list[Txn], exclude_possible_duplicates: bool, min_group: int = MIN_GROUP_SIZE) -> dict:
    sums: dict[str, Decimal] = defaultdict(Decimal)
    counts: dict[str, int] = defaultdict(int)
    for t, amt in spend_items(txns, exclude_possible_duplicates):
        sums[t.currency] += amt
        counts[t.currency] += 1
    totals, suppressed = [], []
    for cur in sorted(sums):
        if counts[cur] < min_group:
            suppressed.append(cur)
        else:
            totals.append({"currency": cur, "amount": money(sums[cur])})
    dupes = sum(1 for t in txns if t.posted and t.kind in ("expense", "fee") and t.possible_duplicate_of)
    return {"totals": totals, "suppressed_currencies": suppressed,
            "possible_duplicate_count": dupes // 2 if not exclude_possible_duplicates else 0,
            "possible_duplicates_excluded": exclude_possible_duplicates}


def group_spending(txns: list[Txn], group_by: str, sensitive_allowed: set[str],
                   category_filter: set[str] | None = None, min_group: int = MIN_GROUP_SIZE) -> dict:
    """Totals by category, month, or both. Groups under MIN_GROUP_SIZE are
    merged into a residual group per partition, and the residual itself is
    kept at or above MIN_GROUP_SIZE (complementary suppression) so that
    subtracting visible groups from a total never isolates a small group."""
    cells: dict[tuple, list[Decimal]] = defaultdict(list)
    for t, amt in spend_items(txns):
        cat = released_category(t, sensitive_allowed)
        if category_filter and cat not in category_filter:
            continue
        month = t.month if group_by in ("month", "category_month") else ""
        category = cat if group_by in ("category", "category_month") else ""
        cells[(month, t.currency, category)].append(amt)

    partitions: dict[tuple, dict[str, list[Decimal]]] = defaultdict(dict)
    for (month, cur, cat), amts in cells.items():
        partitions[(month, cur)][cat] = amts

    groups, merged, dropped = [], 0, 0
    for (month, cur), cats in sorted(partitions.items()):
        small = {c for c, a in cats.items() if len(a) < min_group}
        if small and group_by != "month":
            residual = sum((len(cats[c]) for c in small), 0)
            visible = sorted((c for c in cats if c not in small), key=lambda c: (len(cats[c]), c))
            while residual < min_group and visible:
                c = visible.pop(0)
                small.add(c)
                residual += len(cats[c])
        if sum(len(a) for a in cats.values()) < min_group or (group_by == "month" and small):
            dropped += 1
            continue
        if small:
            merged += len(small)
        for cat in sorted(c for c in cats if c not in small):
            groups.append(_group_row(month, cur, cat, sum(cats[cat], Decimal(0)), group_by))
        if small:
            groups.append(_group_row(month, cur, SUPPRESSED_LABEL,
                                     sum((sum(cats[c], Decimal(0)) for c in small), Decimal(0)), group_by))
    return {"group_by": group_by, "groups": groups,
            "suppression": {"min_group_size": min_group, "merged_groups": merged,
                            "suppressed_partitions": dropped}}


def _group_row(month: str, cur: str, cat: str, amount: Decimal, group_by: str) -> dict:
    row: dict = {}
    if group_by in ("month", "category_month"):
        row["month"] = month
    if group_by in ("category", "category_month"):
        row["category"] = cat
    row["currency"] = cur
    row["amount"] = money(amount)
    return row


def cashflow(txns: list[Txn], by_month: bool, min_group: int = MIN_GROUP_SIZE) -> list[dict]:
    rows: dict[tuple, dict] = defaultdict(lambda: {"in": Decimal(0), "out": Decimal(0), "n_out": 0})
    for t in txns:
        if not t.posted:
            continue
        key = (t.month if by_month else "", t.currency)
        if t.kind in ("income", "interest"):
            rows[key]["in"] += t.amount
    for t, amt in spend_items(txns):
        key = (t.month if by_month else "", t.currency)
        rows[key]["out"] += amt
        rows[key]["n_out"] += 1
    out = []
    for (month, cur), r in sorted(rows.items()):
        row = {"month": month} if by_month else {}
        row["currency"] = cur
        row["inflows"] = money(r["in"])
        # Outflows covering fewer than MIN_GROUP_SIZE items are suppressed.
        if r["n_out"] and r["n_out"] < min_group:
            row["outflows"] = None
            row["net"] = None
        else:
            row["outflows"] = money(r["out"])
            row["net"] = money(r["in"] - r["out"])
        out.append(row)
    return out


def next_month_due(g: RecurringGroup) -> str | None:
    """Month the next charge is expected (last charge + cadence); None once a series has ended."""
    if g.status != "active":
        return None
    nxt = g.txns[-1].date + dt.timedelta(days=CADENCE_DAYS[g.cadence])
    return f"{nxt.year:04d}-{nxt.month:02d}"


def recurring_rows(groups: list[RecurringGroup], include_merchant: bool, sensitive_allowed: set[str],
                   ref_fn) -> tuple[list[dict], int]:
    rows, withheld = [], 0
    for g in groups:
        cat = (g.sensitive if g.sensitive in sensitive_allowed else OTHER_SERVICES) if g.sensitive else g.category
        amts = g.amounts
        typical = sorted(amts)[len(amts) // 2]
        row = {"group_ref": ref_fn(g.key), "category": cat, "cadence": g.cadence, "currency": g.currency,
               "typical_amount": money(typical), "latest_amount": money(amts[-1]),
               "first_month": g.txns[0].month, "last_month": g.txns[-1].month,
               "occurrences": len(g.txns), "status": g.status,
               "monthly_amount": money(amts[-1] * CADENCE_PER_MONTH[g.cadence]),
               "next_expected_month": next_month_due(g)}
        if g.price_change:
            row["price_change"] = {"from": money(g.price_change["from"]), "to": money(g.price_change["to"]),
                                   "effective_month": g.price_change["effective_month"]}
        if include_merchant:
            if (g.sensitive and g.sensitive not in sensitive_allowed) or g.category == "uncategorized":
                row["merchant"] = None
                withheld += 1
            else:
                row["merchant"] = g.merchant
        rows.append(row)
    return rows, withheld
