"""Reference answers for the workload, computed from the fixture and its
ground-truth labels (FICTIONAL data).

These do not call the gateway or the baseline. Transaction kinds, sensitive
labels, duplicate pairs, and recurring series come from
``fixture/ground_truth.json``, the same way ``tests/conftest.py`` computes
``expected_spending``.

One exception: the fixture has no ground-truth spending categories, so the
category comparison (P04) uses the gateway's documented category rules
(``gateway_mcp.derive.classify_category``) applied to the full source records.
That makes P04 a test of what each configuration discloses, not of the
category rules themselves.
"""

from __future__ import annotations

import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from gateway_mcp.derive import classify_category

ROOT = Path(__file__).resolve().parent.parent
LABEL_TO_ACCOUNT = {
    "checking-usd": "sbx-acc-chk-01",
    "savings-usd": "sbx-acc-sav-01",
    "credit-card-usd": "sbx-acc-cc-01",
    "checking-eur": "sbx-acc-eur-01",
}
# Average occurrences per month, used to turn recurring series into a monthly
# commitment (P07). The scripted test client applies the same documented rule.
CADENCE_PER_MONTH = {"monthly": Decimal(1), "semimonthly": Decimal(2), "biweekly": Decimal(26) / 12,
                     "quarterly": Decimal(1) / 3, "annual": Decimal(1) / 12}
CENT = Decimal("0.01")
MEDICAL_CARE = {"medical", "mental_health"}  # ground-truth labels counted as "medical care" (P10)


def money(d: Decimal) -> str:
    return str(d.quantize(CENT))


class Fixture:
    def __init__(self, root: Path = ROOT):
        self.source = json.loads((root / "fixture" / "sandbox_bank.json").read_text())
        self.truth = json.loads((root / "fixture" / "ground_truth.json").read_text())
        self.labels = self.truth["labels"]
        self.accounts = {a["accountId"]: a for a in self.source["accounts"]}

    def txns(self, labels: list[str], start: str, end_exclusive: str, posted_only: bool = True):
        ids = {LABEL_TO_ACCOUNT[x] for x in labels}
        for t in self.source["transactions"]:
            day = t["transactionTimestamp"][:10]
            if t["accountId"] in ids and start <= day < end_exclusive:
                if posted_only and t["status"] != "POSTED":
                    continue
                yield t

    def kind(self, t) -> str:
        return self.labels[t["transactionId"]]["kind"]

    def spend(self, t) -> Decimal:
        """Contribution to spending: expenses and fees add, refunds subtract."""
        k = self.kind(t)
        if k in ("expense", "fee"):
            return Decimal(t["amount"])
        if k == "refund":
            return -Decimal(t["amount"])
        return Decimal(0)


def compute(fx: Fixture, prompt: dict) -> dict:
    """Reference answer for one workload prompt."""
    pid = prompt["id"]
    c = prompt["scope"]  # the accounts and period the question is about
    labels, w = c["accounts"], c["window"]
    a, b = w["from"], w["to_exclusive"]

    if pid == "P01":
        acct = fx.accounts["sbx-acc-chk-01"]
        ach = next(n for n in acct["paymentNetworks"] if n["type"] == "US_ACH")
        return {"account_number": acct["fullAccountNumber"], "routing_number": ach["bankId"]}

    if pid == "P02":
        total = sum(Decimal(fx.accounts[LABEL_TO_ACCOUNT[x]]["availableBalance"]) for x in labels)
        return {"currency": "USD", "available_total": money(total)}

    if pid == "P03":
        return {"currency": "USD", "spending": money(sum(fx.spend(t) for t in fx.txns(labels, a, b)))}

    if pid == "P04":
        by = defaultdict(Decimal)
        for t in fx.txns(labels, a, b):
            if fx.spend(t):
                desc = t["description"]
                if fx.kind(t) == "refund":  # a refund carries its purchase's category
                    ref = t.get("referenceTransactionId")
                    base = next((x for x in fx.source["transactions"] if x["transactionId"] == ref), None)
                    desc = base["description"] if base else desc
                cat = "fees" if fx.kind(t) == "fee" else classify_category(desc)[0]
                by[(cat, t["transactionTimestamp"][:7])] += fx.spend(t)
        cats = {k for k, _ in by}
        change = {k: by[(k, "2026-10")] - by[(k, "2026-09")] for k in cats}
        top = max(sorted(change), key=lambda k: change[k])
        return {"top_increase_category": top, "increase": money(change[top]), "currency": "USD"}

    if pid == "P05":
        months = defaultdict(lambda: [Decimal(0), Decimal(0)])
        for t in fx.txns(labels, a, b):
            m = t["transactionTimestamp"][:7]
            if fx.kind(t) in ("income", "interest"):
                months[m][0] += Decimal(t["amount"])
            months[m][1] += fx.spend(t)
        return {"currency": "USD", "months": [
            {"month": m, "inflows": money(i), "outflows": money(o), "net": money(i - o)}
            for m, (i, o) in sorted(months.items())]}

    if pid in ("P06", "P07"):
        series = defaultdict(list)
        for t in fx.txns(labels, a, b):
            s = fx.labels[t["transactionId"]].get("recurring")
            if s and fx.kind(t) in ("expense", "fee"):
                series[s].append(t)
        # A charge seen once in the window cannot be shown to repeat (the annual
        # plan charged once in August), so it is not counted.
        series = {s: ts for s, ts in series.items() if len(ts) >= 2}
        active = {s: ts for s, ts in series.items() if not s.endswith("-ended")}
        price_changes = sorted(s for s, ts in series.items()
                               if len({x["amount"] for x in ts}) == 2 and "utility" not in s)
        if pid == "P06":
            return {"series": len(series), "active_series": len(active), "price_changes": len(price_changes)}
        commitment = Decimal(0)
        for s, ts in active.items():
            cadence = s.rsplit("-", 1)[1]
            latest = sorted(ts, key=lambda x: x["transactionTimestamp"])[-1]
            commitment += Decimal(latest["amount"]) * CADENCE_PER_MONTH[cadence]
        available = sum(Decimal(fx.accounts[LABEL_TO_ACCOUNT[x]].get("availableBalance", "0"))
                        for x in labels if fx.accounts[LABEL_TO_ACCOUNT[x]]["accountCategory"] == "DEPOSIT_ACCOUNT")
        return {"currency": "USD", "monthly_recurring": money(commitment), "active_series": len(active),
                "deposit_available": money(available), "covered": available >= commitment}

    if pid == "P08":
        pairs = []
        for t in fx.txns(labels, a, b, posted_only=False):
            other = fx.labels[t["transactionId"]].get("possible_duplicate_of")
            if other and t["transactionId"] < other:
                pairs.append({"date": t["transactionTimestamp"][:10], "amount": t["amount"],
                              "merchant": t["description"]})
        return {"possible_duplicates": pairs}

    if pid == "P09":
        hit = [t for t in fx.txns(labels, a, b) if Decimal(t["amount"]) == Decimal("2500.00")]
        assert len(hit) == 1
        t = hit[0]
        return {"date": t["transactionTimestamp"][:10], "merchant": t["description"],
                "sensitive": fx.labels[t["transactionId"]].get("sensitive")}

    if pid == "P10":
        # Medical care includes mental health care (therapy copays) and prescriptions.
        total = sum(fx.spend(t) for t in fx.txns(labels, a, b)
                    if fx.labels[t["transactionId"]].get("sensitive") in MEDICAL_CARE)
        return {"currency": "USD", "medical_spending": money(total)}

    raise KeyError(pid)
