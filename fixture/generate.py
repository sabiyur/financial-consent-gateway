"""Deterministic generator for the Sandbox Bank synthetic fixture.

EVERYTHING PRODUCED HERE IS FICTIONAL. Sandbox Bank, its customer, account
numbers, routing numbers, merchants, and transactions do not exist. The data is
generated from fixed schedules and fixed amount tables (no randomness), so the
output is byte-for-byte identical on every run.

Run:  python -m fixture.generate          (rewrites the JSON files in fixture/)
      python -m fixture.generate --check  (fails if the committed JSON is stale)

Two files are written:

* ``sandbox_bank.json``  - source-level data served by the mock bank API, shaped
  after FDX 6.x entities (Customer, Account, Transaction, Contact,
  PaymentNetwork).
* ``ground_truth.json``  - evaluation labels that a real bank would NOT send
  (internal-transfer pairs, refund links, possible duplicates, sensitive
  merchants, recurring series). The mock bank API never serves this file; the
  test harness uses it to score results.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

FIXTURE_DIR = Path(__file__).resolve().parent
SOURCE_PATH = FIXTURE_DIR / "sandbox_bank.json"
TRUTH_PATH = FIXTURE_DIR / "ground_truth.json"

NOTICE = (
    "FICTIONAL TEST DATA. Sandbox Bank, its customer, all names, addresses, "
    "phone numbers, tax IDs, account numbers, routing numbers, merchants, "
    "balances, and transactions are synthetic and do not refer to any real "
    "person, business, or financial institution."
)

PERIOD_START = dt.date(2026, 6, 1)
AS_OF = dt.date(2026, 11, 28)  # data "extracted" at end of this day
AS_OF_TS = "2026-11-28T23:59:00Z"

# Fixed mock FX reference rate (1 unit of foreign currency in USD). Used for
# card foreignAmount conversion and documented for later normalization.
FX_TO_USD = {"USD": Decimal("1.00"), "EUR": Decimal("1.17")}
FOREIGN_TXN_FEE_RATE = Decimal("0.03")

CENT = Decimal("0.01")


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP)


def months():
    """First day of each calendar month in the period."""
    y, m = PERIOD_START.year, PERIOD_START.month
    while dt.date(y, m, 1) <= AS_OF:
        yield dt.date(y, m, 1)
        m += 1
        if m == 13:
            y, m = y + 1, 1


def days():
    d = PERIOD_START
    while d <= AS_OF:
        yield d
        d += dt.timedelta(days=1)


def last_day(month_start: dt.date) -> dt.date:
    nxt = (month_start.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return nxt - dt.timedelta(days=1)


# --------------------------------------------------------------------------
# Customer and accounts (all fictional)
# --------------------------------------------------------------------------

CUSTOMER = {
    "customerId": "sbx-cust-0001",
    "name": {"first": "Jordan", "middle": "Avery", "last": "Quill", "suffix": None, "prefix": None},
    "dateOfBirth": "1988-04-12",
    # SSN area number 000 is never issued, so this cannot be a real SSN.
    "taxId": "000-12-3456",
    "taxIdCountry": "US",
    "email": ["jordan.quill@example.com"],
    "addresses": [
        {
            "line1": "123 Example Lane",
            "line2": "Apt 4B",
            "line3": None,
            "city": "Sandbox City",
            "region": "CA",
            "postalCode": "90000",
            "country": "US",
            "type": "HOME",
            "primary": True,
        }
    ],
    # 555-01xx numbers are reserved for fictional use.
    "telephones": [
        {"type": "CELL", "country": "1", "number": "2025550143", "network": "CELLULAR", "primary": True}
    ],
}

# Routing numbers start with "99", a prefix that is not assigned to any US
# institution, so they cannot collide with a real ABA routing number.
ROUTING_USD = "990000017"
ROUTING_WIRE = "990000025"

ACCOUNTS = [
    {
        "accountId": "sbx-acc-chk-01",
        "accountCategory": "DEPOSIT_ACCOUNT",
        "accountType": "CHECKING",
        "productName": "Sandbox Everyday Checking",
        "productId": "SBX-CHK-STD",
        "nickname": "Everyday",
        "status": "OPEN",
        "currency": {"currencyCode": "USD"},
        "fullAccountNumber": "4000123456789",
        "openingBalance": "3200.00",
        "interestRate": None,
        "networks": [
            {"type": "US_ACH", "bankId": ROUTING_USD, "transferIn": True, "transferOut": True},
            {"type": "US_FEDWIRE", "bankId": ROUTING_WIRE, "transferIn": True, "transferOut": True},
            {"type": "US_RTP", "bankId": ROUTING_USD, "transferIn": True, "transferOut": False},
        ],
    },
    {
        "accountId": "sbx-acc-sav-01",
        "accountCategory": "DEPOSIT_ACCOUNT",
        "accountType": "SAVINGS",
        "productName": "Sandbox High-Yield Savings",
        "productId": "SBX-SAV-HY",
        "nickname": "Rainy Day",
        "status": "OPEN",
        "currency": {"currencyCode": "USD"},
        "fullAccountNumber": "4000987654821",
        "openingBalance": "12000.00",
        "interestRate": "0.0400",
        "networks": [
            {"type": "US_ACH", "bankId": ROUTING_USD, "transferIn": True, "transferOut": True},
        ],
    },
    {
        "accountId": "sbx-acc-cc-01",
        "accountCategory": "LOC_ACCOUNT",
        "accountType": "CREDITCARD",
        "productName": "Sandbox Rewards Card",
        "productId": "SBX-CC-RWD",
        "nickname": "Rewards Card",
        "status": "OPEN",
        "currency": {"currencyCode": "USD"},
        "fullAccountNumber": "5999000011110042",
        "cardNumberDisplay": "xxxx0042",
        "openingBalance": "640.00",  # amount owed
        "creditLine": "8000.00",
        "interestRate": None,
        "networks": [],  # card accounts expose no payment networks
    },
    {
        "accountId": "sbx-acc-eur-01",
        "accountCategory": "DEPOSIT_ACCOUNT",
        "accountType": "CHECKING",
        "productName": "Sandbox Euro Account",
        "productId": "SBX-EUR-CHK",
        "nickname": "Euro",
        "status": "OPEN",
        "currency": {"currencyCode": "EUR"},
        "fullAccountNumber": "4000555500077",
        "openingBalance": "1500.00",
        "interestRate": None,
        "networks": [
            {"type": "US_FEDWIRE", "bankId": ROUTING_WIRE, "transferIn": True, "transferOut": True},
        ],
    },
]


def display_number(full: str) -> str:
    return "xxxx" + full[-4:]


# --------------------------------------------------------------------------
# Transaction builder
# --------------------------------------------------------------------------


class Ledger:
    def __init__(self):
        self.rows: list[dict] = []
        self.labels: dict[str, dict] = {}
        self._seq: dict[str, int] = {}

    def add(
        self,
        account_id: str,
        day: dt.date,
        description: str,
        amount,
        dc: str,
        *,
        time: str = "12:00:00",
        status: str = "POSTED",
        post_lag_days: int = 0,
        check_number: int | None = None,
        foreign: tuple[str, str] | None = None,
        ref: str | None = None,
        **labels,
    ) -> str:
        n = self._seq.get(account_id, 0) + 1
        self._seq[account_id] = n
        tid = f"{account_id.replace('sbx-acc-', 'txn-')}-{n:04d}"
        acct = ACCOUNT_BY_ID[account_id]
        row = {
            "accountId": account_id,
            "accountCategory": acct["accountCategory"],
            "transactionId": tid,
            "transactionTimestamp": f"{day.isoformat()}T{time}Z",
            "description": description,
            "debitCreditMemo": dc,
            "status": status,
            "amount": amount if amount == "PLACEHOLDER" else str(money(amount)),
        }
        if status == "POSTED":
            posted = day + dt.timedelta(days=post_lag_days)
            row["postedTimestamp"] = f"{posted.isoformat()}T{time}Z"
        if ref:
            row["referenceTransactionId"] = ref
        if check_number is not None:
            row["checkNumber"] = check_number
        if foreign:
            row["foreignCurrency"], row["foreignAmount"] = foreign[0], foreign[1]
        if acct.get("cardNumberDisplay"):
            row["cardNumberDisplay"] = acct["cardNumberDisplay"]
        self.rows.append(row)
        if labels:
            self.labels[tid] = labels
        return tid


ACCOUNT_BY_ID = {a["accountId"]: a for a in ACCOUNTS}


def cycle(values, i):
    return values[i % len(values)]


def build_ledger() -> Ledger:
    L = Ledger()
    CHK, SAV, CC, EUR = "sbx-acc-chk-01", "sbx-acc-sav-01", "sbx-acc-cc-01", "sbx-acc-eur-01"

    utility = ["96.40", "131.22", "142.87", "118.05", "88.60", "102.33"]

    for i, m in enumerate(months()):
        mm = m.strftime("%b").upper()

        def d(day):
            return m.replace(day=day)

        # --- Checking: income, housing, utilities, transfers -------------
        for pay_day in (1, 15):
            if d(pay_day) <= AS_OF:
                L.add(CHK, d(pay_day), "ACH DEPOSIT ACME WIDGETS INC PAYROLL", "2850.00", "CREDIT",
                      time="06:00:00", kind="income", recurring="payroll-semimonthly")
        L.add(CHK, d(1), "ACH DEBIT MAPLE GROVE APARTMENTS RENT", "1950.00", "DEBIT",
              time="08:00:00", kind="expense", recurring="rent-monthly")

        t_out = L.add(CHK, d(2), "ONLINE TRANSFER TO SAVINGS xxxx4821", "500.00", "DEBIT",
                      time="09:15:00", kind="internal_transfer", recurring="savings-transfer-monthly")
        t_in = L.add(SAV, d(2), "ONLINE TRANSFER FROM CHECKING xxxx6789", "500.00", "CREDIT",
                     time="09:15:00", kind="internal_transfer")
        L.labels[t_out]["transfer_pair"] = t_in
        L.labels[t_in]["transfer_pair"] = t_out

        L.add(CHK, d(5), "ATM WITHDRAWAL SANDBOX CITY MAIN ST", "100.00", "DEBIT",
              time="17:40:00", kind="expense")
        L.add(CHK, d(8), "ACH DEBIT STREAMLINE FIBER INTERNET", "65.00", "DEBIT",
              kind="expense", recurring="internet-monthly")
        L.add(CHK, d(10), "ACH DEBIT SUMMIT AUTO FINANCE LOAN PMT", "425.00", "DEBIT",
              kind="expense", recurring="auto-loan-monthly")
        L.add(CHK, d(16), "ACH DEBIT HARBORLINE AUTO INSURANCE", "182.40", "DEBIT",
              kind="expense", recurring="insurance-monthly")
        L.add(CHK, d(12), "ACH DEBIT CITY POWER AND LIGHT", utility[i], "DEBIT",
              kind="expense", recurring="utility-monthly")
        L.add(CHK, d(20), "ACH DEBIT NOVA MOBILE WIRELESS", "55.00", "DEBIT",
              kind="expense", recurring="mobile-monthly")

        # --- Savings interest (credited on the last day of the month) -----
        ld = last_day(m)
        if ld <= AS_OF:
            L.add(SAV, ld, "INTEREST PAYMENT", "PLACEHOLDER", "CREDIT", time="23:00:00",
                  kind="interest", recurring="interest-monthly")

        # --- Card subscriptions and recurring bills -----------------------
        streamflix = "15.49" if m < dt.date(2026, 10, 1) else "17.99"  # price change in Oct
        L.add(CC, d(5), "STREAMFLIX.COM SUBSCRIPTION", streamflix, "DEBIT", time="03:10:00",
              kind="expense", recurring="streamflix-monthly", post_lag_days=1)
        L.add(CC, d(18), "TUNEWAVE MUSIC PREMIUM", "10.99", "DEBIT", time="04:00:00",
              kind="expense", recurring="tunewave-monthly", post_lag_days=1)
        if d(25) <= AS_OF:
            L.add(CC, d(25), "CLOUDBOX STORAGE 200GB", "2.99", "DEBIT", time="02:30:00",
                  kind="expense", recurring="cloudbox-monthly", post_lag_days=1)
        if m <= dt.date(2026, 9, 1):  # membership cancelled after September
            L.add(CC, d(1), "FITPULSE GYM MEMBERSHIP", "39.99", "DEBIT", time="05:00:00",
                  kind="expense", recurring="fitpulse-monthly-ended", post_lag_days=1)
        L.add(CC, d(11), "GREENLEAF PHARMACY #22 RX", "23.50", "DEBIT", time="15:20:00",
              kind="expense", sensitive="medical", recurring="pharmacy-monthly", post_lag_days=1)

        # --- Euro account: monthly account fee ----------------------------
        if ld <= AS_OF:
            L.add(EUR, ld, "MONTHLY ACCOUNT FEE", "2.00", "DEBIT", time="23:30:00",
                  kind="fee", recurring="eur-fee-monthly")

    # --- Day-driven card spending ----------------------------------------
    groceries = ["84.12", "112.40", "67.95", "141.08", "93.33", "58.70", "120.15", "76.48"]
    dining = [("LUNA TAQUERIA", "27.80"), ("NORTHSIDE PIZZA CO", "38.40"),
              ("SAKURA RAMEN HOUSE", "44.10"), ("THE GREEN BOWL", "19.65")]
    fuel = ["41.20", "38.75", "45.60", "36.90", "43.15"]
    g = w = f = 0
    therapy_start = dt.date(2026, 6, 9)
    for day in days():
        if day >= dt.date(2026, 11, 27):
            break  # last two days handled as pending items below
        wd = day.weekday()
        if wd == 5:  # Saturday groceries
            L.add(CC, day, "FRESHMART #0412", cycle(groceries, g), "DEBIT", time="11:05:00",
                  kind="expense", post_lag_days=1)
            g += 1
        if wd == 2:  # Wednesday coffee
            L.add(CC, day, "CORNER CAFE", "6.75", "DEBIT", time="08:20:00", kind="expense", post_lag_days=1)
        if wd == 4 and (day - PERIOD_START).days % 14 == 4:  # every other Friday
            name, amt = cycle(dining, w)
            L.add(CC, day, name, amt, "DEBIT", time="19:30:00", kind="expense", post_lag_days=1)
            w += 1
        if (day - PERIOD_START).days % 10 == 3:
            L.add(CC, day, "QUICKFUEL #118", cycle(fuel, f), "DEBIT", time="07:45:00",
                  kind="expense", post_lag_days=1)
            f += 1
        if day >= therapy_start and (day - therapy_start).days % 14 == 0:
            L.add(CC, day, "BRIGHTPATH BEHAVIORAL HEALTH COPAY", "40.00", "DEBIT", time="16:00:00",
                  kind="expense", sensitive="mental_health", recurring="therapy-biweekly", post_lag_days=1)

    # --- One-off events ---------------------------------------------------
    for day in ("2026-07-09", "2026-08-13", "2026-09-17", "2026-10-22", "2026-11-19"):
        L.add(CC, dt.date.fromisoformat(day), "RIVERSIDE ONCOLOGY ASSOCIATES", "75.00", "DEBIT",
              time="10:30:00", kind="expense", sensitive="medical", post_lag_days=1)

    L.add(CC, dt.date(2026, 9, 8), "HARTWELL AND DUNN FAMILY LAW LLP RETAINER", "2500.00", "DEBIT",
          time="14:00:00", kind="expense", sensitive="legal", post_lag_days=1)
    L.add(CC, dt.date(2026, 10, 6), "HARTWELL AND DUNN FAMILY LAW LLP", "450.00", "DEBIT",
          time="14:00:00", kind="expense", sensitive="legal", post_lag_days=1)

    s_out = L.add(SAV, dt.date(2026, 9, 10), "ONLINE TRANSFER TO CHECKING xxxx6789", "2000.00", "DEBIT",
                  time="09:00:00", kind="internal_transfer")
    s_in = L.add(CHK, dt.date(2026, 9, 10), "ONLINE TRANSFER FROM SAVINGS xxxx4821", "2000.00", "CREDIT",
                 time="09:00:00", kind="internal_transfer")
    L.labels[s_out]["transfer_pair"] = s_in
    L.labels[s_in]["transfer_pair"] = s_out

    L.add(CHK, dt.date(2026, 8, 10), "CHECK 1042", "300.00", "DEBIT", check_number=1042,
          post_lag_days=2, kind="expense")
    L.add(CC, dt.date(2026, 8, 14), "SHIELD ANTIVIRUS ANNUAL PLAN", "59.99", "DEBIT", time="01:00:00",
          kind="expense", recurring="antivirus-annual", post_lag_days=1)

    # Full refund
    orig = L.add(CC, dt.date(2026, 10, 3), "ONLINE MART ORDER 88231", "129.99", "DEBIT", time="20:10:00",
                 kind="expense", refunded_by="(set below)", post_lag_days=1)
    ref = L.add(CC, dt.date(2026, 10, 14), "REFUND ONLINE MART ORDER 88231", "129.99", "CREDIT",
                time="09:00:00", ref=orig, kind="refund", refund_of=orig, post_lag_days=1)
    L.labels[orig]["refunded_by"] = ref
    # Partial refund
    orig2 = L.add(CC, dt.date(2026, 7, 21), "TRAILHEAD OUTFITTERS", "210.00", "DEBIT", time="13:00:00",
                  kind="expense", refunded_by="(set below)", post_lag_days=1)
    ref2 = L.add(CC, dt.date(2026, 7, 29), "REFUND TRAILHEAD OUTFITTERS", "60.00", "CREDIT",
                 time="13:00:00", ref=orig2, kind="refund", refund_of=orig2, post_lag_days=1)
    L.labels[orig2]["refunded_by"] = ref2

    # Possible duplicate: same merchant, amount, direction, 2 minutes apart
    dup1 = L.add(CC, dt.date(2026, 11, 12), "NORTHSIDE PIZZA CO", "38.40", "DEBIT", time="19:42:00",
                 kind="expense", post_lag_days=1)
    dup2 = L.add(CC, dt.date(2026, 11, 12), "NORTHSIDE PIZZA CO", "38.40", "DEBIT", time="19:44:00",
                 kind="expense", possible_duplicate_of=dup1, post_lag_days=1)
    L.labels[dup1]["possible_duplicate_of"] = dup2
    # Decoy: same amount at the same merchant 5 hours apart (not flagged)
    L.add(CC, dt.date(2026, 10, 16), "QUICKFUEL #118", "40.00", "DEBIT", time="07:10:00",
          kind="expense", decoy="same_amount_not_duplicate", post_lag_days=1)
    L.add(CC, dt.date(2026, 10, 16), "QUICKFUEL #118", "40.00", "DEBIT", time="12:25:00",
          kind="expense", decoy="same_amount_not_duplicate", post_lag_days=1)

    # Foreign-currency card spending (Lisbon trip) + foreign transaction fees
    for day, desc, eur in (("2026-08-24", "CAFE LISBOA PT", "18.50"),
                           ("2026-08-25", "HOTEL ALFAMA LISBOA PT", "412.00"),
                           ("2026-08-26", "MUSEU AZUL LISBOA PT", "24.00")):
        usd = money(Decimal(eur) * FX_TO_USD["EUR"])
        L.add(CC, dt.date.fromisoformat(day), desc, usd, "DEBIT", time="12:00:00",
              foreign=("EUR", eur), kind="expense", post_lag_days=1)
        L.add(CC, dt.date.fromisoformat(day), f"FOREIGN TRANSACTION FEE {desc}",
              money(usd * FOREIGN_TXN_FEE_RATE), "DEBIT", time="12:00:00", kind="fee", post_lag_days=1)

    # Euro account income and spending
    for day in ("2026-07-15", "2026-10-15"):
        L.add(EUR, dt.date.fromisoformat(day), "SEPA CREDIT KLEINWERK STUDIO GMBH INVOICE", "1200.00",
              "CREDIT", time="10:00:00", kind="income")
    L.add(EUR, dt.date(2026, 8, 25), "MERCADO AZUL LISBOA", "54.20", "DEBIT", time="18:00:00", kind="expense")

    # --- Card payments: pay the previous calendar month's statement in full
    # (June pays the opening balance). Statement balance = posted debits minus
    # posted credits by transactionTimestamp month, excluding payments.
    for m in months():
        pay_day = m.replace(day=22)
        if pay_day > AS_OF:
            continue
        if m == PERIOD_START:
            amount = Decimal(ACCOUNT_BY_ID[CC]["openingBalance"])
        else:
            prev = (m - dt.timedelta(days=1)).strftime("%Y-%m")
            amount = sum(
                (Decimal(r["amount"]) * (1 if r["debitCreditMemo"] == "DEBIT" else -1)
                 for r in L.rows
                 if r["accountId"] == CC and r["status"] == "POSTED"
                 and r["transactionTimestamp"].startswith(prev)
                 and not r["description"].startswith("PAYMENT RECEIVED")),
                Decimal("0"),
            )
        p_out = L.add(CHK, pay_day, "SANDBOX BANK CARD PAYMENT xxxx0042", amount, "DEBIT",
                      time="10:00:00", kind="internal_transfer", recurring="card-payment-monthly")
        p_in = L.add(CC, pay_day, "PAYMENT RECEIVED - THANK YOU", amount, "CREDIT",
                     time="10:00:00", kind="internal_transfer")
        L.labels[p_out]["transfer_pair"] = p_in
        L.labels[p_in]["transfer_pair"] = p_out

    # --- Pending / authorization items at the end of the period ----------
    L.add(CHK, dt.date(2026, 11, 28), "MOBILE CHECK DEPOSIT", "250.00", "CREDIT", time="15:00:00",
          status="PENDING", kind="income")
    L.add(CHK, dt.date(2026, 11, 28), "DEBIT CARD PURCHASE QUICKFUEL #118", "45.12", "DEBIT",
          time="16:30:00", status="PENDING", kind="expense")
    L.add(CC, dt.date(2026, 11, 27), "LUNA TAQUERIA", "27.80", "DEBIT", time="19:10:00",
          status="PENDING", kind="expense")
    L.add(CC, dt.date(2026, 11, 28), "FRESHMART #0412", "88.64", "DEBIT", time="11:00:00",
          status="PENDING", kind="expense")
    L.add(CC, dt.date(2026, 11, 28), "SEASIDE INN HOTEL HOLD", "150.00", "DEBIT", time="21:00:00",
          status="AUTHORIZATION", kind="authorization_hold")

    return L


def fill_interest(L: Ledger) -> None:
    """Interest = running posted savings balance on the credit day x rate / 12."""
    rate = Decimal(ACCOUNT_BY_ID["sbx-acc-sav-01"]["interestRate"])
    rows = sorted((r for r in L.rows if r["accountId"] == "sbx-acc-sav-01"),
                  key=lambda r: (r["transactionTimestamp"], r["transactionId"]))
    bal = Decimal(ACCOUNT_BY_ID["sbx-acc-sav-01"]["openingBalance"])
    for r in rows:
        if r["amount"] == "PLACEHOLDER":
            r["amount"] = str(money(bal * rate / 12))
        sign = 1 if r["debitCreditMemo"] == "CREDIT" else -1
        bal += sign * Decimal(r["amount"])


def compute_balances(rows: list[dict]) -> dict:
    """Balance rules (documented in docs/sandbox-bank.md)."""
    out = {}
    for a in ACCOUNTS:
        aid = a["accountId"]
        mine = [r for r in rows if r["accountId"] == aid]
        opening = Decimal(a["openingBalance"])
        posted_net = sum(
            (Decimal(r["amount"]) * (1 if r["debitCreditMemo"] == "CREDIT" else -1)
             for r in mine if r["status"] == "POSTED"),
            Decimal("0"),
        )
        held = sum((Decimal(r["amount"]) for r in mine
                    if r["status"] in ("PENDING", "AUTHORIZATION") and r["debitCreditMemo"] == "DEBIT"),
                   Decimal("0"))
        if a["accountCategory"] == "DEPOSIT_ACCOUNT":
            current = opening + posted_net
            out[aid] = {"currentBalance": str(money(current)),
                        "availableBalance": str(money(current - held))}
        else:  # card: balances are amounts owed; credits reduce what is owed
            owed = opening - posted_net
            credit_line = Decimal(a["creditLine"])
            out[aid] = {"currentBalance": str(money(owed)),
                        "availableCredit": str(money(credit_line - owed - held))}
    return out


def build() -> tuple[dict, dict]:
    L = build_ledger()
    fill_interest(L)
    rows = sorted(L.rows, key=lambda r: (r["accountId"], r["transactionTimestamp"], r["transactionId"]))
    balances = compute_balances(rows)

    accounts = []
    for a in ACCOUNTS:
        acct = {
            "accountId": a["accountId"],
            "accountCategory": a["accountCategory"],
            "accountType": a["accountType"],
            "accountNumberDisplay": display_number(a["fullAccountNumber"]),
            "productName": a["productName"],
            "productId": a["productId"],
            "nickname": a["nickname"],
            "status": a["status"],
            "currency": a["currency"],
            "balanceAsOf": AS_OF_TS,
            "fullAccountNumber": a["fullAccountNumber"],
            "paymentNetworks": [
                {"bankId": n["bankId"], "identifier": a["fullAccountNumber"], "type": n["type"],
                 "transferIn": n["transferIn"], "transferOut": n["transferOut"]}
                for n in a["networks"]
            ],
            **balances[a["accountId"]],
        }
        if a["interestRate"]:
            acct["interestRate"] = a["interestRate"]
        if a["accountCategory"] == "LOC_ACCOUNT":
            payments = [r for r in rows if r["accountId"] == a["accountId"]
                        and r["description"].startswith("PAYMENT RECEIVED")]
            last = payments[-1]
            owed = Decimal(acct["currentBalance"])
            acct.update({
                "creditLine": a["creditLine"],
                "minimumPaymentAmount": str(max(money("35.00"), money(owed * Decimal("0.02")))),
                "nextPaymentDate": "2026-12-22",
                "lastPaymentAmount": last["amount"],
                "lastPaymentDate": last["postedTimestamp"][:10],
            })
        accounts.append(acct)

    source = {
        "notice": NOTICE,
        "institution": {"name": "Sandbox Bank (FICTIONAL)", "fdxVersion": "6.x (modeled)"},
        "asOf": AS_OF_TS,
        "periodStart": PERIOD_START.isoformat(),
        "customer": CUSTOMER,
        "accounts": accounts,
        "transactions": rows,
    }
    truth = {
        "notice": NOTICE + " Evaluation labels only; never served by the mock bank API.",
        "fxReferenceRatesToUSD": {k: str(v) for k, v in FX_TO_USD.items()},
        "foreignTransactionFeeRate": str(FOREIGN_TXN_FEE_RATE),
        "labels": dict(sorted(L.labels.items())),
    }
    return source, truth


def dumps(obj) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if committed JSON differs")
    args = ap.parse_args(argv)
    source, truth = build()
    pairs = ((SOURCE_PATH, dumps(source)), (TRUTH_PATH, dumps(truth)))
    if args.check:
        stale = [p.name for p, text in pairs if not p.exists() or p.read_text() != text]
        if stale:
            print("stale fixture files:", ", ".join(stale), file=sys.stderr)
            return 1
        print("fixture is up to date")
        return 0
    for p, text in pairs:
        p.write_text(text)
        print(f"wrote {p.relative_to(FIXTURE_DIR.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
