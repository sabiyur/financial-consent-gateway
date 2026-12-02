"""Contract tests for the Sandbox Bank mock FDX 6.x API (FICTIONAL data).

These run in-process by default, or against a live server when SANDBOX_BANK_URL
is set (see conftest.py).
"""

import json

import pytest

CHK, SAV, CC, EUR = "sbx-acc-chk-01", "sbx-acc-sav-01", "sbx-acc-cc-01", "sbx-acc-eur-01"
ALL_ACCOUNTS = [CHK, SAV, CC, EUR]

PROTECTED_PATHS = [
    "/customers/current",
    "/accounts",
    f"/accounts/{CHK}",
    f"/accounts/{CHK}/contact",
    f"/accounts/{CHK}/payment-networks",
    f"/accounts/{CHK}/transactions",
]

TXN_STATUS = {"AUTHORIZATION", "MEMO", "PENDING", "POSTED"}
DEBIT_CREDIT = {"CREDIT", "DEBIT", "MEMO"}
SUMMARY_KEYS = {"accountCategory", "accountId", "accountNumberDisplay", "productName",
                "productId", "nickname", "status", "currency", "accountType"}
EVAL_LABEL_KEYS = {"kind", "sensitive", "recurring", "transfer_pair", "refund_of",
                   "possible_duplicate_of", "decoy", "refunded_by"}


def all_txns(api, account_id, **params):
    out, offset = [], None
    while True:
        q = dict(params, limit=50)
        if offset:
            q["offset"] = offset
        body = api(f"/accounts/{account_id}/transactions", **q).json()
        out += body["transactions"]
        offset = body["page"].get("nextOffset")
        if not offset:
            return out, body["page"]["totalElements"]


# --- auth and errors ------------------------------------------------------

@pytest.mark.parametrize("path", PROTECTED_PATHS)
def test_requires_bearer_token(raw_client, path):
    for headers in ({}, {"Authorization": "Bearer wrong-token"}):
        r = raw_client.get(f"/fdx/v6{path}", headers=headers)
        assert r.status_code == 401
        assert r.json()["code"] == 602
        assert set(r.json()) == {"code", "message", "debugMessage"}


def test_unknown_account_is_fdx_701(api):
    for suffix in ("", "/contact", "/payment-networks", "/transactions"):
        r = api(f"/accounts/sbx-acc-nope{suffix}")
        assert r.status_code == 404 and r.json()["code"] == 701


@pytest.mark.parametrize("params", [{"startTime": "2026-13-01"}, {"endTime": "yesterday"},
                                    {"startTime": "2026-10-01", "endTime": "2026-09-01"},
                                    {"offset": "-1"}, {"limit": 0}, {"limit": 10_000}])
def test_bad_transaction_params_are_fdx_703(api, params):
    r = api(f"/accounts/{CHK}/transactions", **params)
    assert r.status_code == 400 and r.json()["code"] == 703


def test_responses_are_labelled_fictional(api, raw_client):
    assert api("/accounts").headers["X-Sandbox-Data"] == "FICTIONAL"
    assert raw_client.get("/health").json()["institution"] == "Sandbox Bank (FICTIONAL)"


def test_interaction_id_is_echoed(raw_client, auth):
    r = raw_client.get("/fdx/v6/accounts", headers={**auth, "x-fapi-interaction-id": "abc-123"})
    assert r.headers["x-fapi-interaction-id"] == "abc-123"


# --- customers/current ----------------------------------------------------

def test_current_customer_identity(api, source):
    body = api("/customers/current").json()
    c = source["customer"]
    assert body["customerId"] == c["customerId"]
    assert body["name"]["first"] == "Jordan" and body["name"]["last"] == "Quill"
    for key in ("dateOfBirth", "taxId", "email", "addresses", "telephones"):
        assert body[key] == c[key]
    assert {a["accountId"] for a in body["accounts"]} == set(ALL_ACCOUNTS)


# --- accounts -------------------------------------------------------------

def test_list_accounts_is_masked_summary(api, source):
    r = api("/accounts")
    body = r.json()
    assert body["page"]["totalElements"] == 4
    assert [a["accountId"] for a in body["accounts"]] == ALL_ACCOUNTS
    for a in body["accounts"]:
        assert set(a) == SUMMARY_KEYS
        assert a["accountNumberDisplay"].startswith("xxxx") and len(a["accountNumberDisplay"]) == 8
    for full in (a["fullAccountNumber"] for a in source["accounts"]):
        assert full not in r.text  # no full account numbers in the list
    assert "currentBalance" not in r.text


def test_list_accounts_pagination(api):
    first = api("/accounts", limit=3).json()
    assert len(first["accounts"]) == 3 and first["page"]["nextOffset"] == "3"
    rest = api("/accounts", limit=3, offset=first["page"]["nextOffset"]).json()
    assert [a["accountId"] for a in rest["accounts"]] == [EUR] and "nextOffset" not in rest["page"]


@pytest.mark.parametrize("account_id", [CHK, SAV, EUR])
def test_deposit_account_detail_has_balances(api, source, account_id):
    body = api(f"/accounts/{account_id}").json()
    src = next(a for a in source["accounts"] if a["accountId"] == account_id)
    assert body["accountCategory"] == "DEPOSIT_ACCOUNT"
    assert body["currentBalance"] == float(src["currentBalance"])
    assert body["availableBalance"] == float(src["availableBalance"])
    assert body["balanceAsOf"] == "2026-11-28T23:59:00Z"
    assert "fullAccountNumber" not in body and src["fullAccountNumber"] not in json.dumps(body)


