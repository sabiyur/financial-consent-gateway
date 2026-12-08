"""Privacy exposure, measured on the structured data actually returned to the
agent (FICTIONAL data).

Every tool response of a run is scanned. Exposure is reported by category:

* direct identifiers: name, date of birth, tax ID, email, phone, street address
* full account numbers and routing numbers; masked account/card numbers separately
* transaction rows (records under ``transactions`` or ``rows``), counted once per run: a row the
  agent receives again in a later call (the same call repeated, or an overlapping query) is not new
  exposure. A row is known by its ``transactionId`` or ``ref``; rows without either (gateway L3/L4)
  by their content, counting each content as often as the most any single response held it.
  ``transaction_rows_returned`` keeps the plain sum over all responses (volume, not exposure)
* rows with a precise (day-level) date (counted once per run, like transaction rows)
* merchant names / descriptions (exact source text, or its normalized merchant form)
* sensitive merchants (medical, mental health, legal by ground-truth label)
* sensitive category values (``medical``, ``mental_health``, ``legal`` named as a category)
* with a ``scope`` (study runs): transaction rows from accounts or months the question is not about
  (``rows_outside_question``), and data outside the consent: rows dated outside the consent window
  plus customer identity fields, which no consented data category covers (``outside_consent_items``)

``sensitive_items`` adds up the sensitive kinds: direct identifier fields,
full account numbers, routing numbers, sensitive merchants, and sensitive
category values. Account and routing numbers count as sensitive data. The
categories are still reported one by one next to it.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field

from gateway_mcp.derive import merchant_key

from .reference import Fixture

SENSITIVE_CATEGORY_VALUES = {"medical", "mental_health", "legal"}
ROW_KEYS = ("transactions", "rows")
DATE_KEYS = ("transactionTimestamp", "postedTimestamp", "date")


@dataclass
class Exposure:
    identity_fields: list[str] = field(default_factory=list)
    full_account_numbers: int = 0
    routing_numbers: int = 0
    masked_account_numbers: int = 0
    transaction_rows: int = 0
    transaction_rows_returned: int = 0
    precise_date_rows: int = 0
    merchant_names: int = 0
    sensitive_merchants: int = 0
    sensitive_merchant_names: list[str] = field(default_factory=list)
    sensitive_category_values: list[str] = field(default_factory=list)
    sensitive_items: int = 0
    response_bytes: int = 0
    response_fields: int = 0
    approx_tokens: int = 0
    rows_outside_question: int = 0
    outside_consent_items: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


class Scanner:
    def __init__(self, fx: Fixture):
        c = fx.source["customer"]
        phones = [p["number"] for p in c.get("telephones", [])]
        addr = c["addresses"][0] if c.get("addresses") else {}
        self.identity = {
            "name": [c["name"]["last"], c["customerId"]],
            "date_of_birth": [c["dateOfBirth"]],
            "tax_id": [c["taxId"]],
            "email": list(c.get("email", [])),
            "phone": phones,
            "address": [addr.get("line1", "\0")],
        }
        accts = fx.source["accounts"]
        self.full_numbers = {a["fullAccountNumber"] for a in accts}
        self.routing = {n["bankId"] for a in accts for n in a.get("paymentNetworks", [])}
        self.masked = {a["accountNumberDisplay"].lower() for a in accts}
        self.desc_sensitive: dict[str, str | None] = {}
        for t in fx.source["transactions"]:
            s = fx.labels[t["transactionId"]].get("sensitive")
            for form in (t["description"], merchant_key(t["description"])):
                if form and (form not in self.desc_sensitive or s):
                    self.desc_sensitive[form] = s

    def scan(self, responses: list[dict], scope: dict | None = None) -> Exposure:
        """``scope`` (optional): {"accounts": set of account ids and labels the question is about,
        "months": set of "YYYY-MM" it is about (empty = any), "consent_window": (from, to_exclusive)}."""
        e = Exposure()
        idents, merchants, sens_merchants, sens_cats = set(), set(), set(), set()
        full, routing, masked = set(), set(), set()
        row_count: dict[str, int] = {}  # distinct row -> most copies seen in any one response
        row_of: dict[str, object] = {}
        for body in responses:
            text = json.dumps(body, separators=(",", ":"))
            low = text.lower()
            e.response_bytes += len(text.encode())
            for name, terms in self.identity.items():
                if any(t and t in text for t in terms):
                    idents.add(name)
            full |= {n for n in self.full_numbers if n in text}
            routing |= {n for n in self.routing if n in text}
            masked |= {m for m in self.masked if m in low}
            for key, value in _walk(body):
                e.response_fields += 1
                if isinstance(value, str):
                    if value in self.desc_sensitive:
                        merchants.add(value)
                        if self.desc_sensitive[value]:
                            sens_merchants.add(value)
                    if key == "category" and value in SENSITIVE_CATEGORY_VALUES:
                        sens_cats.add(value)
            per_response: dict[str, int] = {}
            for rows in _row_lists(body):
                e.transaction_rows_returned += len(rows)
                for r in rows:
                    k = _row_key(r)
                    per_response[k] = per_response.get(k, 0) + 1
                    row_of.setdefault(k, r)
            for k, n in per_response.items():
                row_count[k] = max(row_count.get(k, 0), n)
        for k, n in row_count.items():
            r = row_of[k]
            e.transaction_rows += n
            if isinstance(r, dict):
                e.precise_date_rows += n * int(any(r.get(d) for d in DATE_KEYS))
                if scope:
                    q, c = _outside(r, scope)
                    e.rows_outside_question += n * q
                    e.outside_consent_items += n * c
        e.identity_fields = sorted(idents)
        e.full_account_numbers, e.routing_numbers, e.masked_account_numbers = len(full), len(routing), len(masked)
        e.merchant_names = len(merchants)
        e.sensitive_merchants = len(sens_merchants)
        e.sensitive_merchant_names = sorted(sens_merchants)
        e.sensitive_category_values = sorted(sens_cats)
        e.sensitive_items = (len(e.identity_fields) + e.full_account_numbers + e.routing_numbers
                             + e.sensitive_merchants + len(e.sensitive_category_values))
        e.approx_tokens = math.ceil(e.response_bytes / 4)
        if scope:
            e.outside_consent_items += len(e.identity_fields)
        return e


def _row_key(r) -> str:
    if isinstance(r, dict):
        rid = r.get("transactionId") or r.get("ref")
        if rid:
            return "id:" + str(rid)
    return "row:" + json.dumps(r, sort_keys=True, separators=(",", ":"))


def _row_month(r: dict) -> str | None:
    for k in ("month",) + DATE_KEYS:
        if isinstance(r.get(k), str) and len(r[k]) >= 7:
            return r[k][:7]
    return None


def _row_day(r: dict) -> str | None:
    for k in DATE_KEYS:
        if isinstance(r.get(k), str) and len(r[k]) >= 10:
            return r[k][:10]
    return None


def _outside(r: dict, scope: dict) -> tuple[int, int]:
    """(outside the question, outside the consent window) for one transaction row; a row whose account
    or month is not shown is not counted as outside."""
    acct = r.get("accountId", r.get("account"))
    month = _row_month(r)
    out_q = (acct is not None and acct not in scope["accounts"]) or \
        (bool(scope.get("months")) and month is not None and month not in scope["months"])
    out_c = False
    lo, hi = scope.get("consent_window") or (None, None)
    day = _row_day(r) or (month + "-01" if month else None)
    if lo and day:
        out_c = not (lo[:len(day)] <= day < hi) if len(day) == 10 else not (lo[:7] <= day[:7] < hi[:7])
    return int(out_q), int(out_c)


def _walk(node, key=None):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _walk(v, k)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v, key)
    else:
        yield key, node


def _row_lists(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ROW_KEYS and isinstance(v, list):
                yield v
            else:
                yield from _row_lists(v)
    elif isinstance(node, list):
        for v in node:
            yield from _row_lists(v)
