"""Derived facts the bank does not serve: transaction kind, category,
sensitivity, transfer pairs, refunds, possible duplicates, recurring charges.

Everything here runs inside the gateway over source records. Nothing in this
module decides what is released; that is policy.py and release.py.

Merchant text is untrusted data. It is only ever matched against fixed
patterns; it never selects code paths beyond classification.
"""

from __future__ import annotations

import datetime as dt
import re
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from .source import SourceAccount, SourceTxn

# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

# Sensitive categories (checked first). An unknown merchant is never assumed
# safe: it gets category "uncategorized", which is treated as possibly
# sensitive wherever merchant context could be released.
SENSITIVE_RULES: list[tuple[str, str]] = [
    ("mental_health", r"BEHAVIORAL|THERAPY|THERAPIST|COUNSEL|PSYCH|MENTAL"),
    ("medical", r"ONCOLOGY|PHARMACY|\bRX\b|CLINIC|HOSPITAL|MEDICAL|DENTAL|PHYSICIAN|LABCORP|URGENT CARE"),
    # "COURT" alone also matches street and apartment names ("ELMWOOD COURT
    # APARTMENTS"), so only court-specific phrases count as legal.
    ("legal", r"\bLAW\b|\bLLP\b|ATTORNEY|LEGAL|BAIL|COURTHOUSE|COURT FEE|CLERK OF COURT|SUPERIOR COURT"),
]
SENSITIVE_CATEGORIES = frozenset(c for c, _ in SENSITIVE_RULES)

SPEND_RULES: list[tuple[str, str]] = [
    ("fees", r"\bFEE\b"),
    ("housing", r"\bRENT\b|APARTMENTS|MORTGAGE"),
    ("utilities", r"POWER AND LIGHT|ELECTRIC|FIBER|INTERNET|WIRELESS|\bMOBILE\b|WATER"),
    ("debt_payments", r"AUTO FINANCE|LOAN PMT|LOAN PAYMENT"),
    ("insurance", r"INSURANCE"),
    ("groceries", r"FRESHMART|MERCADO|GROCER|SUPERMARKET"),
    ("dining", r"CAFE|PIZZA|TAQUERIA|RAMEN|GREEN BOWL|RESTAURANT|COFFEE"),
    ("transportation", r"QUICKFUEL|FUEL|TRANSIT|PARKING"),
    ("subscriptions", r"STREAMFLIX|TUNEWAVE|CLOUDBOX|ANTIVIRUS|SUBSCRIPTION|PREMIUM"),
    ("fitness", r"\bGYM\b|FITPULSE|FITNESS"),
    ("shopping", r"ONLINE MART|OUTFITTERS|\bSTORE\b"),
    ("travel", r"HOTEL|\bINN\b|MUSEU|AIRLINE"),
    ("cash", r"\bATM\b|CASH WITHDRAWAL"),
    ("checks", r"^CHECK\b"),
    # Added for the 20-profile study. Checked after the rules above, so the
    # original customer's categories do not change.
    ("childcare", r"DAYCARE|CHILDCARE|AFTERSCHOOL|PRESCHOOL"),
    ("education", r"TUITION|UNIVERSITY"),
    ("taxes", r"TAX PAYMENT|EST TAX"),
    ("remittances", r"REMITTANCE"),
    ("business_expenses", r"WHOLESALE|OFFICE SUPPLY|COWORKING|VENDOR|PAYROLL SERVICE"),
    ("interest_charges", r"INTEREST CHARGE"),
    ("dining", r"DINER|BISTRO|BURGER|SUSHI|GRILL"),
    ("transportation", r"AUTO REPAIR|AUTO SERVICE|\bTIRE\b|\bMETRO\b|\bRAIL\b|TRUCK RENTAL"),
    ("shopping", r"ELECTRONICS|JEWELER|HOME GOODS|\bBOOKS\b|DUTY FREE|\bSHOP\b"),
    ("moving", r"MOVING"),
]

INCOME_RULES: list[tuple[str, str]] = [
    ("salary", r"PAYROLL|SALARY"),
    ("business_income", r"INVOICE"),
    ("deposits", r"DEPOSIT"),
]

# Categories released to agents. Sensitive ones collapse to "other_services"
# unless the consent names them (paper section 5, "Categories need rules of
# their own").
OTHER_SERVICES = "other_services"


def classify_category(desc: str) -> tuple[str, str | None]:
    """Return (internal_category, sensitive_category_or_None) for a debit."""
    d = desc.upper()
    for cat, pat in SENSITIVE_RULES:
        if re.search(pat, d):
            return cat, cat
    for cat, pat in SPEND_RULES:
        if re.search(pat, d):
            return cat, None
    return "uncategorized", None


