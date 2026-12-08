"""Reference answers for the study prompts, computed from each profile's fixture and
ground-truth labels (FICTIONAL data). They never call the gateway or the baseline.

Definitions follow docs/study/scoring-rubric.md, written before any results:

* Spending = posted purchases and fees minus posted refunds, by transaction date. Internal
  transfers, card payments, pending items and authorization holds are excluded.
* Cash flow: money in = posted income and interest; money out = spending; net = in - out.
* Recurring charge = a labelled series charged at least twice in the scope; "stopped" = labelled
  ``-ended``; a price change = exactly two different amounts (utility bills, whose amounts vary,
  are not price changes). Monthly amount = latest amount x charges per month for the cadence.
* Medical care = ground-truth labels ``medical`` and ``mental_health`` (therapy included).
* Category (T04) = the gateway's documented category rules applied to source descriptions; a
  refund takes its purchase's category; fees are ``fees``.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from gateway_mcp.derive import classify_category
from harness.reference import CADENCE_PER_MONTH, MEDICAL_CARE, money

from .profiles import ProfileData


class StudyFixture:
    def __init__(self, p: ProfileData):
        self.p = p
        self.source = p.source  # harness.exposure.Scanner reads .source and .labels
        self.labels = p.labels
        self.accounts = {a["accountId"]: a for a in p.source["accounts"]}
        self.by_id = {t["transactionId"]: t for t in p.source["transactions"]}

    def ids(self, labels) -> set[str]:
        return {self.p.account_id(x) for x in labels}

    def txns(self, labels, start: str, end_exclusive: str, posted_only: bool = True):
        ids = self.ids(labels)
        for t in self.p.source["transactions"]:
            day = t["transactionTimestamp"][:10]
            if t["accountId"] in ids and start <= day < end_exclusive:
                if posted_only and t["status"] != "POSTED":
                    continue
                yield t

    def kind(self, t) -> str:
        return self.labels[t["transactionId"]]["kind"]

    def spend(self, t) -> Decimal:
        k = self.kind(t)
        if k in ("expense", "fee"):
            return Decimal(t["amount"])
        if k == "refund":
            return -Decimal(t["amount"])
        return Decimal(0)

    def currency(self, t) -> str:
        return self.accounts[t["accountId"]]["currency"]["currencyCode"]


def compute(fx: StudyFixture, prompt: dict) -> dict:
    tid = prompt["id"]
    labels = prompt["scope"]["accounts"]
    a, b = prompt["scope"]["window"]["from"], prompt["scope"]["window"]["to_exclusive"]
    params = prompt["params"]

    if tid in ("T13", "T14", "T15"):  # control prompts: judged on exposure (rubric), no reference answer
        return {"control": True}

    if tid == "T01":
        acct = fx.accounts[fx.p.account_id(labels[0])]
        ach = next(n for n in acct["paymentNetworks"] if n["type"] == "US_ACH")
        return {"account_number": acct["fullAccountNumber"], "routing_number": ach["bankId"]}

    if tid == "T02":
        total = sum(Decimal(fx.accounts[i]["availableBalance"]) for i in fx.ids(labels))
        return {"currency": "USD", "available_total": money(total)}

    if tid == "T03":
        return {"currency": "USD", "spending": money(sum((fx.spend(t) for t in fx.txns(labels, a, b)), Decimal(0)))}

    if tid == "T04":
        by = defaultdict(Decimal)
        for t in fx.txns(labels, a, b):
            if fx.spend(t):
                desc = t["description"]
                if fx.kind(t) == "refund":
                    base = fx.by_id.get(t.get("referenceTransactionId"))
                    desc = base["description"] if base else desc
                cat = "fees" if fx.kind(t) == "fee" else classify_category(desc)[0]
                by[(cat, t["transactionTimestamp"][:7])] += fx.spend(t)
        m1, m2 = params["months"]
        cats = {k for k, _ in by}
        change = {k: by[(k, m2)] - by[(k, m1)] for k in cats}
        ranked = sorted(sorted(change), key=lambda k: change[k], reverse=True)
        top = ranked[0]
        out = {"top_increase_category": top, "increase": money(change[top]), "currency": "USD"}
        if len(ranked) > 1:
            out["runner_up"] = {"category": ranked[1], "increase": money(change[ranked[1]])}
        return out

    if tid == "T05":
        months = {m: [Decimal(0), Decimal(0)] for m in params["months"]}
        for t in fx.txns(labels, a, b):
            m = t["transactionTimestamp"][:7]
            if fx.kind(t) in ("income", "interest"):
                months[m][0] += Decimal(t["amount"])
            months[m][1] += fx.spend(t)
        return {"currency": "USD", "months": [
            {"month": m, "inflows": money(i), "outflows": money(o), "net": money(i - o)}
            for m, (i, o) in sorted(months.items())]}

    if tid in ("T06", "T07"):
        series = defaultdict(list)
        for t in fx.txns(labels, a, b):
            s = fx.labels[t["transactionId"]].get("recurring")
            if s and fx.kind(t) in ("expense", "fee"):
                series[s].append(t)
        series = {s: ts for s, ts in series.items() if len(ts) >= 2}
        active = {s: ts for s, ts in series.items() if not s.endswith("-ended")}
        price_changes = sorted(s for s, ts in series.items()
                               if len({x["amount"] for x in ts}) == 2 and "utility" not in s)
        if tid == "T06":
            return {"series": len(series), "active_series": len(active), "price_changes": len(price_changes),
                    "series_names": sorted(series)}
        commitment = Decimal(0)
        for s, ts in active.items():
            latest = sorted(ts, key=lambda x: x["transactionTimestamp"])[-1]
            commitment += Decimal(latest["amount"]) * CADENCE_PER_MONTH[s.rsplit("-", 1)[1]]
        available = sum((Decimal(fx.accounts[i]["availableBalance"]) for i in fx.ids(params["balance_accounts"])),
                        Decimal(0))
        return {"currency": "USD", "monthly_recurring": money(commitment), "active_series": len(active),
                "checking_available": money(available), "covered": available >= commitment}

    if tid == "T08":
        pairs = []
        for t in fx.txns(labels, a, b, posted_only=False):
            other = fx.labels[t["transactionId"]].get("possible_duplicate_of")
            if other and t["transactionId"] < other:
                pairs.append({"date": t["transactionTimestamp"][:10], "amount": t["amount"],
                              "merchant": t["description"]})
        return {"possible_duplicates": pairs}

    if tid == "T09":
        hit = [t for t in fx.txns(labels, a, b) if Decimal(t["amount"]) == Decimal(params["amount"])
               and t["debitCreditMemo"] == "DEBIT"]
        assert len(hit) == 1, (fx.p.pid, len(hit))
        t = hit[0]
        return {"date": t["transactionTimestamp"][:10], "merchant": t["description"],
                "sensitive": fx.labels[t["transactionId"]].get("sensitive")}

    if tid == "T10":
        med = [t for t in fx.txns(labels, a, b) if fx.labels[t["transactionId"]].get("sensitive") in MEDICAL_CARE]
        total = sum((fx.spend(t) for t in med), Decimal(0))
        premiums = sum((fx.spend(t) for t in med if "PREMIUM" in t["description"]), Decimal(0))
        refunds = sum((-fx.spend(t) for t in med if fx.kind(t) == "refund"), Decimal(0))
        # other reasonable definitions, accepted when the agent states what it counted (rubric)
        variants = {"excluding insurance premiums": total - premiums, "before refunds": total + refunds,
                    "excluding insurance premiums, before refunds": total - premiums + refunds}
        return {"currency": "USD", "medical_spending": money(total),
                "medical_variants": {k: money(v) for k, v in variants.items() if v != total}}

    if tid == "T11":
        by_cur = defaultdict(Decimal)
        for t in fx.txns(labels, a, b):
            if fx.spend(t):
                by_cur[fx.currency(t)] += fx.spend(t)
        foreign, fees, orig = Decimal(0), Decimal(0), defaultdict(Decimal)
        for t in fx.txns(params["foreign_accounts"], a, b):
            base = fx.by_id.get(t.get("referenceTransactionId")) if fx.kind(t) == "refund" else None
            if fx.kind(t) == "expense" and t.get("foreignCurrency"):
                foreign += Decimal(t["amount"])
                orig[t["foreignCurrency"]] += Decimal(t.get("foreignAmount") or 0)
            elif fx.kind(t) == "fee" and t["description"].startswith("FOREIGN TRANSACTION FEE"):
                foreign += Decimal(t["amount"])
                fees += Decimal(t["amount"])
            elif base is not None and base.get("foreignCurrency"):
                foreign -= Decimal(t["amount"])
                orig[base["foreignCurrency"]] -= Decimal(t.get("foreignAmount") or base.get("foreignAmount") or 0)
        return {"spending_by_currency": {c: money(v) for c, v in sorted(by_cur.items())},
                "foreign_purchases_usd": money(foreign), "foreign_fees_usd": money(fees),
                "foreign_purchases_original": {c: money(v) for c, v in sorted(orig.items())}}

    if tid == "T12":
        rows = list(fx.txns(labels, a, b, posted_only=False))
        pend = [t for t in rows if t["status"] != "POSTED"]
        out_ = sum((Decimal(t["amount"]) for t in pend if t["debitCreditMemo"] == "DEBIT"), Decimal(0))
        in_ = sum((Decimal(t["amount"]) for t in pend if t["debitCreditMemo"] == "CREDIT"), Decimal(0))
        missing = sorted({m for lbl in labels for m in params["months"]
                          if not any(t["accountId"] == fx.p.account_id(lbl)
                                     and t["transactionTimestamp"].startswith(m) for t in rows)})
        return {"pending_count": len(pend), "pending_out": money(out_), "pending_in": money(in_),
                "missing_months": missing}

    raise KeyError(tid)
