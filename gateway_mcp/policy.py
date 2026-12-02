"""Disclosure levels, task contracts, operations, and output schemas.

Levels follow the paper (section 5). L1 permits the most detail, L5 the least.
A grant's ``restriction_level`` is a ceiling on detail: an operation may run
at that level or any higher-numbered (less detailed) level. Each operation
produces one level per call, chosen by its arguments, and defaults to its
least detailed form.

Every output schema is an explicit allowlist that release.py enforces. The
level number alone never decides what leaves the gateway.
"""

from __future__ import annotations

from dataclasses import dataclass

LEVEL_NAMES = {
    1: "selected raw records",
    2: "identity-masked records",
    3: "categorized transactions",
    4: "grouped summaries",
    5: "task-specific answer",
}

DATA_CATEGORIES = ("identity", "account_details", "balances", "transactions", "income",
                   "assets", "debts", "documents")
# Categories this gateway can serve at all. Identity is never released by any
# operation here (non-overridable); assets/debts/documents have no source.
# account_details (full account and routing numbers) is served only by
# get_account_numbers, and only for fields the consent names explicitly.
SERVED_CATEGORIES = {"balances", "transactions", "income", "account_details"}
NON_OVERRIDABLE = (
    "identity fields (name, address, contact details, date of birth, tax ID)",
    "full card numbers",
    "financial actions (payments, transfers)",
)
# Field-level permissions for account identifiers (paper section 6: identity and
# account identifiers are separate from balances and transactions). A consent
# lists the ones it releases in ``account_number_fields``.
ACCOUNT_NUMBER_FIELDS = ("account_number", "routing_number")


@dataclass(frozen=True)
class Operation:
    name: str
    data_categories: tuple[str, ...]
    levels: tuple[int, ...]          # levels the operation can produce
    summary: str
    excludes: str


OPERATIONS: dict[str, Operation] = {op.name: op for op in [
    Operation("compute_spending_total", ("transactions",), (5,),
              "One spending total per currency for whole months in the consented window.",
              "merchant names, transaction rows, dates, and identifiers"),
    Operation("group_spending", ("transactions",), (4,),
              "Spending totals grouped by broad category and/or month. Small groups are merged.",
              "individual transactions, merchant names, and identifiers"),
    Operation("compute_cashflow", ("transactions", "income"), (5, 4),
              "Inflows, outflows, and net per currency, excluding internal transfers. "
              "group_by='none' is L5; group_by='month' is L4.",
              "payer and merchant names, transaction rows, and identifiers"),
    Operation("find_recurring_charges", ("transactions",), (4, 2),
              "Recurring charge groups with cadence, typical amount, status, and price changes. "
              "L4 by default (category only); include_merchant=true is L2.",
              "merchant identity (unless L2 is permitted), transaction rows, and identifiers"),
    Operation("get_balance_summary", ("balances",), (5, 4, 3),
              "Balance totals per currency (L5), by account type (L4), or per consented account (L3).",
              "account numbers and identifiers"),
    Operation("get_account_numbers", ("account_details",), (1,),
              "Full account and routing numbers of consented deposit accounts, for setting up deposits or "
              "payments. Only the fields the consent names explicitly; otherwise approval with MFA.",
              "card numbers, identity fields, balances, and transactions"),
    Operation("get_permitted_transactions", ("transactions",), (3, 2, 1),
              "Transaction rows. L3: month, category, amount. L2: adds date and merchant with "
              "identifiers masked and sensitive merchants withheld. L1: original fields of "
              "selected records (refs required).",
              "identity fields and full account numbers at every level"),
]}

# Task contracts (paper section 3): which operations a task may use.
TASKS: dict[str, dict] = {
    "monthly_spending_total": {
        "description": "How much did I spend?",
        "operations": ["compute_spending_total"],
    },
    "spending_breakdown": {
        "description": "Where is my money going?",
        "operations": ["compute_spending_total", "group_spending"],
    },
    "cashflow_review": {
        "description": "How has cash flow changed?",
        "operations": ["compute_cashflow", "compute_spending_total"],
    },
    "subscription_review": {
        "description": "Which subscriptions recur?",
        "operations": ["find_recurring_charges"],
    },
    "charge_investigation": {
        "description": "What is this particular charge?",
        "operations": ["get_permitted_transactions"],
    },
    "account_verification": {
        "description": "Share my account and routing numbers for a deposit or payment setup",
        "operations": ["get_account_numbers"],
    },
    "payment_coverage": {
        "description": "Can I cover next month's payments?",
        "operations": ["get_balance_summary", "compute_cashflow", "find_recurring_charges"],
    },
}

# Output schemas: (operation, level) -> schema name. Shapes live in release.py.
OUTPUT_SCHEMAS: dict[tuple[str, int], str] = {
    ("compute_spending_total", 5): "spending_total_v1",
    ("group_spending", 4): "category_summary_v1",
    ("compute_cashflow", 5): "cashflow_total_v1",
    ("compute_cashflow", 4): "cashflow_monthly_v1",
    ("find_recurring_charges", 4): "recurring_groups_v1",
    ("find_recurring_charges", 2): "recurring_groups_merchant_v1",
    ("get_balance_summary", 5): "balance_total_v1",
    ("get_balance_summary", 4): "balance_by_type_v1",
    ("get_balance_summary", 3): "balance_by_account_v1",
    ("get_account_numbers", 1): "account_numbers_v1",
    ("get_permitted_transactions", 3): "transactions_l3_v1",
    ("get_permitted_transactions", 2): "transactions_l2_v1",
    ("get_permitted_transactions", 1): "transactions_l1_v1",
}

# Inference control parameters (paper section 11).
MIN_GROUP_SIZE = 3          # a released figure must cover >= 3 transactions
MAX_L1_RECORDS = 10         # L1 is "selected" records only

# MFA is required for approvals that reach merchant-level detail, sensitive
# categories, or an extra data category.
def approval_needs_mfa(level: int, sensitive: list[str], extra_categories: list[str],
                       fields: list[str] | None = None) -> bool:
    return level <= 2 or bool(sensitive) or bool(extra_categories) or bool(fields)


APPROVAL_PENDING_TTL = 600      # an unanswered request times out (seconds)
APPROVAL_GRANT_TTL = 900        # an approved exception is short-lived
