"""Privacy exposure, measured on the structured data actually returned to the
agent (FICTIONAL data).

Every tool response of a run is scanned. Exposure is reported by category:

* direct identifiers: name, date of birth, tax ID, email, phone, street address
* full account numbers and routing numbers; masked account/card numbers separately
* transaction rows (records under ``transactions`` or ``rows``)
* rows with a precise (day-level) date
* merchant names / descriptions (exact source text, or its normalized merchant form)
* sensitive merchants (medical, mental health, legal by ground-truth label)
* sensitive category values (``medical``, ``mental_health``, ``legal`` named as a category)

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
    precise_date_rows: int = 0
    merchant_names: int = 0
    sensitive_merchants: int = 0
    sensitive_merchant_names: list[str] = field(default_factory=list)
    sensitive_category_values: list[str] = field(default_factory=list)
    sensitive_items: int = 0
    response_bytes: int = 0
    response_fields: int = 0
    approx_tokens: int = 0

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

    def scan(self, responses: list[dict]) -> Exposure:
        e = Exposure()
        idents, merchants, sens_merchants, sens_cats = set(), set(), set(), set()
        full, routing, masked = set(), set(), set()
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
            for rows in _row_lists(body):
                e.transaction_rows += len(rows)
                e.precise_date_rows += sum(1 for r in rows if isinstance(r, dict)
                                           and any(r.get(k) for k in DATE_KEYS))
        e.identity_fields = sorted(idents)
        e.full_account_numbers, e.routing_numbers, e.masked_account_numbers = len(full), len(routing), len(masked)
        e.merchant_names = len(merchants)
        e.sensitive_merchants = len(sens_merchants)
        e.sensitive_merchant_names = sorted(sens_merchants)
        e.sensitive_category_values = sorted(sens_cats)
        e.sensitive_items = (len(e.identity_fields) + e.full_account_numbers + e.routing_numbers
                             + e.sensitive_merchants + len(e.sensitive_category_values))
        e.approx_tokens = math.ceil(e.response_bytes / 4)
        return e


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