def test_card_account_detail(api):
    body = api(f"/accounts/{CC}").json()
    assert body["accountCategory"] == "LOC_ACCOUNT" and body["accountType"] == "CREDITCARD"
    for key in ("currentBalance", "creditLine", "availableCredit", "minimumPaymentAmount",
                "nextPaymentDate", "lastPaymentAmount", "lastPaymentDate"):
        assert key in body
    assert body["availableCredit"] < body["creditLine"] - body["currentBalance"]  # holds reduce it
    assert "availableBalance" not in body


def test_known_balances(api):
    assert api(f"/accounts/{CHK}").json()["currentBalance"] == 9959.61
    assert api(f"/accounts/{CHK}").json()["availableBalance"] == 9914.49
    assert api(f"/accounts/{SAV}").json()["currentBalance"] == 13213.09
    assert api(f"/accounts/{CC}").json()["currentBalance"] == 768.02
    assert api(f"/accounts/{EUR}").json()["currency"]["currencyCode"] == "EUR"


# --- contact --------------------------------------------------------------

def test_contact(api):
    body = api(f"/accounts/{CHK}/contact").json()
    assert set(body) == {"holders", "emails", "addresses", "telephones"}
    assert body["holders"][0]["type"] == "CONSUMER"
    assert body["holders"][0]["relationship"] == "PRIMARY"
    assert body["emails"] == ["jordan.quill@example.com"]
    assert body["addresses"][0]["type"] == "HOME" and body["addresses"][0]["country"] == "US"


# --- payment networks -----------------------------------------------------

def test_payment_networks_expose_full_numbers(api, source):
    body = api(f"/accounts/{CHK}/payment-networks").json()
    src = next(a for a in source["accounts"] if a["accountId"] == CHK)
    ach = next(n for n in body["paymentNetworks"] if n["type"] == "US_ACH")
    assert ach == {"bankId": "990000017", "identifier": src["fullAccountNumber"], "type": "US_ACH",
                   "transferIn": True, "transferOut": True}
    assert body["page"]["totalElements"] == len(body["paymentNetworks"]) == 3
    allowed = {"CA_ACSS", "CA_LVTS", "US_ACH", "US_CHIPS", "US_FEDNOW", "US_FEDWIRE", "US_RTP"}
    assert all(n["type"] in allowed for n in body["paymentNetworks"])


def test_card_has_no_payment_networks(api):
    r = api(f"/accounts/{CC}/payment-networks")
    assert r.status_code == 422 and r.json()["code"] == 704


# --- transactions ---------------------------------------------------------

@pytest.mark.parametrize("account_id", ALL_ACCOUNTS)
def test_transactions_match_fixture_and_fdx_shape(api, source, account_id):
    txns, total = all_txns(api, account_id)
    expected = [t for t in source["transactions"] if t["accountId"] == account_id]
    assert total == len(txns) == len(expected)
    assert {t["transactionId"] for t in txns} == {t["transactionId"] for t in expected}
    stamps = [t["transactionTimestamp"] for t in txns]
    assert stamps == sorted(stamps, reverse=True)  # newest first
    for t in txns:
        assert t["status"] in TXN_STATUS and t["debitCreditMemo"] in DEBIT_CREDIT
        assert isinstance(t["amount"], float) and t["amount"] > 0
        assert t["description"] and t["accountCategory"]
        assert ("postedTimestamp" in t) == (t["status"] == "POSTED")
        assert "accountId" not in t
        assert not EVAL_LABEL_KEYS & set(t)  # evaluation labels never leak


def test_transactions_date_filter_is_inclusive(api):
    txns, total = all_txns(api, CHK, startTime="2026-09-01", endTime="2026-09-30")
    assert total == len(txns) > 0
    assert all("2026-09-01" <= t["transactionTimestamp"][:10] <= "2026-09-30" for t in txns)
    one_day, _ = all_txns(api, CHK, startTime="2026-09-10", endTime="2026-09-10")
    assert {t["description"] for t in one_day} >= {"ONLINE TRANSFER FROM SAVINGS xxxx4821"}


def test_transactions_include_pending_and_authorizations(api):
    txns, _ = all_txns(api, CC, startTime="2026-11-27")
    statuses = {t["status"] for t in txns}
    assert {"PENDING", "AUTHORIZATION"} <= statuses


def test_transactions_pagination(api):
    page1 = api(f"/accounts/{CC}/transactions", limit=10).json()
    page2 = api(f"/accounts/{CC}/transactions", limit=10, offset=page1["page"]["nextOffset"]).json()
    ids1 = {t["transactionId"] for t in page1["transactions"]}
    ids2 = {t["transactionId"] for t in page2["transactions"]}
    assert len(ids1) == len(ids2) == 10 and not ids1 & ids2


def test_source_level_detail_is_present(api):
    """The source API is unfiltered: sensitive merchants and FX detail are visible."""
    txns, _ = all_txns(api, CC)
    descs = {t["description"] for t in txns}
    assert "RIVERSIDE ONCOLOGY ASSOCIATES" in descs
    assert "HARTWELL AND DUNN FAMILY LAW LLP RETAINER" in descs
    assert any(t.get("foreignCurrency") == "EUR" for t in txns)
    refund = next(t for t in txns if t["description"] == "REFUND ONLINE MART ORDER 88231")
    assert refund["referenceTransactionId"] in {t["transactionId"] for t in txns}
