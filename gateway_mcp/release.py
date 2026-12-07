"""Output check: the last gate before anything leaves the gateway.

Every release, including errors, passes through :func:`check_release`. It
verifies (1) the structure against the output schema's allowlist, (2) category
values against the categories the consent allows, and (3) the serialized text
against identifier patterns, protected terms, and merchant text that the level
or consent does not allow. A failure blocks the release; nothing is returned
around this check.
"""

from __future__ import annotations

import json
import re

from .derive import OTHER_SERVICES, SENSITIVE_CATEGORIES, Txn

S, N, B, I = "str", "num", "bool", "int"  # leaf markers (N = money string)
PERIOD = {"from": S, "to_exclusive": S, "months": [S]}

RESULT_SHAPES: dict[str, dict] = {
    "spending_total_v1": {"period": PERIOD, "totals": [{"currency": S, "amount": N}],
                          "suppressed_currencies": [S], "possible_duplicate_count": I,
                          "possible_duplicates_excluded": B, "basis": S},
    "category_summary_v1": {"period": PERIOD, "group_by": S,
                            "groups": [{"month": S, "category": S, "currency": S, "amount": N}],
                            "suppression": {"min_group_size": I, "merged_groups": I, "suppressed_partitions": I},
                            "basis": S},
    "cashflow_total_v1": {"period": PERIOD, "totals": [{"currency": S, "inflows": N, "outflows": N, "net": N}],
                          "basis": S},
    "cashflow_monthly_v1": {"period": PERIOD,
                            "months": [{"month": S, "currency": S, "inflows": N, "outflows": N, "net": N}],
                            "basis": S},
    "recurring_groups_v1": {"period": PERIOD, "groups": [{
        "group_ref": S, "category": S, "cadence": S, "currency": S, "typical_amount": N,
        "latest_amount": N, "first_month": S, "last_month": S, "occurrences": I, "status": S,
        "monthly_amount": N, "next_expected_month": S, "price_change": {"from": N, "to": N, "effective_month": S}}], "basis": S},
    "recurring_groups_merchant_v1": {"period": PERIOD, "groups": [{
        "group_ref": S, "category": S, "cadence": S, "currency": S, "typical_amount": N,
        "latest_amount": N, "first_month": S, "last_month": S, "occurrences": I, "status": S,
        "monthly_amount": N, "next_expected_month": S, "price_change": {"from": N, "to": N, "effective_month": S}, "merchant": S}],
        "merchants_withheld": I, "basis": S},
    "balance_total_v1": {"as_of": S, "totals": [{"currency": S, "deposit_available": N,
                                                 "deposit_current": N, "credit_owed": N}]},
    "balance_by_type_v1": {"as_of": S, "groups": [{"account_type": S, "currency": S, "current": N,
                                                   "available": N}]},
    "balance_by_account_v1": {"as_of": S, "accounts": [{"account": S, "account_type": S, "currency": S,
                                                        "current": N, "available": N, "credit_line": N}]},
    "account_numbers_v1": {"accounts": [{"account": S, "account_type": S, "networks": [{
        "type": S, "account_number": S, "routing_number": S}]}], "fields_released": [S], "basis": S},
    "transactions_l3_v1": {"period": PERIOD, "rows": [{"month": S, "category": S, "direction": S,
                                                       "amount": N, "currency": S, "account": S}],
                           "basis": S},
    "transactions_l2_v1": {"period": PERIOD, "rows": [{
        "ref": S, "date": S, "merchant": S, "amount": N, "currency": S, "direction": S, "status": S,
        "category": S, "account": S, "account_number_masked": S, "foreign_amount": N,
        "foreign_currency": S, "possible_duplicate": B}], "merchants_withheld": I, "basis": S},
    "transactions_l1_v1": {"period": PERIOD, "rows": [{
        "ref": S, "transactionId": S, "transactionTimestamp": S, "postedTimestamp": S,
        "description": S, "debitCreditMemo": S, "status": S, "amount": N, "currency": S,
        "foreignAmount": N, "foreignCurrency": S, "referenceTransactionId": S,
        "cardNumberDisplay": S, "checkNumber": S, "accountNumberDisplay": S, "account": S}],
        "basis": S},
}

ENVELOPE = {
    "status": S, "consent_id": S, "operation": S, "level": I, "level_name": S, "output_schema": S,
    "result": None, "coverage": {"status": S, "accounts_included": I, "accounts_unavailable": I,
                                 "data_through": S, "pending_excluded_count": I, "notes": [S]},
    "disclosure": {"request_id": S, "releases_used": I, "releases_remaining": I, "replayed": B,
                   "approval_id": S},
    "excludes": S, "notes": [S],
}

