"""Source connector for Sandbox Bank (FICTIONAL data).

The connector holds the gateway's own bank credential. It never receives or
forwards the agent's credential (no token passthrough), and nothing it returns
goes to an agent without passing through the gateway's processing and output
check.

Records are normalized into :class:`SourceTxn` with exact ``Decimal`` amounts.
"""

from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass, field
from decimal import Decimal

import httpx

DEFAULT_BANK_URL = "http://127.0.0.1:8100"
DEFAULT_BANK_TOKEN = "sandbox-demo-token"
API_PREFIX = "/fdx/v6"
PAGE_LIMIT = 500

# Sandbox Bank keeps six months of history. A real connector would read this
# from the provider's documentation or metadata; the bank API does not serve it.
SANDBOX_HISTORY_START = dt.date(2026, 6, 1)


class SourceError(Exception):
    """Upstream failure. The message is internal and never released verbatim."""


@dataclass(frozen=True)
class SourceAccount:
    account_id: str
    category: str            # DEPOSIT_ACCOUNT | LOC_ACCOUNT
    account_type: str        # CHECKING | SAVINGS | CREDITCARD
    currency: str
    masked_number: str       # e.g. xxxx6789
    balance_as_of: str | None = None
    balances: dict = field(default_factory=dict)  # name -> Decimal


@dataclass(frozen=True)
class SourceTxn:
    txn_id: str
    account_id: str
    timestamp: str           # transactionTimestamp (ISO)
    posted: str | None
    description: str
    direction: str           # DEBIT | CREDIT
    status: str              # POSTED | PENDING | AUTHORIZATION
    amount: Decimal          # always positive (FDX convention)
    currency: str            # the account's currency
    reference_id: str | None = None
    foreign_amount: Decimal | None = None
    foreign_currency: str | None = None
    card_display: str | None = None
    check_number: str | None = None

    @property
    def date(self) -> dt.date:
        return dt.date.fromisoformat(self.timestamp[:10])

    @property
    def month(self) -> str:
        return self.timestamp[:7]

    @property
    def signed(self) -> Decimal:
        return self.amount if self.direction == "CREDIT" else -self.amount


def _dec(v) -> Decimal | None:
    if v is None:
        return None
    return Decimal(str(v)).quantize(Decimal("0.01"))


class SandboxBankConnector:
    """Reads Sandbox Bank's FDX endpoints with the gateway's own credential."""

    history_start = SANDBOX_HISTORY_START

    def __init__(self, base_url: str | None = None, token: str | None = None,
                 client: httpx.Client | None = None, timeout: float = 10.0):
        """``client`` lets tests pass an in-process client (e.g. Starlette's
        TestClient for the Sandbox Bank app); the bearer header is still set here."""
        self.base_url = base_url or os.environ.get("SANDBOX_BANK_URL", DEFAULT_BANK_URL)
        self._token = token or os.environ.get("SANDBOX_BANK_TOKEN", DEFAULT_BANK_TOKEN)
        self._client = client or httpx.Client(base_url=self.base_url, timeout=timeout)
        self._client.headers["Authorization"] = f"Bearer {self._token}"
        self.calls = 0  # upstream HTTP calls, for measurement

    def close(self) -> None:
        self._client.close()

    def _get(self, path: str, **params) -> dict:
        self.calls += 1
        try:
            r = self._client.get(f"{API_PREFIX}{path}", params={k: v for k, v in params.items() if v is not None})
        except httpx.HTTPError as exc:
            raise SourceError(f"transport error on {path}: {exc}") from exc
        if r.status_code != 200:
            raise SourceError(f"{path} returned HTTP {r.status_code}")
        return r.json()

    def _paged(self, path: str, key: str, **params) -> list[dict]:
        out, offset = [], None
        while True:
            body = self._get(path, offset=offset, limit=PAGE_LIMIT, **params)
            out.extend(body.get(key, []))
            offset = body.get("page", {}).get("nextOffset")
            if not offset:
                return out

    def list_accounts(self) -> list[SourceAccount]:
        return [SourceAccount(a["accountId"], a["accountCategory"], a["accountType"],
                              a["currency"]["currencyCode"], a.get("accountNumberDisplay", ""))
                for a in self._paged("/accounts", "accounts")]

    def account_detail(self, account_id: str) -> SourceAccount:
        a = self._get(f"/accounts/{account_id}")
        names = ("currentBalance", "availableBalance", "creditLine", "availableCredit",
                 "minimumPaymentAmount", "lastPaymentAmount")
        balances = {n: _dec(a[n]) for n in names if a.get(n) is not None}
        return SourceAccount(a["accountId"], a["accountCategory"], a["accountType"],
                             a["currency"]["currencyCode"], a.get("accountNumberDisplay", ""),
                             a.get("balanceAsOf"), balances)

    def payment_networks(self, account_id: str) -> list[dict]:
        """Full account and routing numbers (FDX payment-networks). Read only by
        get_account_numbers, for fields a consent releases explicitly."""
        return self._paged(f"/accounts/{account_id}/payment-networks", "paymentNetworks")

    def transactions(self, account: SourceAccount, start: dt.date, end_inclusive: dt.date) -> list[SourceTxn]:
        rows = self._paged(f"/accounts/{account.account_id}/transactions", "transactions",
                           startTime=start.isoformat(), endTime=end_inclusive.isoformat())
        return [SourceTxn(
            txn_id=t["transactionId"], account_id=account.account_id,
            timestamp=t["transactionTimestamp"], posted=t.get("postedTimestamp"),
            description=t.get("description", ""), direction=t["debitCreditMemo"],
            status=t["status"], amount=_dec(t["amount"]), currency=account.currency,
            reference_id=t.get("referenceTransactionId"),
            foreign_amount=_dec(t.get("foreignAmount")), foreign_currency=t.get("foreignCurrency"),
            card_display=t.get("cardNumberDisplay"), check_number=t.get("checkNumber"),
        ) for t in rows]