def income_type(desc: str) -> str:
    d = desc.upper()
    for kind, pat in INCOME_RULES:
        if re.search(pat, d):
            return kind
    return "other_income"


# ---------------------------------------------------------------------------
# Enriched transactions
# ---------------------------------------------------------------------------

KINDS = ("expense", "fee", "refund", "income", "interest", "internal_transfer", "authorization_hold")


@dataclass
class Txn:
    src: SourceTxn
    kind: str = "expense"
    category: str = "uncategorized"
    sensitive: str | None = None
    income_type: str | None = None
    transfer_pair: str | None = None
    refund_of: str | None = None
    possible_duplicate_of: str | None = None
    recurring_group: str | None = None

    # convenience pass-throughs
    @property
    def id(self) -> str: return self.src.txn_id
    @property
    def account_id(self) -> str: return self.src.account_id
    @property
    def amount(self) -> Decimal: return self.src.amount
    @property
    def currency(self) -> str: return self.src.currency
    @property
    def month(self) -> str: return self.src.month
    @property
    def date(self) -> dt.date: return self.src.date
    @property
    def posted(self) -> bool: return self.src.status == "POSTED"
    @property
    def is_debit(self) -> bool: return self.src.direction == "DEBIT"

    @property
    def possibly_sensitive(self) -> bool:
        return self.sensitive is not None or self.category == "uncategorized"


_OWN_ACCOUNT_REF = re.compile(r"XXXX(\d{4})")
_TRANSFER_TEXT = re.compile(r"TRANSFER (TO|FROM)|CARD PAYMENT")


def enrich(txns: list[SourceTxn], accounts: list[SourceAccount]) -> list[Txn]:
    """Classify every source transaction. ``accounts`` is the customer's account
    list (masked numbers only), used to recognise transfers whose other leg is
    outside the consented account scope."""
    own_masks = {a.masked_number[-4:] for a in accounts if a.masked_number}
    cat_of = {a.account_id: a.category for a in accounts}
    out = [Txn(t) for t in txns]
    by_id = {t.id: t for t in out}

    # 1. Internal transfer pairs: equal debit and credit on two own accounts at
    #    the same timestamp.
    legs: dict[tuple, list[Txn]] = defaultdict(list)
    for t in out:
        legs[(t.src.timestamp, t.amount, t.currency)].append(t)
    for group in legs.values():
        debits = [t for t in group if t.is_debit and not t.transfer_pair]
        credits = [t for t in group if not t.is_debit and not t.transfer_pair]
        for d in debits:
            for c in credits:
                if c.account_id != d.account_id and not c.transfer_pair:
                    d.transfer_pair, c.transfer_pair = c.id, d.id
                    break

    for t in out:
        d = t.src.description.upper()
        if t.src.status == "AUTHORIZATION":
            t.kind = "authorization_hold"
        elif t.transfer_pair:
            t.kind = "internal_transfer"
        elif _TRANSFER_TEXT.search(d) and any(m in own_masks for m in _OWN_ACCOUNT_REF.findall(d)):
            t.kind = "internal_transfer"  # other leg outside the fetched scope
        elif (not t.is_debit and cat_of.get(t.account_id) == "LOC_ACCOUNT"
              and not t.src.reference_id and d.startswith("PAYMENT")):
            # A card payment. Assumption: payments to the customer's card come
            # from the customer (documented in docs/gateway.md).
            t.kind = "internal_transfer"
        elif not t.is_debit and (t.src.reference_id or d.startswith("REFUND")):
            t.kind = "refund"
            t.refund_of = t.src.reference_id
        elif not t.is_debit and "INTEREST" in d:
            t.kind = "interest"
        elif not t.is_debit:
            t.kind = "income"
            t.income_type = income_type(d)
        elif re.search(r"\bFEE\b", d):
            t.kind = "fee"
        else:
            t.kind = "expense"

        if t.kind in ("expense", "fee", "authorization_hold", "refund"):
            # Refunds take the category of the purchase they reverse when known.
            base = by_id.get(t.refund_of) if t.refund_of else None
            t.category, t.sensitive = classify_category(base.src.description if base else
                                                        re.sub(r"^REFUND\s+", "", d))
            if t.kind == "fee":
                t.category = "fees"
        elif t.kind in ("income", "interest"):
            t.category = "income" if t.kind == "income" else "interest"
        elif t.kind == "internal_transfer":
            t.category = "transfer"

    mark_possible_duplicates(out)
    return out


