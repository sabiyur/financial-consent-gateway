"""Read-only access to the Sandbox Bank fixture (FICTIONAL data).

The store turns fixture records into FDX 6.x-shaped response bodies. It never
reads ``fixture/ground_truth.json``; evaluation labels are not bank data.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DEFAULT_FIXTURE = Path(__file__).resolve().parent.parent / "fixture" / "sandbox_bank.json"

SUMMARY_FIELDS = (
    "accountCategory", "accountId", "accountNumberDisplay", "productName", "productId",
    "nickname", "status", "currency", "accountType",
)
DEPOSIT_DETAIL_FIELDS = ("balanceAsOf", "currentBalance", "availableBalance")
LOC_DETAIL_FIELDS = (
    "balanceAsOf", "currentBalance", "creditLine", "availableCredit",
    "minimumPaymentAmount", "nextPaymentDate", "lastPaymentAmount", "lastPaymentDate",
)
MONEY_FIELDS = {
    "currentBalance", "availableBalance", "creditLine", "availableCredit",
    "minimumPaymentAmount", "lastPaymentAmount", "amount", "foreignAmount",
}


def _num(d: dict) -> dict:
    """Fixture stores money as exact decimal strings; FDX sends JSON numbers."""
    return {k: (float(v) if k in MONEY_FIELDS and v is not None else v) for k, v in d.items()}


class BankStore:
    def __init__(self, data: dict):
        self.data = data
        self.customer = data["customer"]
        self._accounts = {a["accountId"]: a for a in data["accounts"]}
        self._txns: dict[str, list[dict]] = {aid: [] for aid in self._accounts}
        for t in data["transactions"]:
            self._txns[t["accountId"]].append(t)
        for rows in self._txns.values():  # newest first, stable by id
            rows.sort(key=lambda t: (t["transactionTimestamp"], t["transactionId"]), reverse=True)

    # -- customers ----------------------------------------------------------
    def current_customer(self) -> dict:
        c = dict(self.customer)
        c["accounts"] = [{"accountId": aid, "relationship": "PRIMARY"} for aid in self._accounts]
        return c

    # -- accounts -----------------------------------------------------------
    def has_account(self, account_id: str) -> bool:
        return account_id in self._accounts

    def account_category(self, account_id: str) -> str:
        return self._accounts[account_id]["accountCategory"]

    def list_accounts(self) -> list[dict]:
        return [{k: a[k] for k in SUMMARY_FIELDS} for a in self._accounts.values()]

    def account_detail(self, account_id: str) -> dict:
        a = self._accounts[account_id]
        extra = DEPOSIT_DETAIL_FIELDS if a["accountCategory"] == "DEPOSIT_ACCOUNT" else LOC_DETAIL_FIELDS
        return _num({k: a[k] for k in SUMMARY_FIELDS + extra if k in a})

    def contact(self, account_id: str) -> dict:
        c = self.customer
        return {
            "holders": [{"type": "CONSUMER", "name": c["name"], "relationship": "PRIMARY"}],
            "emails": list(c["email"]),
            "addresses": c["addresses"],
            "telephones": c["telephones"],
        }

    def payment_networks(self, account_id: str) -> list[dict]:
        return list(self._accounts[account_id]["paymentNetworks"])

    # -- transactions -------------------------------------------------------
    def transactions(self, account_id: str, start: str | None, end: str | None) -> list[dict]:
        out = []
        for t in self._txns[account_id]:
            day = t["transactionTimestamp"][:10]
            if (start and day < start) or (end and day > end):
                continue
            out.append(_num({k: v for k, v in t.items() if k != "accountId"}))
        return out


@lru_cache(maxsize=32)
def load_store(path: str | None = None) -> BankStore:
    p = Path(path) if path else DEFAULT_FIXTURE
    return BankStore(json.loads(p.read_text()))
