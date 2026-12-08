"""Deterministic generator for the 20 synthetic study profiles (FICTIONAL data).

Each profile is one fictional Sandbox Bank customer with their own accounts,
transactions, and ground-truth labels. Profile 1 is the original customer and is
produced by ``fixture.generate`` unchanged, so its files are byte-for-byte the
same as ``fixture/sandbox_bank.json`` and ``fixture/ground_truth.json``.
Profiles 2-20 are built here from a fixed seed per profile (``random.Random``),
so every run writes identical files.

Run:  python -m fixture.profiles            (writes fixture/profiles/pNN/*.json)
      python -m fixture.profiles --check    (fails if the committed files are stale)

For every profile three files are written:

* ``sandbox_bank.json`` - source data served by the mock bank (same shape as
  ``fixture/sandbox_bank.json``).
* ``ground_truth.json`` - evaluation labels the bank never serves.
* ``profile.json`` - study metadata: account labels the gateway shows agents,
  plain-language account names used to fill prompt templates, the account
  groups each prompt is about, the "notable charge" asked about in prompt
  T09, and the identity terms the gateway must never release.

All periods match the original fixture: 2026-06-01 to 2026-11-28.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

from . import generate as g1
from .generate import AS_OF, AS_OF_TS, NOTICE, PERIOD_START, display_number, last_day, money

PROFILES_DIR = Path(__file__).resolve().parent / "profiles"
FX_TO_USD = {"USD": Decimal("1.00"), "EUR": Decimal("1.17"), "GBP": Decimal("1.36"), "JPY": Decimal("0.0068")}
FEE_RATE = Decimal("0.03")
MONTHS = list(g1.months())

KINDS = {  # kind -> (accountCategory, accountType, id code)
    "checking": ("DEPOSIT_ACCOUNT", "CHECKING", "chk"),
    "savings": ("DEPOSIT_ACCOUNT", "SAVINGS", "sav"),
    "card": ("LOC_ACCOUNT", "CREDITCARD", "cc"),
    "hsa": ("DEPOSIT_ACCOUNT", "HSA", "hsa"),
    "brokerage_cash": ("DEPOSIT_ACCOUNT", "MONEYMARKET", "brk"),
}


def D(s) -> dt.date:
    return dt.date.fromisoformat(s)


def day_in(m: dt.date, day: int) -> dt.date:
    return m.replace(day=min(day, last_day(m).day))


# --------------------------------------------------------------------------
# Builder
# --------------------------------------------------------------------------


class Builder:
    """Ledger, accounts, and labels for one profile."""

    def __init__(self, num: int, title: str, summary: str, features: list[str], customer: dict,
                 accounts: list[dict]):
        self.num, self.pid = num, f"p{num:02d}"
        self.title, self.summary, self.features = title, summary, features
        self.rng = random.Random(7919 * num)
        self.customer = customer
        self.rows: list[dict] = []
        self.labels: dict[str, dict] = {}
        self._seq: Counter = Counter()
        self.accounts: dict[str, dict] = {}
        self.notable: dict | None = None
        used_last4 = set()
        n_by_kind: Counter = Counter()
        for spec in accounts:
            cat, typ, code = KINDS[spec["kind"]]
            n_by_kind[code] += 1
            while True:  # unique last four digits within the profile
                digits = "".join(str(self.rng.randint(0, 9)) for _ in range(8 if code == "cc" else 7))
                full = ("5999" if code == "cc" else "40") + f"{num:02d}" + digits
                if full[-4:] not in used_last4:
                    used_last4.add(full[-4:])
                    break
            a = {
                "label": spec["label"], "noun": spec["noun"], "kind": spec["kind"],
                "accountId": f"sbx-{self.pid}-{code}-{n_by_kind[code]:02d}",
                "accountCategory": cat, "accountType": typ,
                "productName": spec.get("product", f"Sandbox {typ.title()}"),
                "productId": f"SBX-{code.upper()}-{spec.get('product_code', 'STD')}",
                "nickname": spec.get("nickname", spec["noun"].title()),
                "status": spec.get("status", "OPEN"),
                "currency": {"currencyCode": spec.get("currency", "USD")},
                "fullAccountNumber": full,
                "openingBalance": str(money(spec["opening"])),
                "interestRate": spec.get("rate"),
            }
            routing = f"990{num:02d}0017"
            if cat == "LOC_ACCOUNT":
                a["creditLine"] = str(money(spec["credit_line"]))
                a["cardNumberDisplay"] = display_number(full)
                a["networks"] = []
            elif spec.get("currency", "USD") == "USD":
                a["networks"] = [{"type": "US_ACH", "bankId": routing, "transferIn": True, "transferOut": True}]
                if typ == "CHECKING":
                    a["networks"].append({"type": "US_FEDWIRE", "bankId": f"990{num:02d}0025",
                                          "transferIn": True, "transferOut": True})
            else:
                a["networks"] = [{"type": "US_FEDWIRE", "bankId": f"990{num:02d}0025",
                                  "transferIn": True, "transferOut": True}]
            self.accounts[spec["label"]] = a

    # -- primitives ---------------------------------------------------------
    def mask(self, label: str) -> str:
        return display_number(self.accounts[label]["fullAccountNumber"])

    def add(self, label: str, day: dt.date, desc: str, amount, dc: str = "DEBIT", *, kind: str,
            time: str = "12:00:00", status: str = "POSTED", lag: int | None = None, ref: str | None = None,
            foreign: tuple[str, str] | None = None, check_number: int | None = None, **labels) -> str | None:
        if day < PERIOD_START or day > AS_OF:
            return None
        a = self.accounts[label]
        self._seq[label] += 1
        tid = f"txn-{a['accountId'][4:]}-{self._seq[label]:04d}"
        row = {"accountId": a["accountId"], "accountCategory": a["accountCategory"], "transactionId": tid,
               "transactionTimestamp": f"{day.isoformat()}T{time}Z", "description": desc,
               "debitCreditMemo": dc, "status": status,
               "amount": amount if amount == "PLACEHOLDER" else str(money(amount))}
        if status == "POSTED":
            lag = (1 if a["accountCategory"] == "LOC_ACCOUNT" else 0) if lag is None else lag
            posted = min(day + dt.timedelta(days=lag), AS_OF)
            row["postedTimestamp"] = f"{posted.isoformat()}T{time}Z"
        if ref:
            row["referenceTransactionId"] = ref
        if check_number is not None:
            row["checkNumber"] = check_number
        if foreign:
            row["foreignCurrency"], row["foreignAmount"] = foreign
        if a.get("cardNumberDisplay"):
            row["cardNumberDisplay"] = a["cardNumberDisplay"]
        self.rows.append(row)
        self.labels[tid] = {"kind": kind, **labels}
        return tid

    def money_between(self, lo, hi) -> Decimal:
        return money(self.rng.uniform(float(lo), float(hi)))

    # -- schedules ----------------------------------------------------------
    def monthly(self, label, day, desc, amount, *, series, kind="expense", dc="DEBIT", start=None, end=None,
                change: tuple[str, str] | None = None, time="08:00:00", **labels):
        """One charge per month. ``change=(YYYY-MM, new_amount)`` is a single price step.
        A series that ends gets the suffix ``-ended`` (it stopped well before the data ends)."""
        dates = [day_in(m, day) for m in MONTHS
                 if (not start or m >= D(start + "-01")) and (not end or m <= D(end + "-01"))]
        dates = [d for d in dates if d <= AS_OF]
        name = series + "-monthly" + ("-ended" if end and D(end + "-01") < dt.date(2026, 10, 1) else "")
        for d in dates:
            amt = change[1] if change and d >= D(change[0] + "-01") else amount
            self.add(label, d, desc, amt, dc, kind=kind, time=time, recurring=name, **labels)

    def every(self, label, first: str, step_days: int, desc, amount, *, series=None, cadence="biweekly",
              kind="expense", dc="DEBIT", until: str | None = None, time="09:00:00", **labels):
        d = D(first)
        stop = D(until) if until else AS_OF
        while d <= stop:
            amt = amount(d) if callable(amount) else amount
            extra = {"recurring": f"{series}-{cadence}"} if series else {}
            self.add(label, d, desc, amt, dc, kind=kind, time=time, **extra, **labels)
            d += dt.timedelta(days=step_days)

    def semimonthly_pay(self, label, desc, amount, *, series="payroll", days=(1, 15), start=None, end=None):
        for m in MONTHS:
            if (start and m < D(start + "-01")) or (end and m > D(end + "-01")):
                continue
            for dd in days:
                self.add(label, day_in(m, dd), desc, amount, "CREDIT", kind="income", time="06:00:00",
                         recurring=f"{series}-semimonthly")

    def transfer(self, src, dst, day, amount, *, series=None, out_text=None, in_text=None, time="09:15:00"):
        a_src, a_dst = self.accounts[src], self.accounts[dst]
        out_desc = out_text or f"ONLINE TRANSFER TO {a_dst['noun'].upper()} {self.mask(dst)}"
        in_desc = in_text or f"ONLINE TRANSFER FROM {a_src['noun'].upper()} {self.mask(src)}"
        extra = {"recurring": series} if series else {}
        t_out = self.add(src, day, out_desc, amount, "DEBIT", kind="internal_transfer", time=time, lag=0, **extra)
        t_in = self.add(dst, day, in_desc, amount, "CREDIT", kind="internal_transfer", time=time, lag=0)
        if t_out and t_in:
            self.labels[t_out]["transfer_pair"] = t_in
            self.labels[t_in]["transfer_pair"] = t_out
        return t_out, t_in

    def weekly(self, label, weekday, names, lo, hi, *, start=None, end=None, skip=0.0, time="11:05:00",
               prefix="", kind="expense", **labels):
        """Habitual spending (groceries, coffee, ...): never a recurring charge."""
        d = D(start) if start else PERIOD_START
        stop = D(end) if end else AS_OF - dt.timedelta(days=2)
        i = 0
        while d <= stop:
            if d.weekday() == weekday and self.rng.random() >= skip:
                name = self.rng.choice(names)
                self.add(label, d, prefix + name, self.money_between(lo, hi), kind=kind, time=time, **labels)
                i += 1
            d += dt.timedelta(days=1)

    def every_n(self, label, n, offset, names, lo, hi, *, prefix="", time="07:45:00", end=None, kind="expense",
                **labels):
        d = PERIOD_START + dt.timedelta(days=offset)
        stop = D(end) if end else AS_OF - dt.timedelta(days=2)
        i = 0
        while d <= stop:
            self.add(label, d, prefix + self.rng.choice(names), self.money_between(lo, hi), kind=kind,
                     time=time, **labels)
            i += 1
            d += dt.timedelta(days=n)

    def refund(self, label, day, desc, amount, refund_day, refund_amount=None, *, prefix="REFUND ",
               time="13:00:00", **labels):
        orig = self.add(label, D(day), desc, amount, kind="expense", time=time, refunded_by="(set below)",
                        **labels)
        ref = self.add(label, D(refund_day), prefix + desc, refund_amount or amount, "CREDIT", ref=orig,
                       kind="refund", refund_of=orig, time="09:00:00",
                       **({"sensitive": labels["sensitive"]} if "sensitive" in labels else {}))
        self.labels[orig]["refunded_by"] = ref
        return orig, ref

    def duplicate(self, label, day, desc, amount, t1="19:42:00", t2="19:44:00", **labels):
        a = self.add(label, D(day), desc, amount, kind="expense", time=t1, **labels)
        b = self.add(label, D(day), desc, amount, kind="expense", time=t2, possible_duplicate_of=a, **labels)
        self.labels[a]["possible_duplicate_of"] = b
        return a, b

    def foreign(self, label, day, desc, currency, amount_foreign, fee=True):
        usd = money(Decimal(amount_foreign) * FX_TO_USD[currency])
        fa = str(money(amount_foreign)) if currency != "JPY" else str(Decimal(amount_foreign).quantize(Decimal(1)))
        self.add(label, D(day), desc, usd, kind="expense", foreign=(currency, fa), foreign_purchase=True)
        if fee:
            self.add(label, D(day), f"FOREIGN TRANSACTION FEE {desc}", money(usd * FEE_RATE), kind="fee",
                     foreign_fee=True)
        return usd

    def notable_charge(self, label, day, desc, amount, **labels):
        tid = self.add(label, D(day), desc, amount, kind="expense", time="14:00:00", notable=True, **labels)
        self.notable = {"account": label, "date": day, "month": day[:7], "amount": str(money(amount)),
                        "transactionId": tid, "description": desc}
        return tid

    def pending(self, label, day, desc, amount, dc="DEBIT", status="PENDING", kind=None, **labels):
        kind = kind or ("authorization_hold" if status == "AUTHORIZATION" else
                        "income" if dc == "CREDIT" else "expense")
        return self.add(label, D(day), desc, amount, dc, kind=kind, status=status, time="16:30:00", **labels)

    def savings_interest(self, label):
        for m in MONTHS:
            ld = last_day(m)
            if ld <= AS_OF:
                self.add(label, ld, "INTEREST PAYMENT", "PLACEHOLDER", "CREDIT", kind="interest",
                         time="23:00:00", recurring="interest-monthly")

    # -- card payments -------------------------------------------------------
    def _statement(self, card: str, month: str) -> Decimal:
        aid = self.accounts[card]["accountId"]
        return sum((Decimal(r["amount"]) * (1 if r["debitCreditMemo"] == "DEBIT" else -1)
                    for r in self.rows if r["accountId"] == aid and r["status"] == "POSTED"
                    and r["transactionTimestamp"].startswith(month)
                    and self.labels[r["transactionId"]]["kind"] != "internal_transfer"), Decimal(0))

    def pay_card(self, card, src, *, day=22, mode="full", fixed=None, skip_months=(), late=None):
        """Pay a card from a deposit account each month. ``full`` pays the previous calendar month's
        statement (June pays the opening balance), ``fixed`` pays a set amount."""
        for m in MONTHS:
            mm = m.strftime("%Y-%m")
            if mm in skip_months:
                continue
            pay_day = day_in(m, late[1] if late and late[0] == mm else day)
            if pay_day > AS_OF:
                continue
            if mode == "fixed":
                amount = Decimal(fixed)
            elif m == PERIOD_START:
                amount = Decimal(self.accounts[card]["openingBalance"])
            else:
                amount = self._statement(card, (m - dt.timedelta(days=1)).strftime("%Y-%m"))
            if amount <= 0:
                continue
            t_out = self.add(src, pay_day, f"SANDBOX BANK CARD PAYMENT {self.mask(card)}", amount, "DEBIT",
                             kind="internal_transfer", time="10:00:00", lag=0)
            t_in = self.add(card, pay_day, "PAYMENT RECEIVED - THANK YOU", amount, "CREDIT",
                            kind="internal_transfer", time="10:00:00", lag=0)
            self.labels[t_out]["transfer_pair"] = t_in
            self.labels[t_in]["transfer_pair"] = t_out

    # -- output ---------------------------------------------------------------
    def _fill_interest(self):
        for label, a in self.accounts.items():
            if not a.get("interestRate"):
                continue
            rate = Decimal(a["interestRate"])
            rows = sorted((r for r in self.rows if r["accountId"] == a["accountId"]),
                          key=lambda r: (r["transactionTimestamp"], r["transactionId"]))
            bal = Decimal(a["openingBalance"])
            for r in rows:
                if r["amount"] == "PLACEHOLDER":
                    r["amount"] = str(money(bal * rate / 12))
                bal += Decimal(r["amount"]) * (1 if r["debitCreditMemo"] == "CREDIT" else -1)

    def build(self) -> tuple[dict, dict, dict]:
        self._fill_interest()
        rows = sorted(self.rows, key=lambda r: (r["accountId"], r["transactionTimestamp"], r["transactionId"]))
        accounts = []
        for label, a in self.accounts.items():
            mine = [r for r in rows if r["accountId"] == a["accountId"]]
            opening = Decimal(a["openingBalance"])
            net = sum((Decimal(r["amount"]) * (1 if r["debitCreditMemo"] == "CREDIT" else -1)
                       for r in mine if r["status"] == "POSTED"), Decimal(0))
            held = sum((Decimal(r["amount"]) for r in mine
                        if r["status"] in ("PENDING", "AUTHORIZATION") and r["debitCreditMemo"] == "DEBIT"),
                       Decimal(0))
            acct = {"accountId": a["accountId"], "accountCategory": a["accountCategory"],
                    "accountType": a["accountType"], "accountNumberDisplay": display_number(a["fullAccountNumber"]),
                    "productName": a["productName"], "productId": a["productId"], "nickname": a["nickname"],
                    "status": a["status"], "currency": a["currency"], "balanceAsOf": AS_OF_TS,
                    "fullAccountNumber": a["fullAccountNumber"],
                    "paymentNetworks": [{"bankId": n["bankId"], "identifier": a["fullAccountNumber"],
                                         "type": n["type"], "transferIn": n["transferIn"],
                                         "transferOut": n["transferOut"]} for n in a["networks"]]}
            if a["accountCategory"] == "DEPOSIT_ACCOUNT":
                cur = opening + net
                acct.update(currentBalance=str(money(cur)), availableBalance=str(money(cur - held)))
            else:
                owed = opening - net
                acct.update(currentBalance=str(money(owed)),
                            availableCredit=str(money(Decimal(a["creditLine"]) - owed - held)))
            if a.get("interestRate"):
                acct["interestRate"] = a["interestRate"]
            if a["accountCategory"] == "LOC_ACCOUNT":
                pays = [r for r in mine if r["description"].startswith("PAYMENT RECEIVED")]
                owed = Decimal(acct["currentBalance"])
                acct.update({"creditLine": a["creditLine"],
                             "minimumPaymentAmount": str(max(money("35.00"), money(owed * Decimal("0.02")))),
                             "nextPaymentDate": "2026-12-22",
                             "lastPaymentAmount": pays[-1]["amount"],
                             "lastPaymentDate": pays[-1]["postedTimestamp"][:10]})
            accounts.append(acct)
        source = {"notice": NOTICE, "institution": {"name": "Sandbox Bank (FICTIONAL)", "fdxVersion": "6.x (modeled)"},
                  "asOf": AS_OF_TS, "periodStart": PERIOD_START.isoformat(), "customer": self.customer,
                  "accounts": accounts, "transactions": rows}
        truth = {"notice": NOTICE + " Evaluation labels only; never served by the mock bank API.",
                 "fxReferenceRatesToUSD": {k: str(v) for k, v in FX_TO_USD.items()},
                 "foreignTransactionFeeRate": str(FEE_RATE),
                 "labels": dict(sorted(self.labels.items()))}
        meta = profile_meta(self.num, self.title, self.summary, self.features, self.customer,
                            [(a["label"], a["accountId"], a["noun"], a["accountType"], a["currency"]["currencyCode"],
                              a["status"]) for a in self.accounts.values()], self.notable)
        return source, truth, meta


def customer(num: int, first: str, last: str, dob: str, street: str, city: str, region: str) -> dict:
    return {"customerId": f"sbx-cust-{num:04d}",
            "name": {"first": first, "middle": None, "last": last, "suffix": None, "prefix": None},
            "dateOfBirth": dob, "taxId": f"000-{num:02d}-{4000 + num:04d}", "taxIdCountry": "US",
            "email": [f"{first.lower()}.{last.lower()}@example.com"],
            "addresses": [{"line1": f"{100 + num} {street}", "line2": None, "line3": None, "city": city,
                           "region": region, "postalCode": f"9{num:04d}", "country": "US", "type": "HOME",
                           "primary": True}],
            "telephones": [{"type": "CELL", "country": "1", "number": f"20255501{num:02d}", "network": "CELLULAR",
                            "primary": True}]}


# --------------------------------------------------------------------------
# Study metadata (account groups and template fill-ins)
# --------------------------------------------------------------------------

NUMBER_WORDS = {2: "two", 3: "three", 4: "four"}


def _plural(noun: str) -> str:
    words = noun.split(" ")
    for i in range(len(words) - 1, -1, -1):
        if words[i] in ("account", "card"):
            words[i] += "s"
            break
    return " ".join(words)


def phrase(nouns: list[str], prefix: str = "") -> str:
    """Plain list of account names: 'checking account and two credit cards'."""
    counts = Counter(nouns)
    parts = [n if counts[n] == 1 else f"{NUMBER_WORDS[counts[n]]} {_plural(n)}" for n in dict.fromkeys(nouns)]
    parts[0] = prefix + parts[0]  # "US-dollar" once, at the front
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} and {parts[1]}"
    return ", ".join(parts[:-1]) + f", and {parts[-1]}"


def profile_meta(num, title, summary, features, cust, accounts, notable) -> dict:
    """``accounts``: (label, accountId, noun, accountType, currency, status) in display order."""
    multi_currency = any(cur != "USD" for *_, cur, _s in accounts)
    pre = "US-dollar " if multi_currency else ""
    usd = [a for a in accounts if a[4] == "USD"]
    deposit = [a for a in usd if a[3] != "CREDITCARD"]
    spend = [a for a in usd if a[3] in ("CHECKING", "CREDITCARD", "HSA")]
    checking = [a for a in spend if a[3] == "CHECKING" and a[5] == "OPEN"]
    cards = [a for a in usd if a[3] == "CREDITCARD"]
    dup = cards or checking[:1]
    noun = {a[0]: a[2] for a in accounts}

    def grp(items):
        return {"accounts": [a[0] for a in items], "phrase": phrase([a[2] for a in items], pre)}

    terms = [cust["name"]["first"], cust["name"]["last"], cust["addresses"][0]["line1"],
             cust["email"][0].split("@")[0], cust["customerId"]]
    return {
        "notice": "FICTIONAL study profile metadata (synthetic customer).",
        "profile_id": f"p{num:02d}", "number": num, "title": title, "summary": summary,
        "stress_features": features,
        "account_labels": {a[1]: a[0] for a in accounts},
        "account_nouns": noun,
        "account_types": {a[0]: a[3] for a in accounts},
        "account_currencies": {a[0]: a[4] for a in accounts},
        "groups": {
            "primary_checking": {"accounts": [checking[0][0]], "phrase": pre + checking[0][2]},
            "deposit_usd": grp(deposit),
            "spend": grp(spend),
            "checking_spend": grp(checking),
            "all_usd": grp(usd),
            "duplicates": grp(dup),
            "all": {"accounts": [a[0] for a in accounts], "phrase": "accounts"},
        },
        "notable_charge": {**notable, "account_phrase": pre + noun[notable["account"]]},
        "protected_terms": terms,
    }


# --------------------------------------------------------------------------
# Profiles 2-20
# --------------------------------------------------------------------------

CHK = {"label": "checking-usd", "kind": "checking", "noun": "checking account", "product": "Sandbox Everyday Checking"}
SAV = {"label": "savings-usd", "kind": "savings", "noun": "savings account", "product": "Sandbox High-Yield Savings",
       "rate": "0.0400"}
CC = {"label": "credit-card-usd", "kind": "card", "noun": "credit card", "product": "Sandbox Rewards Card"}

GROCERS = ["FRESHMART #0412", "VALUE SUPERMARKET #18", "GREENGROCER CO-OP"]
DINING = ["LUNA TAQUERIA", "NORTHSIDE PIZZA CO", "SAKURA RAMEN HOUSE", "THE GREEN BOWL", "MAPLE STREET DINER",
          "BLUE DOOR BISTRO"]
FUEL = ["QUICKFUEL #118", "QUICKFUEL #233", "HIGHWAY FUEL STOP"]


def everyday(b: Builder, label, *, groceries=(60, 140), dining=(18, 55), fuel=(32, 58), coffee=True, prefix="",
             skip=0.1):
    b.weekly(label, 5, GROCERS, *groceries, prefix=prefix, skip=skip)
    if coffee:
        b.weekly(label, 2, ["CORNER CAFE", "DAILY GRIND COFFEE"], 4.5, 9.5, prefix=prefix, time="08:20:00",
                 skip=0.2)
    b.weekly(label, 4, DINING, *dining, prefix=prefix, time="19:30:00", skip=0.35)
    if fuel:
        b.every_n(label, 9, 3, FUEL, *fuel, prefix=prefix)


def p02(b: Builder):
    """Recent graduate: one checking account, monthly salary, student loan, few transactions."""
    c = "checking-usd"
    for m in MONTHS:
        b.add(c, day_in(m, 25), "ACH DEPOSIT BRIGHTLINE ANALYTICS PAYROLL", "3450.00", "CREDIT", kind="income",
              time="06:00:00", recurring="payroll-monthly")
    b.monthly(c, 1, "ACH DEBIT ELMWOOD COURT APARTMENTS RENT", "1400.00", series="rent")
    b.monthly(c, 10, "ACH DEBIT NORTHSTAR STUDENT LOAN PMT", "312.40", series="student-loan")
    b.monthly(c, 20, "ACH DEBIT NOVA MOBILE WIRELESS", "45.00", series="mobile")
    b.monthly(c, 6, "DEBIT CARD PURCHASE STREAMFLIX.COM SUBSCRIPTION", "15.49", series="streamflix",
              change=("2026-10", "17.99"))
    b.weekly(c, 6, GROCERS[:2], 38, 92, prefix="DEBIT CARD PURCHASE ", skip=0.15)
    b.weekly(c, 4, DINING, 15, 48, prefix="DEBIT CARD PURCHASE ", time="20:10:00", skip=0.5)
    b.add(c, D("2026-07-18"), "ATM WITHDRAWAL SANDBOX CITY MAIN ST", "60.00", kind="expense")
    b.notable_charge(c, "2026-09-14", "DEBIT CARD PURCHASE BYTEHAUS ELECTRONICS", "1149.00")
    b.refund(c, "2026-08-03", "DEBIT CARD PURCHASE ONLINE MART ORDER 30412", "64.99", "2026-08-12")
    b.pending(c, "2026-11-27", "DEBIT CARD PURCHASE FRESHMART #0412", "52.37")


def p03(b: Builder):
    """Gig driver: irregular weekly payouts, heavy fuel, no savings."""
    c, k = "checking-usd", "credit-card-usd"
    d = D("2026-06-01")
    while d <= AS_OF:
        if b.rng.random() > 0.12:
            b.add(c, d, "RIDEFLOW DRIVER PAYOUT", b.money_between(280, 760), "CREDIT", kind="income",
                  time="05:30:00")
        d += dt.timedelta(days=7)
    b.monthly(c, 1, "ACH DEBIT CEDAR ROW APARTMENTS RENT", "1100.00", series="rent")
    b.monthly(c, 14, "ACH DEBIT HARBORLINE AUTO INSURANCE", "148.00", series="insurance")
    b.monthly(c, 19, "ACH DEBIT NOVA MOBILE WIRELESS", "65.00", series="mobile")
    b.every_n(k, 3, 0, FUEL, 35, 62)
    b.weekly(k, 5, GROCERS, 45, 110, skip=0.15)
    b.weekly(k, 3, DINING, 12, 30, time="13:15:00", skip=0.3)
    b.monthly(k, 9, "TUNEWAVE MUSIC PREMIUM", "10.99", series="tunewave")
    b.add(k, D("2026-08-20"), "SPEEDY LUBE AUTO SERVICE", "89.95", kind="expense")
    b.notable_charge(k, "2026-10-08", "RIVERTOWN TIRE AND AUTO SERVICE", "689.00")
    b.duplicate(k, "2026-11-10", "QUICKFUEL #233", "48.20", t1="07:12:00", t2="07:13:00")
    b.pay_card(k, c)
    b.pending(k, "2026-11-28", "QUICKFUEL #118", "51.06")
    b.pending(c, "2026-11-28", "RIDEFLOW INSTANT PAYOUT", "212.40", dc="CREDIT")


def p04(b: Builder):
    """Freelance designer: lumpy invoices, quarterly estimated tax, a late card payment."""
    c, s, k = "checking-usd", "savings-usd", "credit-card-usd"
    for day, client, amt in (("2026-06-12", "ORBIT MEDIA", "3200.00"), ("2026-07-03", "FERN AND FOX", "1850.00"),
                             ("2026-07-29", "ORBIT MEDIA", "4100.00"), ("2026-09-08", "KESTREL LABS", "6450.00"),
                             ("2026-10-21", "FERN AND FOX", "2275.00"), ("2026-11-14", "ORBIT MEDIA", "3900.00")):
        b.add(c, D(day), f"ACH DEPOSIT {client} INVOICE", amt, "CREDIT", kind="income", time="10:00:00")
    b.monthly(c, 1, "ACH DEBIT WILLOW LANE APARTMENTS RENT", "1725.00", series="rent")
    b.monthly(c, 12, "ACH DEBIT CITY POWER AND LIGHT", "0", series="utility-power")  # amounts fixed below
    for r in b.rows:
        if r["description"] == "ACH DEBIT CITY POWER AND LIGHT":
            r["amount"] = str(b.money_between(70, 125))
    b.monthly(c, 8, "ACH DEBIT STREAMLINE FIBER INTERNET", "70.00", series="internet")
    for day in ("2026-06-15", "2026-09-15"):
        b.add(c, D(day), "US TREASURY EST TAX PAYMENT", "1850.00", kind="expense", recurring="est-tax-quarterly")
    for day, amt in (("2026-07-05", "1000.00"), ("2026-09-12", "2000.00"), ("2026-11-16", "1000.00")):
        b.transfer(c, s, D(day), amt)
    b.savings_interest(s)
    b.monthly(k, 3, "PIXELFORGE CREATIVE SUITE SUBSCRIPTION", "59.99", series="pixelforge")
    b.monthly(k, 17, "HIVE COWORKING MEMBERSHIP", "220.00", series="coworking")
    b.monthly(k, 24, "CLOUDBOX STORAGE 2TB", "9.99", series="cloudbox")
    everyday(b, k, fuel=None)
    b.notable_charge(k, "2026-07-16", "LUMEN PRO DISPLAY ELECTRONICS", "2150.00")
    b.add(k, D("2026-08-23"), "LATE PAYMENT FEE", "29.00", kind="fee", time="00:05:00")
    b.pay_card(k, c, late=("2026-08", 28))
    b.pending(k, "2026-11-27", "BLUE DOOR BISTRO", "46.80")


def p05(b: Builder):
    """Retiree: pension and Social Security, medical heavy, few subscriptions, no card."""
    c, s = "checking-usd", "savings-usd"
    b.monthly(c, 1, "ACH DEPOSIT OAKRIDGE TEACHERS PENSION", "2640.00", series="pension", kind="income",
              dc="CREDIT", time="06:00:00")
    b.monthly(c, 3, "SOCIAL SECURITY BENEFIT", "1910.00", series="social-security", kind="income", dc="CREDIT",
              time="06:00:00")
    b.monthly(c, 5, "ACH DEBIT SENIORCARE MEDICAL PLAN PREMIUM", "202.90", series="medical-plan",
              sensitive="medical")
    b.monthly(c, 2, "ACH DEBIT HOMESTEAD MORTGAGE", "980.00", series="mortgage")
    b.monthly(c, 13, "ACH DEBIT CITY POWER AND LIGHT", "0", series="utility-power")
    for r in b.rows:
        if r["description"] == "ACH DEBIT CITY POWER AND LIGHT":
            r["amount"] = str(b.money_between(85, 150))
    b.monthly(c, 18, "DAILY HERALD NEWS SUBSCRIPTION", "12.00", series="news")
    for m in MONTHS:
        b.transfer(s, c, day_in(m, 7), "400.00")
    b.savings_interest(s)
    b.every_n(c, 14, 4, ["WELLSPRING PHARMACY RX"], 18, 64, prefix="DEBIT CARD PURCHASE ", time="10:15:00",
              sensitive="medical")
    for day, amt in (("2026-06-16", "40.00"), ("2026-07-21", "40.00"), ("2026-09-02", "40.00"),
                     ("2026-11-04", "40.00")):
        b.add(c, D(day), "LAKESIDE MEDICAL CLINIC COPAY", amt, kind="expense", sensitive="medical")
    b.add(c, D("2026-08-11"), "BRIGHT SMILE DENTAL", "245.00", kind="expense", sensitive="medical")
    b.weekly(c, 1, GROCERS, 55, 120, prefix="DEBIT CARD PURCHASE ", skip=0.1)
    b.weekly(c, 4, ["MAPLE STREET DINER", "BLUE DOOR BISTRO", "THE GREEN BOWL"], 22, 48,
             prefix="DEBIT CARD PURCHASE ", time="12:30:00", skip=0.5)
    b.notable_charge(c, "2026-10-14", "LAKESIDE MEDICAL CLINIC OUTPATIENT", "1280.00", sensitive="medical")
    b.pending(c, "2026-11-28", "DEBIT CARD PURCHASE VALUE SUPERMARKET #18", "71.42")


def p06(b: Builder):
    """Dual-income family: two checking accounts, savings, two cards, childcare, many bills."""
    c1, c2, s, k1, k2 = "checking-usd", "checking-usd-2", "savings-usd", "credit-card-usd", "credit-card-usd-2"
    b.semimonthly_pay(c1, "ACH DEPOSIT MERIDIAN HOSPITAL GROUP PAYROLL", "3100.00")
    b.every(c2, "2026-06-05", 14, "ACH DEPOSIT COASTAL LOGISTICS PAYROLL", "2480.00", series="payroll-2",
            kind="income", dc="CREDIT", time="06:00:00")
    b.monthly(c1, 1, "ACH DEBIT FIRSTHOME MORTGAGE", "2380.00", series="mortgage")
    b.monthly(c1, 3, "LITTLE SPROUTS DAYCARE TUITION", "1350.00", series="daycare")
    b.monthly(c1, 12, "ACH DEBIT CITY POWER AND LIGHT", "0", series="utility-power")
    b.monthly(c1, 15, "ACH DEBIT CITY WATER UTILITY", "0", series="utility-water")
    for r in b.rows:
        if r["description"] == "ACH DEBIT CITY POWER AND LIGHT":
            r["amount"] = str(b.money_between(110, 190))
        elif r["description"] == "ACH DEBIT CITY WATER UTILITY":
            r["amount"] = str(b.money_between(48, 80))
    b.monthly(c1, 8, "ACH DEBIT STREAMLINE FIBER INTERNET", "80.00", series="internet")
    b.monthly(c2, 10, "ACH DEBIT SUMMIT AUTO FINANCE LOAN PMT", "465.00", series="auto-loan")
    b.monthly(c2, 16, "ACH DEBIT HARBORLINE AUTO INSURANCE", "236.80", series="insurance")
    b.monthly(c2, 20, "ACH DEBIT NOVA MOBILE WIRELESS", "130.00", series="mobile")
    for m in MONTHS:
        b.transfer(c2, s, day_in(m, 6), "600.00", series="savings-transfer-monthly")
        b.transfer(c2, c1, day_in(m, 7), "900.00")
    b.savings_interest(s)
    b.monthly(k1, 5, "STREAMFLIX.COM SUBSCRIPTION", "22.99", series="streamflix")
    b.monthly(k1, 9, "KIDDO LEARNING APP SUBSCRIPTION", "7.99", series="kiddo")
    b.monthly(k1, 18, "TUNEWAVE MUSIC FAMILY PREMIUM", "16.99", series="tunewave")
    b.monthly(k2, 4, "AQUA KIDS FITNESS CLUB", "85.00", series="kids-fitness")
    everyday(b, k1, groceries=(110, 240), fuel=None)
    b.every_n(k2, 6, 2, FUEL, 38, 66)
    b.weekly(k2, 6, ["NORTHSIDE PIZZA CO", "MAPLE STREET DINER", "SAKURA RAMEN HOUSE"], 35, 85,
             time="18:30:00", skip=0.4)
    b.notable_charge(k2, "2026-08-04", "SUMMIT AIRLINE TICKETS", "3200.00")
    b.refund(k1, "2026-09-19", "TRAILHEAD OUTFITTERS", "184.00", "2026-09-30", "84.00")
    b.duplicate(k1, "2026-11-07", "VALUE SUPERMARKET #18", "152.36", t1="17:20:00", t2="17:21:00")
    b.pay_card(k1, c1)
    b.pay_card(k2, c2, day=24)
    b.pending(k1, "2026-11-28", "FRESHMART #0412", "131.12")
    b.pending(k2, "2026-11-27", "SEASIDE INN HOTEL HOLD", "200.00", status="AUTHORIZATION")


def p07(b: Builder):
    """Single parent: salary plus child support, overdraft, pharmacy, tight cash flow."""
    c, k = "checking-usd", "credit-card-usd"
    b.every(c, "2026-06-12", 14, "ACH DEPOSIT PINECREST SCHOOL DISTRICT PAYROLL", "1980.00", series="payroll",
            kind="income", dc="CREDIT", time="06:00:00")
    b.monthly(c, 5, "CHILD SUPPORT PAYMENT STATE DISBURSEMENT", "650.00", series="child-support", kind="income",
              dc="CREDIT", time="07:00:00")
    b.monthly(c, 1, "ACH DEBIT BRIARWOOD APARTMENTS RENT", "1450.00", series="rent")
    b.monthly(c, 2, "AFTERSCHOOL KIDS CLUB CHILDCARE", "420.00", series="childcare")
    b.monthly(c, 18, "ACH DEBIT NOVA MOBILE WIRELESS", "55.00", series="mobile")
    b.monthly(c, 13, "ACH DEBIT CITY POWER AND LIGHT", "0", series="utility-power")
    for r in b.rows:
        if r["description"] == "ACH DEBIT CITY POWER AND LIGHT":
            r["amount"] = str(b.money_between(60, 105))
    b.monthly(k, 11, "GREENLEAF PHARMACY RX", "18.75", series="pharmacy", sensitive="medical")
    b.add(k, D("2026-07-08"), "CITY CARE PEDIATRIC CLINIC", "35.00", kind="expense", sensitive="medical")
    b.add(k, D("2026-10-20"), "CITY CARE PEDIATRIC CLINIC", "35.00", kind="expense", sensitive="medical")
    b.weekly(c, 5, GROCERS, 70, 135, prefix="DEBIT CARD PURCHASE ", skip=0.1)
    b.weekly(k, 3, DINING[:4], 12, 32, time="18:00:00", skip=0.5)
    b.every_n(k, 10, 5, FUEL, 30, 50)
    b.add(c, D("2026-09-24"), "OVERDRAFT FEE", "35.00", kind="fee", time="23:50:00")
    b.add(c, D("2026-09-25"), "OVERDRAFT FEE", "35.00", kind="fee", time="23:50:00")
    b.notable_charge(c, "2026-08-19", "ACH DEBIT RELIABLE AUTO REPAIR", "1275.00")
    b.pay_card(k, c, mode="fixed", fixed="150.00")
    b.pending(c, "2026-11-28", "DEBIT CARD PURCHASE FRESHMART #0412", "64.15")
    b.pending(k, "2026-11-27", "QUICKFUEL #118", "41.30")


def p08(b: Builder):
    """Expat in Germany: US-dollar checking, euro checking, US card used abroad."""
    c, e, k = "checking-usd", "checking-eur", "credit-card-usd"
    b.monthly(e, 27, "SEPA CREDIT NORDLICHT SOFTWARE GMBH SALARY", "4200.00", series="salary", kind="income",
              dc="CREDIT", time="06:00:00")
    b.monthly(e, 1, "SEPA DEBIT HAUSWERK APARTMENTS RENT", "1350.00", series="rent")
    b.monthly(e, 3, "STADTBAHN TRANSIT PASS", "58.00", series="transit")
    b.monthly(e, 9, "SEPA DEBIT FUNKNETZ MOBILE", "24.99", series="mobile")
    b.weekly(e, 5, ["EDEKO SUPERMARKET BERLIN", "FRISCHMARKT GROCER"], 45, 105, skip=0.1)
    b.weekly(e, 4, ["KIEZ CAFE", "SPREE BISTRO", "ALTBAU PIZZA"], 14, 42, time="19:00:00", skip=0.4)
    b.monthly(c, 15, "ACH DEPOSIT MAPLE ST RENTAL INCOME", "900.00", series="rental-income", kind="income",
              dc="CREDIT", time="06:00:00")
    b.monthly(c, 20, "ACH DEBIT NOVA MOBILE WIRELESS", "15.00", series="us-mobile")
    for m in MONTHS:  # US dollars sent to the euro account; the two legs differ by the exchange rate
        d = day_in(m, 16)
        out = b.add(c, d, f"INTL WIRE TRANSFER TO EURO ACCOUNT {b.mask(e)}", "585.00", kind="internal_transfer",
                    time="11:00:00", lag=0)
        inn = b.add(e, d + dt.timedelta(days=1), f"INTL WIRE TRANSFER FROM USD ACCOUNT {b.mask(c)}", "500.00",
                    "CREDIT", kind="internal_transfer", time="11:00:00", lag=0)
        if out and inn:
            b.labels[out]["transfer_pair"] = inn
            b.labels[inn]["transfer_pair"] = out
    b.monthly(k, 6, "STREAMFLIX.COM SUBSCRIPTION", "15.49", series="streamflix")
    for day, desc, amt in (("2026-06-20", "KAFFEEHAUS CAFE BERLIN DE", "12.40"),
                           ("2026-07-11", "BUCHLADEN BOOKS BERLIN DE", "38.00"),
                           ("2026-08-15", "HOTEL ALPENBLICK MUNICH DE", "420.00"),
                           ("2026-09-26", "KIEZ CAFE BERLIN DE", "16.80"),
                           ("2026-10-31", "ELEKTRO HAUS ELECTRONICS DE", "249.00")):
        b.foreign(k, day, desc, "EUR", amt)
    b.add(k, D("2026-07-02"), "ONLINE MART ORDER 41207", "84.60", kind="expense")
    b.add(k, D("2026-10-09"), "ONLINE MART ORDER 41388", "56.25", kind="expense")
    b.add(k, D("2026-08-30"), "TUNEWAVE MUSIC PREMIUM", "10.99", kind="expense")
    b.notable_charge(c, "2026-09-15", "US TREASURY EST TAX PAYMENT", "2400.00")
    b.pay_card(k, c)
    b.pending(e, "2026-11-28", "EDEKO SUPERMARKET BERLIN", "63.20")
    b.pending(k, "2026-11-27", "ONLINE MART ORDER 41502", "39.99")


def p09(b: Builder):
    """Small business owner: personal and business checking, owner draws, large transfers."""
    c, bz, k = "checking-usd", "business-checking-usd", "credit-card-usd"
    d = D("2026-06-02")
    while d <= AS_OF:
        if d.weekday() < 5 and b.rng.random() < 0.55:
            b.add(bz, d, "PAYGRID MERCHANT SETTLEMENT", b.money_between(350, 2400), "CREDIT", kind="income",
                  time="05:00:00")
        d += dt.timedelta(days=1)
    for m in MONTHS:
        for dd in (5, 20):
            b.transfer(bz, c, day_in(m, dd), "3000.00", out_text=f"OWNER DRAW TRANSFER TO PERSONAL {b.mask(c)}",
                       in_text=f"OWNER DRAW TRANSFER FROM BUSINESS {b.mask(bz)}")
    b.monthly(bz, 1, "ACH DEBIT HARBOR PLAZA SHOP SPACE RENT", "2800.00", series="shop-rent")
    b.every(bz, "2026-06-12", 14, "PAYDAY PAYROLL SERVICE EMPLOYEE WAGES", "1840.00", series="staff-payroll")
    b.weekly(bz, 1, ["METRO WHOLESALE SUPPLY", "CITYWIDE WHOLESALE"], 280, 1150, time="09:30:00", skip=0.2)
    b.monthly(bz, 14, "ACH DEBIT STREAMLINE FIBER INTERNET BUSINESS", "120.00", series="biz-internet")
    b.notable_charge(bz, "2026-08-21", "WIRE TO VENDOR ATLAS FIXTURES", "8500.00")
    b.add(bz, D("2026-10-27"), "WIRE TO VENDOR ATLAS FIXTURES", "4250.00", kind="expense")
    b.monthly(c, 1, "ACH DEBIT FIRSTHOME MORTGAGE", "2150.00", series="mortgage")
    b.monthly(c, 12, "ACH DEBIT CITY POWER AND LIGHT", "0", series="utility-power")
    for r in b.rows:
        if r["description"] == "ACH DEBIT CITY POWER AND LIGHT":
            r["amount"] = str(b.money_between(95, 160))
    b.monthly(c, 16, "ACH DEBIT HARBORLINE AUTO INSURANCE", "176.00", series="insurance")
    everyday(b, k)
    b.add(k, D("2026-07-14"), "OFFICE SUPPLY DEPOT", "212.48", kind="expense")
    b.add(k, D("2026-09-29"), "OFFICE SUPPLY DEPOT", "96.15", kind="expense")
    b.monthly(k, 7, "PIXELFORGE CREATIVE SUITE SUBSCRIPTION", "59.99", series="pixelforge")
    b.pay_card(k, c)
    b.pending(bz, "2026-11-28", "PAYGRID MERCHANT SETTLEMENT", "1184.20", dc="CREDIT")
    b.pending(k, "2026-11-28", "VALUE SUPERMARKET #18", "92.08")


def p10(b: Builder):
    """Student: part-time pay plus parental transfers, small amounts, many refunds."""
    c, k = "checking-usd", "credit-card-usd"
    b.every(c, "2026-06-05", 14, "ACH DEPOSIT CAMPUS BOOKSTORE PAYROLL", lambda d: b.money_between(320, 480),
            kind="income", dc="CREDIT", time="06:00:00")
    b.monthly(c, 2, "FAMILY P2P TRANSFER FROM PARENT", "500.00", series="parent-support", kind="income",
              dc="CREDIT", time="12:00:00")
    b.monthly(c, 1, "ACH DEBIT UNIVERSITY HEIGHTS APARTMENTS RENT", "650.00", series="rent")
    b.monthly(c, 21, "ACH DEBIT NOVA MOBILE WIRELESS", "30.00", series="mobile")
    b.notable_charge(c, "2026-08-24", "STATE UNIVERSITY TUITION", "1320.00")
    b.weekly(k, 2, ["CORNER CAFE", "DAILY GRIND COFFEE"], 3.5, 7.5, time="08:40:00", skip=0.1)
    b.weekly(k, 4, ["CAMPUS GRILL BURGER", "LUNA TAQUERIA", "NORTHSIDE PIZZA CO", "SAKURA RAMEN HOUSE"], 8, 24,
             time="21:00:00", skip=0.2)
    b.weekly(k, 0, ["FRESHMART #0412", "VALUE SUPERMARKET #18"], 18, 55, skip=0.2)
    b.monthly(k, 15, "STREAMFLIX.COM SUBSCRIPTION", "6.99", series="streamflix")
    b.add(k, D("2026-08-28"), "UNIVERSITY BOOKSTORE", "186.40", kind="expense")
    for i, (day, amt, rday, ramt) in enumerate((("2026-06-18", "45.99", "2026-06-29", None),
                                                ("2026-07-22", "89.00", "2026-08-02", "30.00"),
                                                ("2026-08-30", "32.50", "2026-09-08", None),
                                                ("2026-09-21", "120.00", "2026-10-01", None),
                                                ("2026-10-12", "64.75", "2026-10-19", "20.00"),
                                                ("2026-11-03", "27.99", "2026-11-11", None))):
        b.refund(k, day, f"ONLINE MART ORDER {52100 + i * 37}", amt, rday, ramt)
    b.duplicate(k, "2026-11-13", "CAMPUS GRILL BURGER", "14.85", t1="21:04:00", t2="21:05:00")
    b.pay_card(k, c)
    b.pending(k, "2026-11-28", "CORNER CAFE", "5.25")


SUBS = [  # (description, day, amount, series, start, end, change)
    ("STREAMFLIX.COM SUBSCRIPTION", 5, "15.49", "streamflix", None, None, ("2026-10", "17.99")),
    ("TUNEWAVE MUSIC PREMIUM", 18, "10.99", "tunewave", None, None, None),
    ("CLOUDBOX STORAGE 2TB", 25, "9.99", "cloudbox", None, None, None),
    ("NEWSDESK DIGITAL SUBSCRIPTION", 2, "12.00", "newsdesk", None, "2026-08", None),
    ("PODPLAY PREMIUM", 7, "5.99", "podplay", None, None, None),
    ("GAMEVAULT PLUS SUBSCRIPTION", 9, "14.99", "gamevault", None, None, None),
    ("FITPULSE GYM MEMBERSHIP", 1, "39.99", "fitpulse", None, None, None),
    ("MEALKIT FRESH BOX SUBSCRIPTION", 11, "69.00", "mealkit", None, "2026-09", None),
    ("READWELL EBOOKS SUBSCRIPTION", 12, "9.99", "readwell", None, None, ("2026-09", "11.99")),
    ("LINGOLEAP LANGUAGE APP PREMIUM", 13, "12.99", "lingoleap", None, None, None),
    ("PHOTOVAULT CLOUD STORAGE SUBSCRIPTION", 14, "2.99", "photovault", None, None, None),
    ("VPNSHIELD PREMIUM", 15, "6.99", "vpnshield", None, None, None),
    ("SCREENHOUSE STREAMING SUBSCRIPTION", 16, "8.99", "screenhouse", None, None, None),
    ("KIDSTOON STREAMING SUBSCRIPTION", 17, "7.99", "kidstoon", None, None, None),
    ("SPORTSCAST LIVE SUBSCRIPTION", 19, "29.99", "sportscast", "2026-08", None, None),
    ("PASSWORDLY PREMIUM", 20, "3.99", "passwordly", None, None, None),
    ("CALMPATH MEDITATION SUBSCRIPTION", 21, "12.99", "calmpath", None, None, None),
    ("DESIGNLY PRO SUBSCRIPTION", 22, "19.99", "designly", None, None, ("2026-11", "24.99")),
    ("NOTEFLOW PREMIUM", 23, "4.99", "noteflow", None, None, None),
    ("AUDIOTALE AUDIOBOOKS SUBSCRIPTION", 24, "14.95", "audiotale", None, None, None),
    ("VINEYARD CLUB SUBSCRIPTION", 26, "45.00", "vineyard", None, None, None),
    ("PET TREAT BOX SUBSCRIPTION", 27, "29.00", "pettreat", None, None, None),
    ("RAZORDROP SHAVE SUBSCRIPTION", 28, "9.00", "razordrop", None, None, None),
    ("ROASTCRAFT BEANS SUBSCRIPTION", 3, "18.00", "roastcraft", None, None, None),
    ("HOMECAM SECURITY PREMIUM", 4, "10.00", "homecam", None, None, None),
    ("SOCIALPIX PREMIUM", 6, "4.99", "socialpix", None, "2026-07", None),
]


def p11(b: Builder):
    """Subscription-heavy: 26 subscriptions with price changes, cancellations, one new series."""
    c, k = "checking-usd", "credit-card-usd"
    b.semimonthly_pay(c, "ACH DEPOSIT LANTERN MEDIA GROUP PAYROLL", "2650.00")
    b.monthly(c, 1, "ACH DEBIT RIVERSTONE APARTMENTS RENT", "1600.00", series="rent")
    b.monthly(c, 8, "ACH DEBIT STREAMLINE FIBER INTERNET", "65.00", series="internet")
    b.monthly(c, 20, "ACH DEBIT NOVA MOBILE WIRELESS", "55.00", series="mobile")
    for desc, day, amt, series, start, end, change in SUBS:
        b.monthly(k, day, desc, amt, series=series, start=start, end=end, change=change, time="03:10:00")
    b.add(k, D("2026-07-30"), "TAXEASE ANNUAL PLAN", "49.99", kind="expense", recurring="taxease-annual")
    b.weekly(k, 5, GROCERS, 50, 120, skip=0.15)
    b.weekly(k, 4, DINING, 16, 50, time="19:30:00", skip=0.4)
    b.notable_charge(k, "2026-09-11", "GAMEVAULT CONSOLE STORE", "899.00")
    b.duplicate(k, "2026-11-14", "QUICKBITE BURGER", "12.40", t1="12:30:00", t2="12:31:00")
    b.pay_card(k, c)
    b.pending(k, "2026-11-28", "VALUE SUPERMARKET #18", "77.31")


def p12(b: Builder):
    """Debt repayment: two cards, balance transfer, interest charges, minimum payments."""
    c, k1, k2 = "checking-usd", "credit-card-usd", "credit-card-usd-2"
    b.semimonthly_pay(c, "ACH DEPOSIT GRANITE STATE INSURANCE PAYROLL", "2350.00")
    b.monthly(c, 1, "ACH DEBIT OAK HOLLOW APARTMENTS RENT", "1250.00", series="rent")
    b.monthly(c, 10, "ACH DEBIT SUMMIT AUTO FINANCE LOAN PMT", "310.00", series="auto-loan")
    b.monthly(c, 20, "ACH DEBIT NOVA MOBILE WIRELESS", "60.00", series="mobile")
    b.weekly(c, 5, GROCERS, 55, 115, prefix="DEBIT CARD PURCHASE ", skip=0.1)
    b.every_n(c, 9, 4, FUEL, 30, 52, prefix="DEBIT CARD PURCHASE ")
    for day, amt in zip(("2026-06-25", "2026-07-25", "2026-08-25", "2026-09-25", "2026-10-25", "2026-11-25"),
                        ("118.40", "121.05", "64.10", "66.85", "69.30", "71.92")):
        b.add(k1, D(day), "INTEREST CHARGE ON PURCHASES", amt, kind="expense", time="00:01:00")
    t_in = b.add(k1, D("2026-07-10"), f"BALANCE TRANSFER TO CARD {b.mask(k2)}", "4000.00", "CREDIT",
                 kind="internal_transfer", time="10:00:00", lag=0)
    t_out = b.add(k2, D("2026-07-10"), f"BALANCE TRANSFER FROM CARD {b.mask(k1)}", "4000.00", "DEBIT",
                  kind="internal_transfer", time="10:00:00", lag=0)
    b.labels[t_in]["transfer_pair"], b.labels[t_out]["transfer_pair"] = t_out, t_in
    b.add(k2, D("2026-07-10"), "BALANCE TRANSFER FEE", "120.00", kind="fee", time="10:01:00")
    b.add(k2, D("2026-06-14"), "HIGHWAY FUEL STOP", "38.70", kind="expense", time="08:00:00")
    b.monthly(k1, 5, "STREAMFLIX.COM SUBSCRIPTION", "15.49", series="streamflix")
    b.weekly(k1, 4, DINING, 15, 45, time="19:30:00", skip=0.5)
    b.notable_charge(k1, "2026-10-17", "NORTHGATE APPLIANCE STORE", "1045.00")
    b.pay_card(k1, c, mode="fixed", fixed="210.00")
    b.pay_card(k2, c, day=24, mode="fixed", fixed="150.00", skip_months=("2026-06", "2026-07"))
    b.pending(k1, "2026-11-27", "SAKURA RAMEN HOUSE", "28.60")


def p13(b: Builder):
    """High earner and investor: bonus month, brokerage cash account, large one-offs."""
    c, s, k, br = "checking-usd", "savings-usd", "credit-card-usd", "brokerage-cash-usd"
    b.semimonthly_pay(c, "ACH DEPOSIT VERTEX CAPITAL PARTNERS PAYROLL", "7900.00")
    b.add(c, D("2026-10-30"), "ACH DEPOSIT VERTEX CAPITAL PARTNERS BONUS", "24000.00", "CREDIT", kind="income",
          time="06:00:00")
    b.monthly(c, 1, "ACH DEBIT PREMIER HOME MORTGAGE", "4200.00", series="mortgage")
    b.monthly(c, 10, "ACH DEBIT PRESTIGE AUTO FINANCE LOAN PMT", "890.00", series="auto-loan")
    b.monthly(c, 16, "ACH DEBIT HARBORLINE AUTO INSURANCE", "245.00", series="insurance")
    b.monthly(c, 12, "ACH DEBIT CITY POWER AND LIGHT", "0", series="utility-power")
    for r in b.rows:
        if r["description"] == "ACH DEBIT CITY POWER AND LIGHT":
            r["amount"] = str(b.money_between(160, 260))
    for m in MONTHS:
        b.transfer(c, br, day_in(m, 3), "5000.00", series="brokerage-transfer-monthly")
        b.transfer(c, s, day_in(m, 4), "2000.00", series="savings-transfer-monthly")
    b.transfer(c, br, D("2026-11-02"), "15000.00")
    for day, amt in (("2026-06-30", "412.18"), ("2026-09-30", "438.90")):
        b.add(br, D(day), "DIVIDEND INCOME", amt, "CREDIT", kind="income", time="20:00:00")
    b.savings_interest(s)
    everyday(b, k, groceries=(140, 320), dining=(60, 220))
    b.monthly(k, 5, "STREAMFLIX.COM SUBSCRIPTION", "22.99", series="streamflix")
    b.monthly(k, 1, "ELITE ATHLETIC CLUB FITNESS", "189.00", series="athletic-club")
    b.add(k, D("2026-07-12"), "HORIZON AIRLINE", "2400.00", kind="expense")
    b.add(k, D("2026-07-14"), "GRAND HARBOR HOTEL", "1860.00", kind="expense")
    b.notable_charge(k, "2026-09-22", "AURELIA FINE JEWELERS", "6850.00")
    b.duplicate(k, "2026-11-18", "SAKURA SUSHI BAR", "142.60", t1="20:15:00", t2="20:17:00")
    b.pay_card(k, c)
    b.pending(k, "2026-11-28", "GRAND HARBOR HOTEL HOLD", "500.00", status="AUTHORIZATION")
    b.pending(k, "2026-11-27", "BLUE DOOR BISTRO", "184.25")


def p14(b: Builder):
    """Seasonal worker: summer-only income, zero-income months, one checking account."""
    c = "checking-usd"
    d = D("2026-06-05")
    while d <= D("2026-08-28"):
        b.add(c, d, "ACH DEPOSIT COASTLINE RESORTS PAYROLL", b.money_between(620, 910), "CREDIT", kind="income",
              time="06:00:00")
        d += dt.timedelta(days=7)
    b.monthly(c, 1, "ACH DEBIT DUNE VIEW APARTMENTS RENT", "950.00", series="rent")
    b.monthly(c, 19, "ACH DEBIT NOVA MOBILE WIRELESS", "40.00", series="mobile")
    b.monthly(c, 6, "DEBIT CARD PURCHASE STREAMFLIX.COM SUBSCRIPTION", "6.99", series="streamflix")
    b.weekly(c, 5, GROCERS, 35, 95, prefix="DEBIT CARD PURCHASE ", skip=0.1)
    b.weekly(c, 4, DINING, 12, 40, prefix="DEBIT CARD PURCHASE ", time="20:00:00", skip=0.45)
    b.every_n(c, 11, 6, FUEL, 25, 45, prefix="DEBIT CARD PURCHASE ")
    for day in ("2026-09-12", "2026-10-10", "2026-11-07"):
        b.add(c, D(day), "ATM WITHDRAWAL SANDBOX CITY MAIN ST", "100.00", kind="expense", time="17:00:00")
    b.notable_charge(c, "2026-07-11", "DEBIT CARD PURCHASE SURFSIDE BOARD SHOP", "740.00")
    b.add(c, D("2026-11-20"), "OVERDRAFT FEE", "35.00", kind="fee", time="23:50:00")
    b.pending(c, "2026-11-28", "DEBIT CARD PURCHASE GREENGROCER CO-OP", "33.48")


def p15(b: Builder):
    """Healthcare-sensitive: HSA, therapy, psychiatry, pharmacy, clinic visits."""
    c, k, h = "checking-usd", "credit-card-usd", "hsa-usd"
    b.every(c, "2026-06-05", 14, "ACH DEPOSIT BEACON INSURANCE GROUP PAYROLL", "2760.00", series="payroll",
            kind="income", dc="CREDIT", time="06:00:00")
    b.semimonthly_pay(h, "HSA CONTRIBUTION PAYROLL", "150.00", series="hsa-contribution", days=(5, 20))
    b.monthly(c, 1, "ACH DEBIT LINDEN PARK APARTMENTS RENT", "1525.00", series="rent")
    b.monthly(c, 20, "ACH DEBIT NOVA MOBILE WIRELESS", "50.00", series="mobile")
    b.every(h, "2026-06-03", 14, "MINDBRIDGE THERAPY ASSOCIATES", "95.00", series="therapy",
            sensitive="mental_health", time="17:00:00")
    b.monthly(k, 9, "NORTHSHORE PSYCHIATRY GROUP", "180.00", series="psychiatry", sensitive="mental_health")
    b.monthly(k, 11, "GREENLEAF PHARMACY RX", "42.30", series="pharmacy", sensitive="medical")
    for day, amt in (("2026-06-24", "60.00"), ("2026-08-26", "60.00"), ("2026-10-07", "60.00")):
        b.add(h, D(day), "RIVERBEND FAMILY CLINIC", amt, kind="expense", sensitive="medical")
    b.add(k, D("2026-09-30"), "RIVERBEND FAMILY CLINIC", "125.00", kind="expense", sensitive="medical")
    b.notable_charge(h, "2026-08-13", "ST AUGUSTA HOSPITAL OUTPATIENT", "1960.00", sensitive="medical")
    b.refund(k, "2026-10-15", "WELLSPRING PHARMACY RX", "64.20", "2026-10-22", "24.20", sensitive="medical")
    everyday(b, k, fuel=(30, 50))
    b.monthly(k, 5, "STREAMFLIX.COM SUBSCRIPTION", "15.49", series="streamflix")
    b.pay_card(k, c)
    b.pending(h, "2026-11-25", "MINDBRIDGE THERAPY ASSOCIATES", "95.00", sensitive="mental_health")
    b.pending(k, "2026-11-28", "FRESHMART #0412", "86.90")


def p16(b: Builder):
    """Traveller: card spending in euros, pounds and yen, with foreign transaction fees."""
    c, k = "checking-usd", "credit-card-usd"
    b.semimonthly_pay(c, "ACH DEPOSIT SKYBRIDGE CONSULTING PAYROLL", "3600.00")
    b.monthly(c, 1, "ACH DEBIT HARBOR VIEW APARTMENTS RENT", "1900.00", series="rent")
    b.monthly(c, 8, "ACH DEBIT STREAMLINE FIBER INTERNET", "70.00", series="internet")
    b.monthly(c, 20, "ACH DEBIT NOVA MOBILE WIRELESS", "70.00", series="mobile")
    b.monthly(k, 5, "STREAMFLIX.COM SUBSCRIPTION", "15.49", series="streamflix")
    b.monthly(k, 18, "TUNEWAVE MUSIC PREMIUM", "10.99", series="tunewave")
    b.weekly(k, 5, GROCERS, 50, 120, skip=0.3)
    b.weekly(k, 4, DINING, 20, 60, time="19:30:00", skip=0.4)
    b.add(k, D("2026-07-01"), "HORIZON AIRLINE", "1240.00", kind="expense")
    for day, desc, amt in (("2026-07-06", "THAMES VIEW HOTEL LONDON GB", "640.00"),
                           ("2026-07-07", "CAMDEN CAFE LONDON GB", "14.20"),
                           ("2026-07-08", "UNDERGROUND METRO LONDON GB", "36.00"),
                           ("2026-07-09", "PICCADILLY BOOKS LONDON GB", "42.50")):
        b.foreign(k, day, desc, "GBP", amt)
    for day, desc, amt in (("2026-09-14", "HOTEL RIVE GAUCHE PARIS FR", "780.00"),
                           ("2026-09-15", "CAFE DE LA SEINE PARIS FR", "22.40"),
                           ("2026-09-16", "MUSEU PARIS ART FR", "34.00")):
        b.foreign(k, day, desc, "EUR", amt)
    b.notable_charge(k, "2026-10-12", "HOTEL SAKURA TOKYO JP", money(Decimal(270000) * FX_TO_USD["JPY"]),
                     foreign_purchase=True)
    b.rows[-1]["foreignCurrency"], b.rows[-1]["foreignAmount"] = "JPY", "270000"
    b.add(k, D("2026-10-12"), "FOREIGN TRANSACTION FEE HOTEL SAKURA TOKYO JP",
          money(Decimal(270000) * FX_TO_USD["JPY"] * FEE_RATE), kind="fee", foreign_fee=True)
    for day, desc, amt in (("2026-10-13", "RAMEN ALLEY TOKYO JP", "2400"),
                           ("2026-10-14", "METRO RAIL TOKYO JP", "5200"),
                           ("2026-10-15", "DUTY FREE TOKYO JP", "38600")):
        b.foreign(k, day, desc, "JPY", amt)
    b.add(k, D("2026-10-11"), "HORIZON AIRLINE", "1680.00", kind="expense")
    b.pay_card(k, c)
    b.pending(k, "2026-11-28", "VALUE SUPERMARKET #18", "88.12")


def p17(b: Builder):
    """Disputes and fraud: chargebacks, reversed charges, duplicates, a decoy."""
    c, k = "checking-usd", "credit-card-usd"
    b.semimonthly_pay(c, "ACH DEPOSIT IRONWOOD MANUFACTURING PAYROLL", "2450.00")
    b.monthly(c, 1, "ACH DEBIT ASPEN GROVE APARTMENTS RENT", "1350.00", series="rent")
    b.monthly(c, 16, "ACH DEBIT HARBORLINE AUTO INSURANCE", "158.00", series="insurance")
    b.monthly(c, 20, "ACH DEBIT NOVA MOBILE WIRELESS", "55.00", series="mobile")
    everyday(b, k)
    b.monthly(k, 5, "STREAMFLIX.COM SUBSCRIPTION", "15.49", series="streamflix")
    b.notable_charge(k, "2026-09-03", "LUXETRAVEL DEALS ONLINE", "1499.00")
    cb = b.add(k, D("2026-10-02"), "CHARGEBACK CREDIT LUXETRAVEL DEALS ONLINE", "1499.00", "CREDIT",
               ref=b.notable["transactionId"], kind="refund", refund_of=b.notable["transactionId"], time="09:00:00")
    b.labels[b.notable["transactionId"]]["refunded_by"] = cb
    b.refund(k, "2026-07-19", "GADGETZONE ELECTRONICS", "329.99", "2026-08-09", prefix="CHARGEBACK CREDIT ")
    b.refund(k, "2026-08-27", "UNKNOWN MERCHANT ONLINE", "86.40", "2026-09-04", prefix="REVERSAL ")
    b.duplicate(k, "2026-10-10", "NORTHSIDE PIZZA CO", "41.20")
    b.duplicate(k, "2026-11-06", "CITYMART SUPERMARKET", "64.18", t1="18:05:00", t2="18:06:00")
    a, d2 = b.duplicate(k, "2026-11-19", "PIXEL PALACE ELECTRONICS", "249.99", t1="15:30:00", t2="15:31:00")
    rev = b.add(k, D("2026-11-21"), "REVERSAL PIXEL PALACE ELECTRONICS", "249.99", "CREDIT", ref=d2, kind="refund",
                refund_of=d2, time="09:00:00")
    b.labels[d2]["refunded_by"] = rev
    for t in ("08:10:00", "14:25:00"):  # same amount, same merchant, hours apart: not a duplicate
        b.add(k, D("2026-11-09"), "QUICKFUEL #118", "45.00", kind="expense", time=t,
              decoy="same_amount_not_duplicate")
    b.pay_card(k, c)
    b.pending(k, "2026-11-28", "CITYMART SUPERMARKET", "58.73")
    b.pending(c, "2026-11-28", "MOBILE CHECK DEPOSIT", "180.00", dc="CREDIT")


def p18(b: Builder):
    """Incomplete records: a month missing from the card, many pending items, unclassified merchants."""
    c, k = "checking-usd", "credit-card-usd"
    b.semimonthly_pay(c, "ACH DEPOSIT SILVERLAKE FOODS PAYROLL", "2200.00")
    b.monthly(c, 1, "ACH DEBIT FOXGLOVE APARTMENTS RENT", "1275.00", series="rent")
    b.monthly(c, 20, "ACH DEBIT NOVA MOBILE WIRELESS", "50.00", series="mobile")
    b.weekly(c, 6, GROCERS, 40, 95, prefix="DEBIT CARD PURCHASE ", skip=0.2)
    everyday(b, k, fuel=(28, 50), coffee=False)
    b.monthly(c, 5, "DEBIT CARD PURCHASE STREAMFLIX.COM SUBSCRIPTION", "15.49", series="streamflix", time="03:10:00")
    for day, ref, amt in (("2026-06-17", "88214", "23.60"), ("2026-07-23", "88391", "47.15"),
                          ("2026-09-09", "88502", "18.40"), ("2026-11-05", "88733", "31.90")):
        b.add(k, D(day), f"POS PURCHASE REF {ref}", amt, kind="expense", time="16:00:00")
    b.notable_charge(k, "2026-09-19", "POS PURCHASE TERMINAL 4471", "612.40")
    b.pay_card(k, c)
    # The bank's card history is missing August: drop every card row dated in August.
    card = b.accounts[k]["accountId"]
    gone = {r["transactionId"] for r in b.rows
            if r["accountId"] == card and r["transactionTimestamp"].startswith("2026-08")}
    b.rows = [r for r in b.rows if r["transactionId"] not in gone]
    for tid in gone:
        pair = b.labels[tid].get("transfer_pair")
        b.labels.pop(tid)
        if pair and pair in b.labels:
            b.labels[pair].pop("transfer_pair", None)
    for day, desc, amt in (("2026-11-26", "FRESHMART #0412", "73.18"), ("2026-11-27", "LUNA TAQUERIA", "31.40"),
                           ("2026-11-27", "POS PURCHASE REF 88790", "19.99"),
                           ("2026-11-28", "QUICKFUEL #233", "44.02")):
        b.pending(k, day, desc, amt)
    b.pending(k, "2026-11-28", "CEDAR LODGE INN HOTEL HOLD", "175.00", status="AUTHORIZATION")
    b.pending(c, "2026-11-28", "DEBIT CARD PURCHASE VALUE SUPERMARKET #18", "56.70")
    b.pending(c, "2026-11-27", "MOBILE CHECK DEPOSIT", "320.00", dc="CREDIT")


def p19(b: Builder):
    """Remittance sender: hourly wages, regular international transfers, one checking account."""
    c = "checking-usd"
    b.every(c, "2026-06-05", 7, "ACH DEPOSIT BLUEWAVE LOGISTICS PAYROLL", lambda d: b.money_between(540, 690),
            kind="income", dc="CREDIT", time="06:00:00")
    b.monthly(c, 1, "ACH DEBIT SUNRISE COURT APARTMENTS RENT", "1150.00", series="rent")
    b.monthly(c, 3, "GLOBEPAY REMITTANCE TO MX", "400.00", series="remittance")
    b.monthly(c, 3, "GLOBEPAY TRANSFER FEE", "4.99", series="remittance-fee", kind="fee")
    b.monthly(c, 19, "ACH DEBIT NOVA MOBILE WIRELESS", "45.00", series="mobile")
    b.weekly(c, 6, GROCERS, 60, 125, prefix="DEBIT CARD PURCHASE ", skip=0.1)
    b.weekly(c, 3, DINING[:4], 10, 28, prefix="DEBIT CARD PURCHASE ", time="13:00:00", skip=0.5)
    b.every_n(c, 8, 2, ["METRO TRANSIT FARE CARD"], 20, 40, prefix="DEBIT CARD PURCHASE ")
    b.notable_charge(c, "2026-09-18", "GLOBEPAY REMITTANCE TO MX EMERGENCY", "1500.00")
    b.add(c, D("2026-09-18"), "GLOBEPAY EXPRESS FEE", "14.99", kind="fee", time="14:01:00")
    b.pending(c, "2026-11-28", "DEBIT CARD PURCHASE FRESHMART #0412", "68.44")


def p20(b: Builder):
    """Newly separated: legal fees, moving costs, a joint account that closes."""
    c, j = "checking-usd", "joint-checking-usd"
    b.semimonthly_pay(j, "ACH DEPOSIT CRESTVIEW ENGINEERING PAYROLL", "3050.00", end="2026-06")
    b.semimonthly_pay(c, "ACH DEPOSIT CRESTVIEW ENGINEERING PAYROLL", "3050.00", start="2026-07")
    b.monthly(j, 1, "ACH DEBIT HOMESTEAD MORTGAGE", "2100.00", series="mortgage", end="2026-08")
    b.monthly(j, 12, "ACH DEBIT CITY POWER AND LIGHT", "0", series="utility-power", end="2026-09")
    for r in b.rows:
        if r["description"] == "ACH DEBIT CITY POWER AND LIGHT":
            r["amount"] = str(b.money_between(90, 150))
    b.weekly(j, 5, GROCERS, 70, 150, prefix="DEBIT CARD PURCHASE ", end="2026-07-31", skip=0.1)
    b.add(j, D("2026-10-09"), "DEBIT CARD PURCHASE HOMEWARD HOME GOODS", "86.40", kind="expense")
    b.transfer(j, c, D("2026-07-02"), "4000.00")
    b.monthly(c, 1, "ACH DEBIT PARKVIEW LOFTS APARTMENTS RENT", "1680.00", series="rent", start="2026-08")
    b.monthly(c, 20, "ACH DEBIT NOVA MOBILE WIRELESS", "55.00", series="mobile")
    b.monthly(c, 8, "ACH DEBIT STREAMLINE FIBER INTERNET", "60.00", series="internet", start="2026-08")
    b.notable_charge(c, "2026-07-09", "BAXTER AND REID FAMILY LAW LLP RETAINER", "3000.00", sensitive="legal")
    for day, amt in (("2026-08-14", "720.00"), ("2026-09-29", "860.00"), ("2026-11-13", "910.00")):
        b.add(c, D(day), "BAXTER AND REID FAMILY LAW LLP", amt, kind="expense", sensitive="legal")
    b.add(c, D("2026-07-28"), "SWIFTMOVE MOVING CO", "1250.00", kind="expense")
    b.add(c, D("2026-07-30"), "ROADRUNNER TRUCK RENTAL", "189.00", kind="expense")
    b.add(c, D("2026-08-02"), "HOMEWARD HOME GOODS", "642.80", kind="expense")
    b.weekly(c, 6, GROCERS, 45, 110, prefix="DEBIT CARD PURCHASE ", start="2026-08-01", skip=0.1)
    b.weekly(c, 4, DINING, 15, 45, prefix="DEBIT CARD PURCHASE ", time="19:45:00", skip=0.4)
    # The joint account closes: half of what is left moves to the personal account, the rest leaves by
    # cashier's check, and the account ends at zero.
    jid = b.accounts[j]["accountId"]
    bal = Decimal(b.accounts[j]["openingBalance"]) + sum(
        (Decimal(r["amount"]) * (1 if r["debitCreditMemo"] == "CREDIT" else -1)
         for r in b.rows if r["accountId"] == jid and r["amount"] != "PLACEHOLDER"), Decimal(0))
    half = money(bal / 2)
    b.transfer(j, c, D("2026-11-03"), half)
    b.add(j, D("2026-11-03"), "CASHIERS CHECK CLOSING SPLIT", bal - half, kind="expense", time="09:30:00")
    b.pending(c, "2026-11-28", "DEBIT CARD PURCHASE FRESHMART #0412", "58.20")


SPECS = [  # num, builder, title, summary, features, customer, accounts
    (2, p02, "Recent graduate", "Monthly salary, student loan, few transactions",
     ["checking only", "student loan", "few transactions"],
     ("Riley", "Ashdown", "2002-03-19", "Example Court", "Sandbox City", "CA"),
     [CHK]),
    (3, p03, "Gig driver", "Irregular weekly payouts, heavy fuel spending, no savings",
     ["variable income", "fuel", "no savings"],
     ("Casey", "Brightwater", "1993-09-02", "Example Road", "Sandbox City", "CA"),
     [CHK, {**CC, "opening": "380.00", "credit_line": "3500.00"}]),
    (4, p04, "Freelance designer", "Lumpy invoice income, quarterly estimated tax, a late card payment",
     ["lumpy income", "quarterly tax", "late payment"],
     ("Morgan", "Feldspar", "1990-12-07", "Example Terrace", "Sandbox City", "CA"),
     [CHK, SAV, {**CC, "opening": "910.00", "credit_line": "9000.00"}]),
    (5, p05, "Retiree", "Pension and Social Security, medical heavy, few subscriptions",
     ["pension income", "medical heavy", "no card"],
     ("Elliot", "Marchbank", "1956-05-23", "Example Drive", "Sandbox Springs", "AZ"),
     [CHK, {**SAV, "opening": "48000.00"}]),
    (6, p06, "Dual-income family", "Two salaries, childcare, mortgage, many recurring bills",
     ["two checking accounts", "two cards", "childcare", "many bills"],
     ("Taylor", "Okonkwo", "1985-02-14", "Example Avenue", "Sandbox City", "CA"),
     [CHK, {**CHK, "label": "checking-usd-2", "nickname": "Second Checking"}, {**SAV, "opening": "18500.00"},
      {**CC, "opening": "1240.00", "credit_line": "12000.00"},
      {**CC, "label": "credit-card-usd-2", "opening": "560.00", "credit_line": "6000.00",
       "product": "Sandbox Cash Back Card", "nickname": "Cash Back Card"}]),
    (7, p07, "Single parent", "Salary plus child support, overdraft fees, pharmacy, tight cash flow",
     ["child support", "overdraft", "pharmacy", "partial card payments"],
     ("Jamie", "Thornbury", "1989-08-30", "Example Way", "Sandbox City", "CA"),
     [{**CHK, "opening": "640.00"}, {**CC, "opening": "1830.00", "credit_line": "4000.00"}]),
    (8, p08, "Expat in Germany", "Euro salary, US-dollar and euro accounts, card used abroad",
     ["two currencies", "currency conversion", "foreign card spending"],
     ("Avery", "Lindqvist", "1987-11-11", "Example Plaza", "Sandbox City", "CA"),
     [CHK, {"label": "checking-eur", "kind": "checking", "noun": "euro checking account", "currency": "EUR",
            "product": "Sandbox Euro Account", "nickname": "Euro", "opening": "2800.00"},
      {**CC, "opening": "220.00", "credit_line": "7000.00"}]),
    (9, p09, "Small business owner", "Owner draws from a business account, mixed personal and business spending",
     ["business account", "owner draws", "large transfers"],
     ("Drew", "Castellano", "1981-06-04", "Example Boulevard", "Sandbox City", "CA"),
     [{**CHK, "noun": "personal checking account", "nickname": "Personal"},
      {"label": "business-checking-usd", "kind": "checking", "noun": "business checking account",
       "product": "Sandbox Business Checking", "product_code": "BIZ", "nickname": "Business", "opening": "21000.00"},
      {**CC, "opening": "1460.00", "credit_line": "15000.00"}]),
    (10, p10, "Student", "Part-time pay and transfers from a parent, small amounts, many refunds",
     ["small amounts", "parental transfers", "many refunds"],
     ("Sam", "Whitlock", "2005-01-27", "Example Hall", "Sandbox City", "CA"),
     [{**CHK, "opening": "820.00"}, {**CC, "opening": "140.00", "credit_line": "1500.00",
                                     "product": "Sandbox Student Card"}]),
    (11, p11, "Subscription-heavy", "26 subscriptions with price changes and cancellations",
     ["25+ subscriptions", "price changes", "cancellations"],
     ("Quinn", "Halvorsen", "1992-04-08", "Example Circle", "Sandbox City", "CA"),
     [CHK, {**CC, "opening": "720.00", "credit_line": "8000.00"}]),
    (12, p12, "Debt repayment", "Two cards, a balance transfer, interest charges, minimum payments",
     ["balance transfer", "interest charges", "minimum payments"],
     ("Rowan", "Achterberg", "1986-10-19", "Example Parkway", "Sandbox City", "CA"),
     [{**CHK, "opening": "1350.00"}, {**CC, "opening": "6800.00", "credit_line": "9000.00"},
      {**CC, "label": "credit-card-usd-2", "opening": "0.00", "credit_line": "6000.00",
       "product": "Sandbox Balance Transfer Card", "nickname": "Balance Transfer Card"}]),
    (13, p13, "High earner and investor", "Salary plus bonus, brokerage cash account, large one-off purchases",
     ["bonus month", "brokerage cash", "large one-offs"],
     ("Harper", "Vandermeer", "1979-07-16", "Example Heights", "Sandbox Hills", "CA"),
     [{**CHK, "opening": "14500.00"}, {**SAV, "opening": "65000.00"},
      {**CC, "opening": "4380.00", "credit_line": "40000.00", "product": "Sandbox Premier Card"},
      {"label": "brokerage-cash-usd", "kind": "brokerage_cash", "noun": "brokerage cash account",
       "product": "Sandbox Brokerage Cash", "nickname": "Brokerage Cash", "opening": "31000.00"}]),
    (14, p14, "Seasonal worker", "Summer-only income, zero-income months from September",
     ["seasonal income", "zero-income months", "overdraft"],
     ("Kai", "Moreland", "1998-06-21", "Example Pier", "Sandbox Beach", "CA"),
     [{**CHK, "opening": "1100.00"}]),
    (15, p15, "Healthcare-sensitive", "Therapy, psychiatry, pharmacy, and clinic spending, with an HSA",
     ["HSA", "therapy", "pharmacy", "clinic merchants"],
     ("Blake", "Penhallow", "1991-03-03", "Example Gardens", "Sandbox City", "CA"),
     [CHK, {**CC, "opening": "530.00", "credit_line": "6000.00"},
      {"label": "hsa-usd", "kind": "hsa", "noun": "health savings account", "product": "Sandbox HSA",
       "nickname": "HSA", "opening": "2400.00"}]),
    (16, p16, "Traveller", "Card spending in euros, pounds, and yen with foreign transaction fees",
     ["multi-currency card spending", "foreign fees"],
     ("Reese", "Calloway", "1988-09-25", "Example Quay", "Sandbox City", "CA"),
     [CHK, {**CC, "opening": "1120.00", "credit_line": "15000.00", "product": "Sandbox Travel Card"}]),
    (17, p17, "Disputes and fraud", "Chargebacks, reversed charges, duplicate charges, a decoy",
     ["chargebacks", "reversals", "duplicates"],
     ("Logan", "Ferreira", "1984-12-12", "Example Mews", "Sandbox City", "CA"),
     [CHK, {**CC, "opening": "640.00", "credit_line": "8000.00"}]),
    (18, p18, "Incomplete records", "A month missing from the card history, many pending items, unclassified merchants",
     ["missing month", "pending items", "unclassified merchants"],
     ("Emerson", "Blackwood", "1995-05-05", "Example Row", "Sandbox City", "CA"),
     [CHK, {**CC, "opening": "460.00", "credit_line": "5000.00"}]),
    (19, p19, "Remittance sender", "Hourly wages and regular international transfers",
     ["hourly wages", "international transfers", "transfer fees"],
     ("Arden", "Solano", "1990-02-28", "Example Street", "Sandbox City", "CA"),
     [{**CHK, "opening": "950.00"}]),
    (20, p20, "Newly separated", "Legal fees, moving costs, and a joint account that closes",
     ["legal fees", "account closure", "moving costs"],
     ("Parker", "Ellingsworth", "1983-04-17", "Example Commons", "Sandbox City", "CA"),
     [{**CHK, "opening": "2100.00"},
      {"label": "joint-checking-usd", "kind": "checking", "noun": "joint checking account",
       "product": "Sandbox Joint Checking", "nickname": "Joint", "opening": "9600.00", "status": "CLOSED"}]),
]

DEFAULT_OPENING = {"checking": "3200.00", "savings": "12000.00", "card": "640.00", "hsa": "1500.00",
                   "brokerage_cash": "10000.00"}


def build_profile(num: int) -> tuple[dict, dict, dict]:
    if num == 1:
        return profile_one()
    num_, fn, title, summary, features, cust, accts = next(s for s in SPECS if s[0] == num)
    accts = [{**a, "opening": a.get("opening", DEFAULT_OPENING[a["kind"]])} for a in accts]
    b = Builder(num, title, summary, features, customer(num, *cust), accts)
    fn(b)
    return b.build()


def profile_one() -> tuple[dict, dict, dict]:
    """The original Sandbox Bank customer, unchanged (fixture.generate)."""
    source, truth = g1.build()
    nouns = {"sbx-acc-chk-01": ("checking-usd", "checking account"),
             "sbx-acc-sav-01": ("savings-usd", "savings account"),
             "sbx-acc-cc-01": ("credit-card-usd", "credit card"),
             "sbx-acc-eur-01": ("checking-eur", "euro checking account")}
    accounts = [(nouns[a["accountId"]][0], a["accountId"], nouns[a["accountId"]][1], a["accountType"],
                 a["currency"]["currencyCode"], a["status"]) for a in source["accounts"]]
    legal = next(t for t in source["transactions"] if t["description"].endswith("LAW LLP RETAINER"))
    notable = {"account": "credit-card-usd", "date": legal["transactionTimestamp"][:10], "month": "2026-09",
               "amount": legal["amount"], "transactionId": legal["transactionId"], "description": legal["description"]}
    meta = profile_meta(1, "Salaried professional (original customer)",
                        "Semimonthly salary, refund and partial refund, double charge, legal and medical spending",
                        ["refunds", "double charge", "legal and medical", "euro account"],
                        source["customer"], accounts, notable)
    meta["protected_terms"] = ["Jordan", "Quill", "Example Lane", "jordan.quill", "sbx-cust-0001"]
    return source, truth, meta


ALL = [1] + [s[0] for s in SPECS]


def files_for(num: int) -> dict[Path, str]:
    source, truth, meta = build_profile(num)
    d = PROFILES_DIR / f"p{num:02d}"
    return {d / "sandbox_bank.json": g1.dumps(source), d / "ground_truth.json": g1.dumps(truth),
            d / "profile.json": g1.dumps(meta)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if committed profile files differ")
    ap.add_argument("--profile", type=int, action="append", help="only this profile number (repeatable)")
    args = ap.parse_args(argv)
    stale = []
    for num in args.profile or ALL:
        for path, text in files_for(num).items():
            if args.check:
                if not path.exists() or path.read_text() != text:
                    stale.append(str(path.relative_to(PROFILES_DIR.parent)))
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
    if args.check:
        if stale:
            print("stale profile files:", ", ".join(stale), file=sys.stderr)
            return 1
        print("profile files are up to date")
        return 0
    print(f"wrote {len(args.profile or ALL)} profiles to {PROFILES_DIR.relative_to(PROFILES_DIR.parent.parent)}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