def mark_possible_duplicates(txns: list[Txn], window_minutes: int = 10) -> None:
    """Same account, description, amount and direction within 10 minutes.
    The source does not confirm duplicates, so these are only *possible*."""
    groups: dict[tuple, list[Txn]] = defaultdict(list)
    for t in txns:
        groups[(t.account_id, t.src.description, t.amount, t.src.direction)].append(t)
    for g in groups.values():
        g.sort(key=lambda t: t.src.timestamp)
        for a, b in zip(g, g[1:]):
            ta = dt.datetime.fromisoformat(a.src.timestamp.replace("Z", "+00:00"))
            tb = dt.datetime.fromisoformat(b.src.timestamp.replace("Z", "+00:00"))
            if (tb - ta) <= dt.timedelta(minutes=window_minutes):
                a.possible_duplicate_of, b.possible_duplicate_of = b.id, a.id


# ---------------------------------------------------------------------------
# Recurring charges
# ---------------------------------------------------------------------------

CADENCES = [  # name, min median days, max median days, tolerance per interval, grace days
    ("biweekly", 13, 15, 2, 7),
    ("semimonthly", 14, 17, 3, 7),
    ("monthly", 26, 35, 5, 12),
    ("quarterly", 85, 95, 10, 20),
    ("annual", 350, 380, 20, 45),
]
CADENCE_DAYS = {"biweekly": 14, "semimonthly": 15, "monthly": 30, "quarterly": 91, "annual": 365}
# Average charges per month, to state a recurring charge as a monthly amount.
CADENCE_PER_MONTH = {"biweekly": Decimal(26) / 12, "semimonthly": Decimal(2), "monthly": Decimal(1),
                     "quarterly": Decimal(1) / 3, "annual": Decimal(1) / 12}
# Cash and checks are not charges by a merchant. Restaurant visits and grocery
# runs are spending habits: two visits a month or a quarter apart at similar
# amounts are a coincidence, not a recurring charge.
NOT_RECURRING_CATEGORIES = {"cash", "checks", "dining", "groceries"}


def merchant_key(desc: str) -> str:
    d = desc.upper()
    d = re.sub(r"^(ACH DEBIT|ACH DEPOSIT|DEBIT CARD PURCHASE|POS PURCHASE)\s+", "", d)
    d = " ".join(tok for tok in d.replace("#", " ").split() if not re.search(r"\d", tok))
    return d.strip()


@dataclass
class RecurringGroup:
    key: str
    merchant: str            # normalized merchant text (merchant context!)
    category: str
    sensitive: str | None
    currency: str
    cadence: str
    txns: list[Txn] = field(default_factory=list)
    status: str = "active"
    price_change: dict | None = None
    single_occurrence: bool = False

    @property
    def amounts(self) -> list[Decimal]:
        return [t.amount for t in self.txns]


def find_recurring(txns: list[Txn], data_end: dt.date) -> list[RecurringGroup]:
    """Detect recurring charges among posted purchases and fees.

    Weekly-or-faster habits (groceries, coffee, fuel) are spending patterns,
    not recurring charges, so cadences start at biweekly. Cash and checks are
    excluded. A charge must appear at least twice: one charge in the data
    window cannot show that it repeats, even if its description says annual.
    """
    groups: dict[tuple, list[Txn]] = defaultdict(list)
    for t in txns:
        if t.posted and t.kind in ("expense", "fee") and t.category not in NOT_RECURRING_CATEGORIES:
            groups[(merchant_key(t.src.description), t.currency)].append(t)

    found: list[RecurringGroup] = []
    for (key, cur), g in sorted(groups.items()):
        g.sort(key=lambda t: t.src.timestamp)
        first = g[0]
        cadence = None
        if len(g) >= 2:
            intervals = [(b.date - a.date).days for a, b in zip(g, g[1:])]
            med = statistics.median(intervals)
            for name, lo, hi, tol, _ in CADENCES:
                if lo <= med <= hi and all(abs(i - med) <= tol for i in intervals):
                    cadence = name
                    break
            if cadence:
                amts = [t.amount for t in g]
                stable = max(amts) <= min(amts) * Decimal("1.5")
                if not stable and first.category != "utilities":
                    cadence = None
        if not cadence:
            continue
        rg = RecurringGroup(key=key, merchant=key, category=first.category, sensitive=first.sensitive,
                            currency=cur, cadence=cadence, txns=g, single_occurrence=len(g) == 1)
        grace = next(c[4] for c in CADENCES if c[0] == cadence)
        if g[-1].date + dt.timedelta(days=CADENCE_DAYS[cadence] + grace) < data_end:
            rg.status = "ended"
        # Price change: a single step from one stable amount to another.
        amts = rg.amounts
        if len(set(amts)) == 2 and first.category != "utilities":
            change_at = next(i for i, a in enumerate(amts) if a != amts[0])
            if all(a == amts[-1] for a in amts[change_at:]):
                rg.price_change = {"from": amts[0], "to": amts[-1], "effective_month": g[change_at].month}
        for t in g:
            t.recurring_group = key
        found.append(rg)
    return found