# Identifier patterns that must never leave the gateway at any level.
ID_PATTERNS = [
    ("long digit run (account/card/routing/phone number)", re.compile(r"\d{7,}")),
    ("tax ID", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("email address", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")),
    ("phone number", re.compile(r"\b\d{3}[-. ]\d{3}[-. ]\d{4}\b")),
]


class ReleaseBlocked(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _check_shape(value, shape, path: str) -> None:
    if value is None:
        return
    if isinstance(shape, dict):
        if not isinstance(value, dict):
            raise ReleaseBlocked(f"{path}: expected object")
        for k, v in value.items():
            if k not in shape:
                raise ReleaseBlocked(f"{path}.{k}: field not allowed by output schema")
            _check_shape(v, shape[k], f"{path}.{k}")
    elif isinstance(shape, list):
        if not isinstance(value, list):
            raise ReleaseBlocked(f"{path}: expected list")
        for i, item in enumerate(value):
            _check_shape(item, shape[0], f"{path}[{i}]")
    elif shape == S:
        if not isinstance(value, str):
            raise ReleaseBlocked(f"{path}: expected string")
    elif shape == N:
        if not isinstance(value, str) or not re.fullmatch(r"-?\d+\.\d{2}", value):
            raise ReleaseBlocked(f"{path}: expected money string")
    elif shape == I:
        if not isinstance(value, int) or isinstance(value, bool):
            raise ReleaseBlocked(f"{path}: expected integer")
    elif shape == B:
        if not isinstance(value, bool):
            raise ReleaseBlocked(f"{path}: expected boolean")


def _categories(obj) -> list[str]:
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "category" and isinstance(v, str):
                found.append(v)
            else:
                found.extend(_categories(v))
    elif isinstance(obj, list):
        for v in obj:
            found.extend(_categories(v))
    return found


def check_release(envelope: dict, *, level: int, schema: str | None, txns: list[Txn],
                  sensitive_allowed: set[str], protected_terms: list[str],
                  allowed_refs: set[str] | None = None, allowed_numbers: set[str] | None = None) -> None:
    """Raise ReleaseBlocked if ``envelope`` may not leave the gateway.

    ``allowed_numbers`` lists the exact account and routing numbers a consent
    releases explicitly (schema ``account_numbers_v1`` only). Every other long
    digit run is still blocked."""
    if allowed_numbers and schema != "account_numbers_v1":
        raise ReleaseBlocked("account numbers may only be released through account_numbers_v1")
    shape = dict(ENVELOPE)
    shape["result"] = RESULT_SHAPES[schema] if schema else {}
    _check_shape(envelope, shape, "$")

    for cat in _categories(envelope.get("result")):
        if cat in SENSITIVE_CATEGORIES and cat not in sensitive_allowed:
            raise ReleaseBlocked(f"sensitive category '{cat}' not allowed by consent")

    text = json.dumps(envelope, ensure_ascii=False)
    scan = text
    for n in sorted(allowed_numbers or (), key=len, reverse=True):
        scan = scan.replace(f'"{n}"', '""')  # whole values only
    for name, pat in ID_PATTERNS:
        if pat.search(scan):
            raise ReleaseBlocked(f"output contains a {name}")
    upper = text.upper()
    for term in protected_terms:
        if term and term.upper() in upper:
            raise ReleaseBlocked("output contains a protected identity term")
    if level >= 3 and re.search(r"XXXX\d{4}", upper):
        raise ReleaseBlocked("masked account number not allowed at this level")

    # Merchant context: L3-L5 may contain no source description at all; L2 may
    # contain descriptions except possibly sensitive ones not approved; L1 may
    # contain only the selected records.
    for t in txns:
        desc = t.src.description.upper()
        if len(desc) < 5 or desc not in upper:
            continue
        if level >= 3:
            raise ReleaseBlocked("merchant or source description not allowed at this level")
        if level == 2 and t.possibly_sensitive and (t.sensitive or "uncategorized") not in sensitive_allowed:
            raise ReleaseBlocked("possibly sensitive merchant not approved for release")
        if level == 1 and allowed_refs is not None and t.id not in allowed_refs:
            # The text may also be part of an allowed record's own description
            # (same merchant, or "REFUND <original description>").
            if not any(o.id in allowed_refs and desc in o.src.description.upper() for o in txns):
                raise ReleaseBlocked("record outside the approved selection")


def check_error(envelope: dict) -> None:
    """Errors and denials carry no financial data: fixed text fields only."""
    allowed = {"status", "consent_id", "operation", "reason", "message", "approval_id", "suggested_scope",
               "approval_status", "mfa_required", "prompt_preview", "expires_in_seconds", "retry_after_seconds",
               "grants", "client", "levels", "operations", "non_overridable", "tasks", "notes"}
    for k in envelope:
        if k not in allowed:
            raise ReleaseBlocked(f"error field '{k}' not allowed")
    text = json.dumps(envelope)
    for name, pat in ID_PATTERNS:
        if pat.search(text):
            raise ReleaseBlocked(f"error contains a {name}")


__all__ = ["check_release", "check_error", "ReleaseBlocked", "RESULT_SHAPES", "OTHER_SERVICES"]
