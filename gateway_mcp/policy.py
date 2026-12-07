"""Disclosure levels, purposes, operations, and output schemas.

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
# get_account_numbers, and only under an L1 ceiling (or an MFA approval).
SERVED_CATEGORIES = {"balances", "transactions", "income", "account_details"}
NON_OVERRIDABLE = (
    "identity fields (name, address, contact details, date of birth, tax ID)",
    "full card numbers",
    "financial actions (payments, transfers)",
)
# Account identifiers (paper section 6: identity and account identifiers are
# separate from balances and transactions). They count as sensitive data.
ACCOUNT_NUMBER_FIELDS = ("account_number", "routing_number")

# Sensitive data follows the consent's level ceiling; there is no separate
# switch. Each level releases sensitive data only in the form that level has:
#   L1  everything, including full account and routing numbers (account_details
#       category) and the original records of sensitive transactions
#   L2  sensitive merchant names, with account numbers masked
#   L3/L4  sensitive categories under their own names (medical, mental_health,
#       legal) instead of other_services, with no merchants
#   L5  no sensitive breakdown: sensitive spending stays inside the totals
# A ceiling above these needs an approval with MFA, as for any extra detail.
SENSITIVE_RELEASE_CEILING = 4   # ceilings L1-L4 release sensitive categories
ACCOUNT_NUMBERS_CEILING = 1     # only an L1 ceiling releases full account numbers


def sensitive_released(restriction_level: int, choices) -> set[str]:
    """Sensitive categories a consent with this ceiling releases."""
    return set(choices) if restriction_level <= SENSITIVE_RELEASE_CEILING else set()


def account_number_fields_released(restriction_level: int) -> list[str]:
    return list(ACCOUNT_NUMBER_FIELDS) if restriction_level <= ACCOUNT_NUMBERS_CEILING else []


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
              "Recurring charge groups with cadence, typical and latest amount, monthly amount, the month the "
              "next charge is expected, status, and price changes. "
              "L4 by default (category only); include_merchant=true is L2.",
              "merchant identity (unless L2 is permitted), transaction rows, and identifiers"),
    Operation("get_balance_summary", ("balances",), (5, 4, 3),
              "Balance totals per currency (L5), by account type (L4), or per consented account (L3).",
              "account numbers and identifiers"),
    Operation("get_account_numbers", ("account_details",), (1,),
              "Full account and routing numbers of consented deposit accounts, for setting up deposits or "
              "payments. Released under an L1 consent ceiling; otherwise approval with MFA.",
              "card numbers, identity fields, balances, and transactions"),
    Operation("get_permitted_transactions", ("transactions",), (3, 2, 1),
              "Transaction rows. L3: month, category, amount. L2: adds date and merchant with "
              "identifiers masked (sensitive merchants shown only if the consent ceiling is L2 or "
              "lower-numbered). L1: original fields of "
              "selected records (refs required).",
              "identity fields and full account numbers at every level"),
]}

# Purposes (paper section 3). A consent lists the purposes the user allows
# (for example budgeting and payments); each purpose permits a set of
# operations. The consent's data categories, accounts, window and level ceiling
# still apply to every operation.
PURPOSES: dict[str, dict] = {
    "budgeting": {
        "description": "Budgeting: where money goes, spending totals and categories, cash flow, subscriptions",
        "operations": ["compute_spending_total", "group_spending", "compute_cashflow", "find_recurring_charges",
                       "get_balance_summary"],
    },
    "personal_finance_management": {
        "description": "Personal finance management: balances and individual transactions, such as checking a "
                       "charge or a duplicate",
        "operations": ["get_balance_summary", "get_permitted_transactions", "compute_spending_total",
                       "group_spending", "compute_cashflow", "find_recurring_charges"],
    },
    "payments": {
        "description": "Payments: set up a deposit or payment and check funds for upcoming payments",
        "operations": ["get_account_numbers", "get_balance_summary", "find_recurring_charges", "compute_cashflow"],
    },
    "credit_assessment": {
        "description": "Credit assessment: income, recurring obligations, cash flow and balances",
        "operations": ["compute_cashflow", "find_recurring_charges", "get_balance_summary",
                       "compute_spending_total"],
    },
}


def purpose_operations(purposes) -> list[str]:
    """Operations allowed by any of the consent's purposes, in a stable order."""
    allowed = {op for p in purposes for op in PURPOSES[p]["operations"]}
    return [op for op in OPERATIONS if op in allowed]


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
# Small-group suppression protects consents that do not allow row-level data.
# Under a ceiling of L3 or more detailed, the agent may already see each row's
# category, so grouped totals are not merged.
SUPPRESSION_CEILING = 4


def min_group_size(restriction_level: int) -> int:
    return MIN_GROUP_SIZE if restriction_level >= SUPPRESSION_CEILING else 1
MAX_L1_RECORDS = 10         # L1 is "selected" records only

# MFA is required for approvals that reach merchant-level detail, sensitive
# categories, or an extra data category.
def approval_needs_mfa(level: int, sensitive: list[str], extra_categories: list[str],
                       fields: list[str] | None = None) -> bool:
    return level <= 2 or bool(sensitive) or bool(extra_categories) or bool(fields)


APPROVAL_PENDING_TTL = 600      # an unanswered request times out (seconds)
APPROVAL_GRANT_TTL = 900        # an approved exception is short-lived
