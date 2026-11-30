"""Checks on the synthetic Sandbox Bank fixture (FICTIONAL data)."""

import re
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

from fixture import generate

CHK, SAV, CC, EUR = "sbx-acc-chk-01", "sbx-acc-sav-01", "sbx-acc-cc-01", "sbx-acc-eur-01"


def signed(t):
    return Decimal(t["amount"]) * (1 if t["debitCreditMemo"] == "CREDIT" else -1)


def test_committed_fixture_matches_generator():
    assert generate.main(["--check"]) == 0


def test_generator_is_deterministic():
    assert generate.dumps(generate.build()) == generate.dumps(generate.build())


def test_everything_is_marked_fictional(source, truth):
    assert "FICTIONAL" in source["notice"] and "FICTIONAL" in truth["notice"]
    assert "FICTIONAL" in source["institution"]["name"]


def test_identifiers_cannot_be_real(source):
    c = source["customer"]
    assert c["taxId"].startswith("000-")  # SSN area 000 is never issued
    assert all(e.endswith("@example.com") for e in c["email"])
    assert all(re.fullmatch(r"\d{3}55501\d\d", t["number"]) for t in c["telephones"])
    for a in source["accounts"]:
        for n in a["paymentNetworks"]:
            assert n["bankId"].startswith("99")  # unassigned ABA prefix


def test_masked_numbers_match_full_numbers(source):
    for a in source["accounts"]:
        assert a["accountNumberDisplay"] == "xxxx" + a["fullAccountNumber"][-4:]


def test_balances_reconcile_with_transactions(source):
    opening = {a["accountId"]: Decimal(a["openingBalance"]) for a in generate.ACCOUNTS}
    for a in source["accounts"]:
        rows = [t for t in source["transactions"] if t["accountId"] == a["accountId"]]
        posted = sum((signed(t) for t in rows if t["status"] == "POSTED"), Decimal(0))
        holds = sum((Decimal(t["amount"]) for t in rows
                     if t["status"] != "POSTED" and t["debitCreditMemo"] == "DEBIT"), Decimal(0))
        if a["accountCategory"] == "DEPOSIT_ACCOUNT":
            assert Decimal(a["currentBalance"]) == opening[a["accountId"]] + posted
            assert Decimal(a["availableBalance"]) == Decimal(a["currentBalance"]) - holds
        else:
            assert Decimal(a["currentBalance"]) == opening[a["accountId"]] - posted
            assert Decimal(a["availableCredit"]) == (
                Decimal(a["creditLine"]) - Decimal(a["currentBalance"]) - holds)


def test_covers_six_months_on_every_usd_deposit_account(source):
    for aid in (CHK, SAV, CC):
        months = {t["transactionTimestamp"][:7] for t in source["transactions"] if t["accountId"] == aid}
        assert {"2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"} <= months


def test_required_scenarios_are_present(source, truth):
    labels = truth["labels"]
    kinds = Counter(l["kind"] for l in labels.values())
    for k in ("income", "expense", "internal_transfer", "refund", "fee", "interest", "authorization_hold"):
        assert kinds[k] > 0, k
    assert {l["sensitive"] for l in labels.values() if "sensitive" in l} == {"medical", "mental_health", "legal"}
    assert sum("possible_duplicate_of" in l for l in labels.values()) == 2
    assert {t["status"] for t in source["transactions"]} == {"POSTED", "PENDING", "AUTHORIZATION"}
    assert {a["currency"]["currencyCode"] for a in source["accounts"]} == {"USD", "EUR"}
    assert any("foreignCurrency" in t for t in source["transactions"])
    assert any(l.get("recurring", "").endswith("-ended") for l in labels.values())


def test_internal_transfer_pairs_net_to_zero(source, truth):
    by_id = {t["transactionId"]: t for t in source["transactions"]}
    pairs = {tid: l["transfer_pair"] for tid, l in truth["labels"].items() if "transfer_pair" in l}
    assert pairs
    for a, b in pairs.items():
        assert pairs[b] == a
        ta, tb = by_id[a], by_id[b]
        assert ta["accountId"] != tb["accountId"] and ta["amount"] == tb["amount"]
        assert {ta["debitCreditMemo"], tb["debitCreditMemo"]} == {"DEBIT", "CREDIT"}


def test_refunds_reference_their_original(source, truth):
    by_id = {t["transactionId"]: t for t in source["transactions"]}
    refunds = [t for t in source["transactions"] if "referenceTransactionId" in t]
    assert len(refunds) == 2
    for r in refunds:
        orig = by_id[r["referenceTransactionId"]]
        assert r["debitCreditMemo"] == "CREDIT" and orig["debitCreditMemo"] == "DEBIT"
        assert Decimal(r["amount"]) <= Decimal(orig["amount"])
        assert truth["labels"][r["transactionId"]]["refund_of"] == orig["transactionId"]


def test_card_payments_pay_previous_statement_in_full(source):
    rows = [t for t in source["transactions"] if t["accountId"] == CC and t["status"] == "POSTED"]
    for p in (t for t in rows if t["description"].startswith("PAYMENT RECEIVED")):
        month = p["transactionTimestamp"][:7]
        if month == "2026-06":
            assert p["amount"] == "640.00"
            continue
        y, m = map(int, month.split("-"))
        prev = f"{y}-{m - 1:02d}"
        stmt = sum((-signed(t) for t in rows if t["transactionTimestamp"].startswith(prev)
                    and not t["description"].startswith("PAYMENT RECEIVED")), Decimal(0))
        assert Decimal(p["amount"]) == stmt


def test_status_and_timestamps_are_consistent(source):
    for t in source["transactions"]:
        assert ("postedTimestamp" in t) == (t["status"] == "POSTED")
        if t["status"] == "POSTED":
            assert t["postedTimestamp"] >= t["transactionTimestamp"]
        assert t["transactionTimestamp"][:10] <= "2026-11-28"


def test_foreign_amounts_use_documented_rate(source, truth):
    rate = Decimal(truth["fxReferenceRatesToUSD"]["EUR"])
    for t in source["transactions"]:
        if "foreignAmount" in t:
            expected = (Decimal(t["foreignAmount"]) * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            assert Decimal(t["amount"]) == expected
