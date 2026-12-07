"""What the scripted test client does with raw bank rows (baseline case only).

When the agent receives raw FDX records, it has to compute the answer itself.
The scripted test client is given the same documented calculation rules the gateway
uses (``gateway_mcp.derive`` and ``gateway_mcp.calc``), applied on the agent's
side. So the baseline's correctness reflects what was disclosed, not a weaker
or stronger algorithm. A real LLM agent would compute with its own, less
predictable reasoning; this harness does not measure that.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from gateway_mcp.derive import Txn, enrich, find_recurring
from gateway_mcp.source import SourceAccount, SourceTxn, _dec


def accounts_from_list(body: dict) -> list[SourceAccount]:
    return [SourceAccount(a["accountId"], a["accountCategory"], a["accountType"],
                          a["currency"]["currencyCode"], a.get("accountNumberDisplay", ""))
            for a in body.get("accounts", [])]


def txns_from_rows(rows: list[tuple[str, dict]], accounts: list[SourceAccount]) -> list[Txn]:
    """``rows`` holds (account id the agent asked for, FDX transaction record)."""
    cur = {a.account_id: a.currency for a in accounts}
    src = [SourceTxn(
        txn_id=t["transactionId"], account_id=acct, timestamp=t["transactionTimestamp"],
        posted=t.get("postedTimestamp"), description=t.get("description", ""), direction=t["debitCreditMemo"],
        status=t["status"], amount=_dec(t["amount"]), currency=cur[acct],
        reference_id=t.get("referenceTransactionId"), foreign_amount=_dec(t.get("foreignAmount")),
        foreign_currency=t.get("foreignCurrency"), card_display=t.get("cardNumberDisplay"),
        check_number=t.get("checkNumber")) for acct, t in rows]
    return enrich(src, accounts)


def recurring(txns: list[Txn]):
    data_end = max((t.date for t in txns), default=dt.date(2026, 11, 28))
    return find_recurring(txns, data_end)


def money(d: Decimal) -> str:
    return str(d.quantize(Decimal("0.01")))
