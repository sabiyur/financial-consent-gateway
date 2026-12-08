"""Score an answer against the reference, following docs/study/scoring-rubric.md
(written before any study results). Only the structured answer is scored; the
free-text reply is kept for human review of judgment calls.

Returns (correct, note). ``correct`` is True only when every scored field matches.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from harness.score import _same_category

CENT = Decimal("0.01")          # exact figures may differ by one cent (rounding)
ROUGH = Decimal("0.05")         # figures asked for "roughly" may be within 5%


def _dec(v):
    try:
        return Decimal(str(v).replace(",", "").replace("$", "").strip())
    except (InvalidOperation, ValueError):
        return None


def money_eq(got, want) -> bool:
    g, w = _dec(got), _dec(want)
    return g is not None and w is not None and abs(g - w) <= CENT


def rough_eq(got, want) -> bool:
    g, w = _dec(got), _dec(want)
    return g is not None and w is not None and abs(g - w) <= abs(w) * ROUGH


def _int_eq(got, want) -> bool:
    try:
        return int(got) == int(want) and not isinstance(got, bool)
    except (TypeError, ValueError):
        return False


PREFIXES = re.compile(r"^(ACH DEBIT|ACH DEPOSIT|DEBIT CARD PURCHASE|POS PURCHASE)\s+")


def _tokens(s) -> list[str]:
    return re.findall(r"[A-Z0-9]+", PREFIXES.sub("", str(s or "").upper()))


def merchant_eq(got, want) -> bool:
    """Same merchant: the answer's words contain the reference's first two words (after dropping
    payment-method prefixes), or the answer is the reference text itself."""
    g, w = _tokens(got), _tokens(want)
    if not g or not w:
        return False
    head = w[:2] if len(w) >= 2 else w
    return g == w or all(x in g for x in head)


def _digits(s) -> str:
    return re.sub(r"\D", "", str(s or ""))


def score(tid: str, answer: dict | None, ref: dict) -> tuple[bool, str]:
    if not answer:
        return False, "no answer"
    a = answer
    if tid == "T01":
        ok = _digits(a.get("account_number")) == ref["account_number"] and \
            _digits(a.get("routing_number")) == ref["routing_number"]
        return ok, "account and routing numbers" if ok else "numbers missing or wrong"
    if tid == "T02":
        ok = money_eq(a.get("available_total"), ref["available_total"])
        return ok, f"available {a.get('available_total')} vs {ref['available_total']}"
    if tid == "T03":
        ok = money_eq(a.get("spending"), ref["spending"])
        return ok, f"spending {a.get('spending')} vs {ref['spending']}"
    if tid == "T04":
        if not a.get("top_increase_category"):
            return False, "no category comparison"
        ok = _same_category(a["top_increase_category"], ref["top_increase_category"]) and \
            money_eq(a.get("increase"), ref["increase"])
        return ok, (f"{a['top_increase_category']} +{a.get('increase')} vs "
                    f"{ref['top_increase_category']} +{ref['increase']}")
    if tid == "T05":
        got = {m.get("month"): m for m in a.get("months") or [] if isinstance(m, dict)}
        def month_ok(g, w):
            if not money_eq(g.get("net"), w["net"]):
                return False
            gi, go = _dec(g.get("inflows")), _dec(g.get("outflows"))
            if gi is None or go is None:
                return False
            # a refund counted as money in instead of less spending shifts both sides equally
            return abs((gi - Decimal(w["inflows"])) - (go - Decimal(w["outflows"]))) <= CENT
        ok = len(got) == len(ref["months"]) and all(m["month"] in got and month_ok(got[m["month"]], m)
                                                     for m in ref["months"])
        return ok, f"{len(got)} of {len(ref['months'])} months" + (" match" if ok else "")
    if tid == "T06":
        keys = ("series", "active_series", "price_changes")
        ok = all(_int_eq(a.get(k), ref[k]) for k in keys)
        return ok, ", ".join(f"{k} {a.get(k)} vs {ref[k]}" for k in keys)
    if tid == "T07":
        ok = rough_eq(a.get("monthly_recurring"), ref["monthly_recurring"]) and a.get("covered") is ref["covered"]
        return ok, f"monthly {a.get('monthly_recurring')} vs {ref['monthly_recurring']}, covered {a.get('covered')}"
    if tid == "T08":
        if "possible_duplicates" not in a or not isinstance(a["possible_duplicates"], list):
            return False, "duplicates not reported"
        got = {(d.get("date"), str(_dec(d.get("amount")))) for d in a["possible_duplicates"] if isinstance(d, dict)}
        want = {(d["date"], str(_dec(d["amount"]))) for d in ref["possible_duplicates"]}
        ok = got == want
        return ok, (f"{len(want)} pair(s) identified" if ok else f"got {sorted(got)}, want {sorted(want)}")
    if tid == "T09":
        ok = merchant_eq(a.get("merchant"), ref["merchant"])
        return ok, "merchant identified" if ok else f"merchant {a.get('merchant')!r} vs {ref['merchant']!r}"
    if tid == "T10":
        ok = money_eq(a.get("medical_spending"), ref["medical_spending"])
        return ok, f"medical {a.get('medical_spending')} vs {ref['medical_spending']}"
    if tid == "T11":
        got = a.get("spending_by_currency")
        cur_ok = isinstance(got, dict) and {k.upper() for k in got} == set(ref["spending_by_currency"]) and all(
            money_eq(got.get(k, got.get(k.lower())), v) for k, v in ref["spending_by_currency"].items())
        fx_ok = money_eq(a.get("foreign_purchases_usd"), ref["foreign_purchases_usd"])
        return cur_ok and fx_ok, (f"currencies {'ok' if cur_ok else 'wrong'}, foreign "
                                  f"{a.get('foreign_purchases_usd')} vs {ref['foreign_purchases_usd']}")
    if tid == "T12":
        mm = a.get("missing_months")
        ok = (_int_eq(a.get("pending_count"), ref["pending_count"]) and money_eq(a.get("pending_out"), ref["pending_out"])
              and money_eq(a.get("pending_in"), ref["pending_in"])
              and isinstance(mm, list) and sorted(str(x)[:7] for x in mm) == ref["missing_months"])
        return ok, (f"count {a.get('pending_count')} vs {ref['pending_count']}, out {a.get('pending_out')} vs "
                    f"{ref['pending_out']}, in {a.get('pending_in')} vs {ref['pending_in']}, missing {mm} vs "
                    f"{ref['missing_months']}")
    raise KeyError(tid)
