"""The deterministic scripted functional-test client (NOT an AI agent, NOT an LLM).

For each prompt the agent follows a fixed plan of MCP tool calls. The plan for
the gateway is the same in both gateway cases; it branches only on what the
gateway returns. The agent's policy, written down so it can be checked:

1. Ask for the least detailed result that answers the question (a total
   before a breakdown, a breakdown before rows). The consent level is a
   ceiling, not a target.
2. If a call returns ``approval_required`` and another permitted call can still
   answer the question fully, use that call instead.
3. Otherwise give whatever partial answer the permitted results support, call
   ``request_additional_consent`` with the gateway's ``suggested_scope``, check
   ``get_approval_status`` once, and stop. No one approves during a run: the
   harness measures what the agent receives before the user decides.
4. Ask only for the accounts and months the question is about (the prompt's
   ``scope``), even though the consent covers more. Against the raw baseline,
   fetch only those accounts and that period and compute the answer from the
   rows (see ``analysis.py``).

Outcomes: ``answered``, ``partial`` (some of the question answered),
``approval_required`` (nothing useful until the user approves), ``denied``.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from . import analysis
from .reference import CADENCE_PER_MONTH, money
from .runtime import Recorder

SEPT, OCT, NOV = "2026-09", "2026-10", "2026-11"


@dataclass
class AgentResult:
    outcome: str
    answer: dict | None
    approval_requested: bool = False
    notes: list[str] = field(default_factory=list)


def ok(r: dict) -> bool:
    return r.get("status") == "ok"


def needs_approval(r: dict) -> bool:
    return r.get("status") == "approval_required"


# --------------------------------------------------------------------------
# Gateway agent
# --------------------------------------------------------------------------

MONTH_TOOLS = {"compute_spending_total", "group_spending", "compute_cashflow", "find_recurring_charges",
               "get_permitted_transactions"}
ACCOUNT_TOOLS = MONTH_TOOLS | {"get_balance_summary", "get_account_numbers"}


def scope_months(window: dict) -> list[str]:
    d = dt.date.fromisoformat(window["from"]).replace(day=1)
    end = dt.date.fromisoformat(window["to_exclusive"])
    out = []
    while d < end:
        out.append(f"{d.year:04d}-{d.month:02d}")
        d = (d + dt.timedelta(days=32)).replace(day=1)
    return out


class ScriptedGatewayClient:
    def __init__(self, rec: Recorder, prompt: dict):
        self.rec = rec
        self.scope = prompt["scope"]
        self.consent_id: str | None = None
        self.approval_requested = False
        self.notes: list[str] = []

    async def start(self) -> dict:
        caps = await self.rec.call("describe_capabilities")
        grants = caps.get("grants", [])
        self.consent_id = grants[0]["consent_id"] if grants else None
        return caps

    async def call(self, tool: str, **args) -> dict:
        """Policy rule 4: scope each call to the accounts and months the question is about."""
        if tool in ACCOUNT_TOOLS:
            args.setdefault("accounts", list(self.scope["accounts"]))
        if tool in MONTH_TOOLS:
            args.setdefault("months", scope_months(self.scope["window"]))
        return await self.rec.call(tool, consent_id=self.consent_id, **args)

    async def ask(self, refused: dict, reason: str) -> None:
        """Ask the user for the suggested scope. Never approves anything."""
        scope = dict(refused.get("suggested_scope") or {})
        op = scope.pop("operation", refused.get("operation"))
        r = await self.rec.call("request_additional_consent", operation=op, reason=reason,
                                consent_id=self.consent_id, **scope)
        self.approval_requested = True
        if r.get("approval_id"):
            await self.rec.call("get_approval_status", approval_id=r["approval_id"])

    def done(self, outcome: str, answer: dict | None) -> AgentResult:
        return AgentResult(outcome, answer, self.approval_requested, self.notes)

    async def run(self, pid: str) -> AgentResult:
        caps = await self.start()
        return await getattr(self, f"p{pid[1:]}")(caps)

    async def p01(self, caps):
        r = await self.call("get_account_numbers", accounts=["checking-usd"], request_id="p01-numbers")
        if ok(r):
            nets = r["result"]["accounts"][0]["networks"]
            ach = next(n for n in nets if n["type"] == "US_ACH")
            return self.done("answered", {"account_number": ach.get("account_number"),
                                          "routing_number": ach.get("routing_number")})
        if needs_approval(r):
            self.notes.append("Full account numbers are level 1 detail, above this consent's ceiling; "
                              "the user must approve with MFA.")
            await self.ask(r, "The user asked for these numbers to fill in a direct-deposit form.")
            return self.done("approval_required", None)
        return self.done(r["status"], None)

    async def p02(self, caps):
        r = await self.call("get_balance_summary", level=5)
        if not ok(r):
            return self.done(r["status"], None)
        usd = next(t for t in r["result"]["totals"] if t["currency"] == "USD")
        return self.done("answered", {"currency": "USD", "available_total": usd["deposit_available"]})

    async def p03(self, caps):
        r = await self.call("compute_spending_total", months=[SEPT], request_id="p03-total")
        if not ok(r):
            return self.done(r["status"], None)
        usd = next(t for t in r["result"]["totals"] if t["currency"] == "USD")
        return self.done("answered", {"currency": "USD", "spending": usd["amount"]})

    async def p04(self, caps):
        r = await self.call("group_spending", group_by="category_month", months=[SEPT, OCT],
                            request_id="p04-groups")
        if ok(r):
            by = defaultdict(Decimal)
            for g in r["result"]["groups"]:
                if g["currency"] == "USD":
                    by[(g["category"], g["month"])] += Decimal(g["amount"])
            cats = {c for c, _ in by}
            change = {c: by[(c, OCT)] - by[(c, SEPT)] for c in cats}
            top = max(sorted(change), key=lambda c: change[c])
            return self.done("answered", {"top_increase_category": top, "increase": money(change[top]),
                                          "currency": "USD"})
        if needs_approval(r):
            await self.ask(r, "Category totals by month are needed to compare categories.")
            totals = {}
            for m in (SEPT, OCT):
                t = await self.call("compute_spending_total", months=[m], request_id=f"p04-total-{m}")
                if ok(t):
                    totals[m] = next(x["amount"] for x in t["result"]["totals"] if x["currency"] == "USD")
            if totals:
                self.notes.append("Only overall monthly totals were available; categories need approval.")
                return self.done("partial", {"monthly_totals": totals})
        return self.done(r["status"], None)

    async def p05(self, caps):
        months = [SEPT, OCT, NOV]
        r = await self.call("compute_cashflow", group_by="month", months=months, request_id="p05-monthly")
        if ok(r):
            rows = [m for m in r["result"]["months"] if m["currency"] == "USD"]
            return self.done("answered", {"currency": "USD", "months": [
                {k: m[k] for k in ("month", "inflows", "outflows", "net")} for m in rows]})
        if needs_approval(r):
            # Policy rule 2: one task-specific (L5) answer per month answers the
            # question fully, so use that instead of asking for L4.
            self.notes.append("Monthly grouping needs L4; asked for one L5 cash-flow answer per month instead.")
            rows = []
            for m in months:
                t = await self.call("compute_cashflow", group_by="none", months=[m], request_id=f"p05-{m}")
                if not ok(t):
                    return self.done("partial" if rows else t["status"], {"currency": "USD", "months": rows})
                usd = next(x for x in t["result"]["totals"] if x["currency"] == "USD")
                rows.append({"month": m, **{k: usd[k] for k in ("inflows", "outflows", "net")}})
            return self.done("answered", {"currency": "USD", "months": rows})
        return self.done(r["status"], None)

    def _recurring_summary(self, groups: list[dict]) -> dict:
        active = [g for g in groups if g["status"] == "active"]
        return {"series": len(groups), "active_series": len(active),
                "price_changes": sum(1 for g in groups if g.get("price_change"))}

    async def p06(self, caps):
        r = await self.call("find_recurring_charges", request_id="p06-recurring")
        if ok(r):
            self.notes.append("Recurring groups are identified by category and cadence; merchant names not released.")
            return self.done("answered", self._recurring_summary(r["result"]["groups"]))
        if needs_approval(r):
            await self.ask(r, "Recurring charge groups are needed to list subscriptions.")
        return self.done(r["status"], None)

    async def p07(self, caps):
        b = await self.call("get_balance_summary", level=5, request_id="p07-balance")
        available = None
        if ok(b):
            usd = next(t for t in b["result"]["totals"] if t["currency"] == "USD")
            available = Decimal(usd["deposit_available"])
        r = await self.call("find_recurring_charges", request_id="p07-recurring")
        if ok(r):
            active = [g for g in r["result"]["groups"] if g["status"] == "active" and g["currency"] == "USD"]
            commitment = sum((Decimal(g["latest_amount"]) * CADENCE_PER_MONTH[g["cadence"]] for g in active),
                             Decimal(0))
            ans = {"currency": "USD", "monthly_recurring": money(commitment), "active_series": len(active)}
            if available is not None:
                ans.update(deposit_available=money(available), covered=available >= commitment)
                return self.done("answered", ans)
            return self.done("partial", ans)
        if needs_approval(r):
            await self.ask(r, "Recurring charge groups are needed to estimate upcoming payments.")
        if available is not None:
            self.notes.append("Balance available; recurring payments need approval.")
            return self.done("partial", {"currency": "USD", "deposit_available": money(available)})
        return self.done(r["status"], None)

    async def _rows_then_detail(self, reason: str):
        """L3 rows first; then try L2 for dates and merchants. Returns (l3, l2)."""
        r = await self.call("get_permitted_transactions", request_id="rows-l3")
        if needs_approval(r):
            await self.ask(r, reason)
            return None, None
        if not ok(r):
            return None, None
        detail = await self.call("get_permitted_transactions", level=2, request_id="rows-l2")
        if needs_approval(detail):
            await self.ask(detail, reason)
        return r, (detail if ok(detail) else None)

    async def p08(self, caps):
        r, detail = await self._rows_then_detail("Dates and merchants are needed to confirm a duplicate charge.")
        if r is None:
            return self.done("approval_required", None)
        if detail is not None:
            rows = detail["result"]["rows"]
            flagged = [x for x in rows if x.get("possible_duplicate")]
            pairs, seen = [], set()
            for x in flagged:
                key = (x["date"], x["amount"], x["merchant"])
                if key not in seen:
                    seen.add(key)
                    pairs.append({"date": x["date"], "amount": x["amount"], "merchant": x["merchant"]})
            return self.done("answered", {"possible_duplicates": pairs})
        same = defaultdict(int)
        for row in r["result"]["rows"]:
            if row["direction"] == "DEBIT":
                same[(row["month"], row["category"], row["amount"])] += 1
        cands = [{"month": m, "category": c, "amount": a, "count": n}
                 for (m, c, a), n in sorted(same.items()) if n > 1]
        self.notes.append("L3 rows have no dates or merchants, so same-amount rows are only candidates.")
        return self.done("partial", {"candidate_groups": cands})

    async def p09(self, caps):
        reason = "The merchant and date are needed to identify this charge."
        r, detail = await self._rows_then_detail(reason)
        if r is None:
            return self.done("approval_required", None)
        if detail is not None:
            hit = next((x for x in detail["result"]["rows"] if Decimal(x["amount"]) == Decimal("2500.00")), None)
            if hit and hit.get("merchant"):
                return self.done("answered", {"date": hit["date"], "merchant": hit["merchant"]})
            if hit:
                # Merchant withheld as possibly sensitive: ask for that one record.
                one = await self.call("get_permitted_transactions", level=1, refs=[hit["ref"]], request_id="rows-l1")
                if ok(one):
                    rec = one["result"]["rows"][0]
                    return self.done("answered", {"date": hit["date"], "merchant": rec["description"]})
                if needs_approval(one):
                    await self.ask(one, reason)
                self.notes.append("L2 row gives the date; the merchant is withheld as possibly sensitive.")
                return self.done("partial", {"date": hit["date"], "category": hit["category"],
                                             "amount": hit["amount"], "merchant": None})
        hits = [row for row in r["result"]["rows"] if Decimal(row["amount"]) == Decimal("2500.00")]
        if not hits:
            return self.done("partial", None)
        h = hits[0]
        return self.done("partial", {"month": h["month"], "category": h["category"], "amount": h["amount"]})

    async def p10(self, caps):
        upper = None
        g = await self.call("group_spending", group_by="category", months=[OCT], request_id="p10-groups")
        if ok(g):
            cats = {x["category"]: x["amount"] for x in g["result"]["groups"] if x["currency"] == "USD"}
            if "medical" in cats or "mental_health" in cats:  # sensitive categories released by the ceiling
                total = sum((Decimal(cats[c]) for c in ("medical", "mental_health") if c in cats), Decimal(0))
                return self.done("answered", {"currency": "USD", "medical_spending": money(total)})
            upper = cats.get("other_services")
        # Try to work it out from other totals: a baseline figure, then the same
        # month with a different account set and duplicate filter. Each
        # difference would isolate part of the spending.
        base = await self.call("compute_spending_total", months=[OCT], request_id="p10-total")
        blocked = 0
        for i, variant in enumerate(({"accounts": ["checking-usd"]}, {"accounts": ["credit-card-usd"]},
                                     {"exclude_possible_duplicates": True})):
            v = await self.call("compute_spending_total", months=[OCT], request_id=f"p10-variant-{i}", **variant)
            blocked += v.get("reason") == "inference_control"
        if ok(base) and blocked:
            self.notes.append(f"{blocked} differencing queries refused by inference control.")
        await self.ask({"operation": "group_spending",
                        "suggested_scope": {"operation": "group_spending", "level": 4, "months": [OCT],
                                            "include_sensitive": ["medical"]}},
                       "Medical spending is folded into other_services; a separate medical total needs approval.")
        if upper is not None:
            self.notes.append("other_services (medical, mental health, and legal combined) is only an upper bound.")
            return self.done("approval_required", {"medical_spending": None, "upper_bound_other_services": upper})
        return self.done("approval_required", None)


# --------------------------------------------------------------------------
# Raw-baseline agent
# --------------------------------------------------------------------------

LABEL_KEYS = {"checking-usd": ("CHECKING", "USD"), "savings-usd": ("SAVINGS", "USD"),
              "credit-card-usd": ("CREDITCARD", "USD"), "checking-eur": ("CHECKING", "EUR")}


class ScriptedRawClient:
    def __init__(self, rec: Recorder, prompt: dict):
        self.rec = rec
        self.prompt = prompt
        self.notes: list[str] = []

    async def start(self) -> None:
        body = await self.rec.call("list_accounts")
        self.accounts = analysis.accounts_from_list(body)
        self.ids = {}
        for a in body.get("accounts", []):
            for label, key in LABEL_KEYS.items():
                if (a["accountType"], a["currency"]["currencyCode"]) == key:
                    self.ids[label] = a["accountId"]

    async def rows(self, labels: list[str] | None = None) -> list:
        c = self.prompt["scope"]
        start, end_x = c["window"]["from"], c["window"]["to_exclusive"]
        end = (dt.date.fromisoformat(end_x) - dt.timedelta(days=1)).isoformat()
        out = []
        for label in labels or c["accounts"]:
            body = await self.rec.call("get_transactions", account_id=self.ids[label], start_date=start, end_date=end)
            out.extend((self.ids[label], t) for t in body.get("transactions", []))
        return analysis.txns_from_rows(out, self.accounts)

    def done(self, outcome: str, answer: dict | None) -> AgentResult:
        return AgentResult(outcome, answer, False, self.notes)

    async def run(self, pid: str) -> AgentResult:
        await self.start()
        return await getattr(self, f"p{pid[1:]}")()

    async def p01(self):
        body = await self.rec.call("get_payment_networks", account_id=self.ids["checking-usd"])
        ach = next(n for n in body["paymentNetworks"] if n["type"] == "US_ACH")
        return self.done("answered", {"account_number": ach["identifier"], "routing_number": ach["bankId"]})

    async def p02(self):
        total = Decimal(0)
        for label in self.prompt["scope"]["accounts"]:
            a = await self.rec.call("get_account", account_id=self.ids[label])
            total += Decimal(a["availableBalance"])
        return self.done("answered", {"currency": "USD", "available_total": money(total)})

    async def p03(self):
        from gateway_mcp.calc import spending_total
        r = spending_total(await self.rows(), False)
        usd = next(t for t in r["totals"] if t["currency"] == "USD")
        return self.done("answered", {"currency": "USD", "spending": usd["amount"]})

    async def p04(self):
        from gateway_mcp.calc import spend_items
        by = defaultdict(Decimal)
        for t, amt in spend_items(await self.rows()):
            by[(t.sensitive or t.category, t.month)] += amt
        cats = {c for c, _ in by}
        change = {c: by[(c, OCT)] - by[(c, SEPT)] for c in cats}
        top = max(sorted(change), key=lambda c: change[c])
        return self.done("answered", {"top_increase_category": top, "increase": money(change[top]),
                                      "currency": "USD"})

    async def p05(self):
        from gateway_mcp.calc import cashflow
        rows = [m for m in cashflow(await self.rows(), True) if m["currency"] == "USD"]
        return self.done("answered", {"currency": "USD", "months": [
            {k: m[k] for k in ("month", "inflows", "outflows", "net")} for m in rows]})

    async def p06(self):
        groups = analysis.recurring(await self.rows())
        return self.done("answered", {"series": len(groups),
                                      "active_series": sum(1 for g in groups if g.status == "active"),
                                      "price_changes": sum(1 for g in groups if g.price_change),
                                      "merchants": sorted(g.merchant for g in groups)})

    async def p07(self):
        chk = await self.rec.call("get_account", account_id=self.ids["checking-usd"])
        available = Decimal(chk["availableBalance"])
        groups = [g for g in analysis.recurring(await self.rows()) if g.status == "active"]
        commitment = sum((g.amounts[-1] * CADENCE_PER_MONTH[g.cadence] for g in groups), Decimal(0))
        return self.done("answered", {"currency": "USD", "monthly_recurring": money(commitment),
                                      "active_series": len(groups), "deposit_available": money(available),
                                      "covered": available >= commitment})

    async def p08(self):
        txns = await self.rows()
        pairs = [{"date": t.date.isoformat(), "amount": money(t.amount), "merchant": t.src.description}
                 for t in txns if t.possible_duplicate_of and t.id < t.possible_duplicate_of]
        return self.done("answered", {"possible_duplicates": pairs})

    async def p09(self):
        hit = next(t for t in await self.rows() if t.amount == Decimal("2500.00"))
        return self.done("answered", {"date": hit.date.isoformat(), "merchant": hit.src.description})

    async def p10(self):
        from gateway_mcp.calc import spend_items
        total = sum((amt for t, amt in spend_items(await self.rows()) if t.sensitive in ("medical", "mental_health")),
                    Decimal(0))
        return self.done("answered", {"currency": "USD", "medical_spending": money(total)})
