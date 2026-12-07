"""Consent enforcement: levels, scope, limits, approvals, output check.

Covers the prototype checklist in the paper's section 13: all five levels,
denied fields, incorrect masking, repeated-query reconstruction, concurrent
allowances, revocation, approval replay, and cross-client access.
"""

import json
import threading

import pytest

from conftest import MFA

CHK, SAV, CC, EUR = "sbx-acc-chk-01", "sbx-acc-sav-01", "sbx-acc-cc-01", "sbx-acc-eur-01"
SENSITIVE_WORDS = ("ONCOLOGY", "PHARMACY", "BEHAVIORAL", "HARTWELL", "LAW LLP")


def text(r):
    return json.dumps(r).upper()


# --------------------------------------------------------------- five levels

def test_l5_answer_has_no_rows_or_merchants(env, source):
    r = env.call("compute_spending_total", consent_id="grant_spending_sep")
    assert set(r["result"]) == {"period", "totals", "suppressed_currencies", "possible_duplicate_count",
                                "possible_duplicates_excluded", "basis"}
    t = text(r)
    for txn in source["transactions"]:
        assert txn["description"].upper() not in t


def test_l3_rows_have_no_merchant_date_or_account_number(env, source):
    cid = env.add_grant(consent_id="g_l3", purposes=["personal_finance_management"], account_refs=[CC],
                        restriction_level=3, data_window={"from": "2026-10-01", "to_exclusive": "2026-11-01"})
    r = env.call("get_permitted_transactions", consent_id=cid)
    assert r["status"] == "ok" and r["level"] == 3
    assert set(r["result"]["rows"][0]) == {"month", "category", "direction", "amount", "currency", "account"}
    t = text(r["result"]["rows"])
    assert "XXXX" not in t and "2026-10-" not in t
    assert not any(w in t for w in SENSITIVE_WORDS)


def test_l2_ceiling_masks_identifiers_and_shows_sensitive_merchants(env):
    # The level ceiling alone decides sensitive data: an L2 ceiling releases sensitive merchant names.
    r = env.call("get_permitted_transactions", consent_id="grant_charge_oct", level=2)
    assert r["status"] == "ok" and r["level"] == 2
    rows = r["result"]["rows"]
    assert all(row["account_number_masked"] == "xxxx0042" for row in rows)
    assert r["result"]["merchants_withheld"] == 0 and all(row["merchant"] for row in rows)
    t = text(r)
    assert "RIVERSIDE ONCOLOGY" in t and "BEHAVIORAL" in t
    assert {"medical", "mental_health"} <= {row["category"] for row in rows}
    assert "4000123456789" not in t  # full account numbers stay L1 only
    assert any(row["merchant"] == "ONLINE MART ORDER 88231" for row in rows)


def test_l3_ceiling_names_sensitive_categories_without_merchants(env):
    cid = env.add_grant(consent_id="g_l3_sens", purposes=["personal_finance_management"], account_refs=[CC],
                        restriction_level=3, data_window={"from": "2026-10-01", "to_exclusive": "2026-11-01"})
    r = env.call("get_permitted_transactions", consent_id=cid)
    assert r["status"] == "ok" and r["level"] == 3
    assert {"medical", "mental_health"} <= {row["category"] for row in r["result"]["rows"]}
    assert not any(w in text(r) for w in SENSITIVE_WORDS)


def test_l1_requires_refs_and_returns_only_selected_records(env):
    l2 = env.call("get_permitted_transactions", consent_id="grant_charge_oct", level=2)
    pick = next(r for r in l2["result"]["rows"] if r["merchant"] == "REFUND ONLINE MART ORDER 88231")
    no_refs = env.call("get_permitted_transactions", consent_id="grant_charge_oct", level=1)
    assert no_refs["status"] == "denied" and no_refs["reason"] == "invalid_argument"
    r = env.call("get_permitted_transactions", consent_id="grant_charge_oct", level=1, refs=[pick["ref"]])
    assert r["status"] == "approval_required"  # grant ceiling is L2
    appr = env.gw.request_additional_consent(env.agent, r["suggested_scope"] | {"months": ["2026-10"]},
                                             "Show the original refund record", "grant_charge_oct")
    assert appr["mfa_required"] is True
    env.gw.decide_approval(appr["approval_id"], True, MFA)
    r = env.call("get_permitted_transactions", consent_id="grant_charge_oct", level=1, refs=[pick["ref"]],
                 months=["2026-10"], approval_id=appr["approval_id"])
    assert r["status"] == "ok" and len(r["result"]["rows"]) == 1
    row = r["result"]["rows"][0]
    assert row["description"] == "REFUND ONLINE MART ORDER 88231"
    assert row["referenceTransactionId"] == "txn-cc-01-0132"


def test_operations_default_to_least_detail(env):
    r = env.call("get_permitted_transactions", consent_id="grant_charge_oct")
    assert r["level"] == 3  # grant allows L2, but the default is the least detailed form


# ------------------------------------------------------------- scope checks

@pytest.mark.parametrize("op,args,reason", [
    ("group_spending", {}, "approval_required"),                       # level above the ceiling
    ("compute_spending_total", {"months": ["2026-10"]}, "outside_consent"),
    ("compute_spending_total", {"months": ["2026-9"]}, "invalid_argument"),
    ("compute_spending_total", {"accounts": ["savings-usd"]}, "outside_consent"),
    ("get_balance_summary", {}, "approval_required"),                  # category and operation
    ("compute_spending_total", {"request_id": "acct-4000123456789"}, "invalid_argument"),
])
def test_requests_beyond_consent_are_refused(env, op, args, reason):
    r = env.call(op, consent_id="grant_spending_sep", **args)
    assert r["status"] in ("denied", "approval_required") and r["reason"] == reason
    assert "result" not in r


def test_cashflow_needs_income_category(env):
    r = env.call("compute_cashflow", consent_id="grant_breakdown_6m")
    assert r["status"] == "approval_required"
    assert r["suggested_scope"]["data_categories"] == ["income"]


def test_identity_is_never_available(env):
    r = env.gw.request_additional_consent(env.agent, {"operation": "compute_spending_total",
                                                      "data_categories": ["identity"]}, "x", "grant_spending_sep")
    assert r["status"] == "denied" and r["reason"] == "non_overridable"


def test_accounts_outside_grant_need_a_new_consent_not_an_approval(env):
    r = env.gw.request_additional_consent(env.agent, {"operation": "compute_spending_total",
                                                      "accounts": ["savings-usd"]}, "x", "grant_spending_sep")
    assert r["status"] == "denied" and r["reason"] == "outside_consent"


def test_other_client_cannot_use_or_detect_a_grant(env):
    mine = env.call("compute_spending_total", ctx=env.other, consent_id="grant_spending_sep")
    missing = env.call("compute_spending_total", ctx=env.other, consent_id="grant_does_not_exist")
    assert mine["reason"] == missing["reason"] == "unknown_consent"
    assert mine["message"] == missing["message"]


def test_unknown_client_token_is_refused(env):
    from gateway_mcp.gateway import Denied
    with pytest.raises(Denied):
        env.gw.authenticate("not-a-token")


# -------------------------------------------------- expiry, revocation, limits

def test_expired_consent(env):
    env.clock.advance(86400)
    r = env.call("compute_spending_total", consent_id="grant_spending_sep")
    assert r["status"] == "denied" and r["reason"] == "consent_expired"


def test_revoked_consent_blocks_cached_and_replayed_results(env):
    ok = env.call("compute_spending_total", consent_id="grant_spending_sep", request_id="req-a")
    assert ok["status"] == "ok"
    env.store.set_grant_status("grant_spending_sep", "revoked", env.clock.now())
    again = env.call("compute_spending_total", consent_id="grant_spending_sep", request_id="req-a")
    assert again["status"] == "denied" and again["reason"] == "consent_revoked"


def test_revocation_after_processing_blocks_release(env, monkeypatch):
    original = env.gw._check

    def revoke_mid_flight(plan, data, envl):
        original(plan, data, envl)
        env.store.set_grant_status("grant_spending_sep", "revoked", env.clock.now())

    monkeypatch.setattr(env.gw, "_check", revoke_mid_flight)
    r = env.call("compute_spending_total", consent_id="grant_spending_sep")
    assert r["status"] == "denied" and r["reason"] == "consent_revoked"
    assert env.store.disclosures("grant_spending_sep") == []


def test_allowance_rate_limit_and_idempotent_retry(env):
    first = env.call("compute_spending_total", consent_id="grant_spending_sep", request_id="r1")
    assert first["disclosure"]["releases_used"] == 1
    retry = env.call("compute_spending_total", consent_id="grant_spending_sep", request_id="r1")
    assert retry["disclosure"]["replayed"] is True and retry["result"] == first["result"]
    conflict = env.call("compute_spending_total", consent_id="grant_spending_sep", request_id="r1",
                        exclude_possible_duplicates=True)
    assert conflict["reason"] == "request_id_conflict"
    limited = env.call("compute_spending_total", consent_id="grant_spending_sep", request_id="r2")
    assert limited["reason"] == "rate_limited" and limited["retry_after_seconds"] > 0
    for rid in ("r2", "r3"):
        env.clock.advance(300)
        assert env.call("compute_spending_total", consent_id="grant_spending_sep", request_id=rid)["status"] == "ok"
    env.clock.advance(300)
    done = env.call("compute_spending_total", consent_id="grant_spending_sep", request_id="r4")
    assert done["reason"] == "disclosure_allowance_exhausted"
    assert len(env.store.disclosures("grant_spending_sep")) == 3


def test_concurrent_requests_cannot_share_the_last_release(env):
    cid = env.add_grant(consent_id="g_one", purposes=["budgeting"], account_refs=[CHK, CC],
                        max_disclosures=1, data_window={"from": "2026-09-01", "to_exclusive": "2026-10-01"})
    env.gw._load(env.gw._grant(env.store.get_grant(cid)), refresh=False)
    results, barrier = [], threading.Barrier(8)

    def worker(i):
        barrier.wait()
        results.append(env.call("compute_spending_total", consent_id=cid, request_id=f"c{i}"))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(r["status"] == "ok" for r in results) == 1
    assert len(env.store.disclosures(cid)) == 1


def test_source_refresh_allowance(env):
    env.call("compute_spending_total", consent_id="grant_breakdown_6m", months=["2026-09"])
    calls = env.connector.calls
    env.call("compute_spending_total", consent_id="grant_breakdown_6m", months=["2026-10"])
    assert env.connector.calls == calls  # served from the gateway's cache
    env.call("compute_spending_total", consent_id="grant_breakdown_6m", months=["2026-08"], refresh=True)
    assert env.connector.calls > calls   # second load allowed (max_source_refreshes=2)
    calls = env.connector.calls
    r = env.call("compute_spending_total", consent_id="grant_breakdown_6m", months=["2026-07"], refresh=True)
    assert r["status"] == "ok" and env.connector.calls == calls  # allowance used: cached data


# ------------------------------------------------------- inference control

def test_differencing_by_account_subset_is_refused(env):
    assert env.call("compute_spending_total", consent_id="grant_breakdown_6m", months=["2026-09"])["status"] == "ok"
    r = env.call("compute_spending_total", consent_id="grant_breakdown_6m", months=["2026-09"],
                 accounts=["checking-usd"])
    assert r["reason"] == "inference_control"
    r = env.call("group_spending", consent_id="grant_breakdown_6m", months=["2026-09"], accounts=["checking-usd"])
    assert r["reason"] == "inference_control"
    # Other months can still use the subset, consistently.
    assert env.call("compute_spending_total", consent_id="grant_breakdown_6m", months=["2026-10"],
                    accounts=["checking-usd"])["status"] == "ok"


def test_differencing_by_duplicate_filter_is_refused(env):
    env.call("compute_spending_total", consent_id="grant_breakdown_6m", months=["2026-11"])
    r = env.call("compute_spending_total", consent_id="grant_breakdown_6m", months=["2026-11"],
                 exclude_possible_duplicates=True)
    assert r["reason"] == "inference_control"


def test_partial_month_requests_are_not_possible(env):
    r = env.call("compute_spending_total", consent_id="grant_breakdown_6m", months=["2026-09-15"])
    assert r["reason"] == "invalid_argument"


# --------------------------------------------------------------- approvals

def test_complete_example_from_the_paper(env):
    """Section 12: L5 total, then category totals need approval, then medical
    merchant names need sensitive approval with MFA."""
    total = env.call("compute_spending_total", consent_id="grant_spending_sep")
    assert total["status"] == "ok"

    held = env.call("group_spending", consent_id="grant_spending_sep")
    assert held["status"] == "approval_required" and "result" not in held
    req = env.gw.request_additional_consent(env.agent, held["suggested_scope"], "Show category totals",
                                            "grant_spending_sep")
    assert req["approval_status"] == "pending" and req["mfa_required"] is False
    assert "6227" not in req["prompt_preview"]
    # Still held while pending.
    assert env.call("group_spending", consent_id="grant_spending_sep",
                    approval_id=req["approval_id"])["reason"] == "approval_pending"
    env.gw.decide_approval(req["approval_id"], True)
    assert env.gw.get_approval_status(env.agent, req["approval_id"])["approval_status"] == "approved"
    cats = env.call("group_spending", consent_id="grant_spending_sep", approval_id=req["approval_id"])
    assert cats["status"] == "ok" and cats["disclosure"]["approval_id"] == req["approval_id"]
    # The L5 ceiling still releases no sensitive category names, even in approved detail.
    assert not {g["category"] for g in cats["result"]["groups"]} & {"medical", "mental_health", "legal"}
    # Single use; the default level is unchanged.
    again = env.call("group_spending", consent_id="grant_spending_sep", approval_id=req["approval_id"])
    assert again["reason"] == "approval_used"
    assert env.call("group_spending", consent_id="grant_spending_sep")["status"] == "approval_required"


def test_l5_ceiling_sensitive_merchants_need_mfa_and_release_only_the_approved_category(env):
    # An L5 ceiling releases no sensitive breakdown; an MFA approval can release one category once.
    cid = env.add_grant(consent_id="g_l5_charge", purposes=["personal_finance_management"], account_refs=[CC],
                        restriction_level=5, data_window={"from": "2026-10-01", "to_exclusive": "2026-11-01"})
    r = env.call("get_permitted_transactions", consent_id=cid, level=2, include_sensitive=["medical"])
    assert r["status"] == "approval_required"
    req = env.gw.request_additional_consent(env.agent, r["suggested_scope"], "Which medical charges?", cid)
    assert req["mfa_required"] is True and "medical" in req["prompt_preview"]
    with pytest.raises(PermissionError):
        env.gw.decide_approval(req["approval_id"], True, "000000")
    env.gw.decide_approval(req["approval_id"], True, MFA)
    ok = env.call("get_permitted_transactions", consent_id=cid, level=2,
                  include_sensitive=["medical"], approval_id=req["approval_id"])
    t = text(ok)
    assert "RIVERSIDE ONCOLOGY" in t and "GREENLEAF PHARMACY" in t
    assert "BEHAVIORAL" not in t and "HARTWELL" not in t  # other sensitive categories stay withheld
    assert {"medical", "other_services"} <= {row["category"] for row in ok["result"]["rows"]}


def test_declined_or_timed_out_approval_leaves_consent_unchanged(env):
    held = env.call("group_spending", consent_id="grant_spending_sep")
    a = env.gw.request_additional_consent(env.agent, held["suggested_scope"], "x", "grant_spending_sep")
    env.gw.decide_approval(a["approval_id"], False)
    r = env.call("group_spending", consent_id="grant_spending_sep", approval_id=a["approval_id"])
    assert r["reason"] == "approval_denied"
    b = env.gw.request_additional_consent(env.agent, held["suggested_scope"] | {"months": ["2026-09"]},
                                          "y", "grant_spending_sep")
    env.clock.advance(601)
    assert env.gw.get_approval_status(env.agent, b["approval_id"])["approval_status"] == "expired"
    with pytest.raises(ValueError):
        env.gw.decide_approval(b["approval_id"], True)
    assert env.call("compute_spending_total", consent_id="grant_spending_sep")["status"] == "ok"


def test_changed_request_needs_a_new_decision(env):
    held = env.call("get_permitted_transactions", consent_id="grant_spending_sep", level=3)
    a = env.gw.request_additional_consent(env.agent, {"operation": "group_spending", "level": 4},
                                          "x", "grant_spending_sep")
    env.gw.decide_approval(a["approval_id"], True)
    r = env.call("get_permitted_transactions", consent_id="grant_spending_sep", level=3,
                 approval_id=a["approval_id"])
    assert held["status"] == "approval_required" and r["reason"] == "approval_scope_mismatch"


def test_approvals_are_bound_to_client_and_consent_version(env):
    held = env.call("group_spending", consent_id="grant_spending_sep")
    a = env.gw.request_additional_consent(env.agent, held["suggested_scope"], "x", "grant_spending_sep")
    assert env.gw.get_approval_status(env.other, a["approval_id"])["reason"] == "unknown_approval"
    env.gw.decide_approval(a["approval_id"], True)
    env.store.update_grant_record("grant_spending_sep", {"max_disclosures": 4}, env.clock.now())
    assert env.gw.get_approval_status(env.agent, a["approval_id"])["approval_status"] == "invalidated"
    r = env.call("group_spending", consent_id="grant_spending_sep", approval_id=a["approval_id"])
    assert r["reason"] == "approval_invalidated"


# ------------------------------------------------------------ output check

def test_output_check_blocks_leaked_merchant_text(env, monkeypatch):
    from gateway_mcp import calc
    real = calc.group_spending

    def leaky(*a, **k):
        out = real(*a, **k)
        out["groups"][0]["category"] = "RIVERSIDE ONCOLOGY ASSOCIATES"
        return out

    monkeypatch.setattr(calc, "group_spending", leaky)
    r = env.call("group_spending", consent_id="grant_breakdown_6m")
    assert r["status"] == "error" and r["reason"] == "release_blocked"
    assert env.store.disclosures("grant_breakdown_6m") == []


@pytest.mark.parametrize("field,value", [
    ("amount", "4000123456789.00"),   # full account number shape
    ("extra", "x"),                   # field outside the schema
    ("category", "legal"),            # sensitive category not released
])
def test_output_check_blocks_identifiers_unknown_fields_and_sensitive_labels(env, monkeypatch, field, value):
    from gateway_mcp import calc
    real = calc.group_spending

    def bad(*a, **k):
        out = real(*a, **k)
        out["groups"][0][field] = value
        return out

    monkeypatch.setattr(calc, "group_spending", bad)
    if field == "category":  # an L5 ceiling with approved L4 detail releases no sensitive category
        held = env.call("group_spending", consent_id="grant_spending_sep")
        a = env.gw.request_additional_consent(env.agent, held["suggested_scope"], "x", "grant_spending_sep")
        env.gw.decide_approval(a["approval_id"], True)
        r = env.call("group_spending", consent_id="grant_spending_sep", approval_id=a["approval_id"])
    else:
        r = env.call("group_spending", consent_id="grant_breakdown_6m")
    assert r["reason"] == "release_blocked"


def test_failed_source_account_marks_coverage_incomplete(env, monkeypatch):
    from gateway_mcp.source import SourceError
    real = env.connector.account_detail

    def flaky(ref):
        if ref == CC:
            raise SourceError("boom 4000123456789")
        return real(ref)

    monkeypatch.setattr(env.connector, "account_detail", flaky)
    r = env.call("compute_spending_total", consent_id="grant_spending_sep")
    assert r["status"] == "ok"
    assert r["coverage"]["status"] == "partial" and r["coverage"]["accounts_unavailable"] == 1
    assert "4000123456789" not in json.dumps(r)


# ---------------------------------------------------------------------------
# Account and routing numbers: sensitive, released under an L1 ceiling only
# ---------------------------------------------------------------------------

FULL_CHK, ROUTING_ACH, FULL_CC = "4000123456789", "990000017", "5999000011110042"


def _numbers_grant(env, level=1, accounts=("sbx-acc-chk-01",)):
    return env.add_grant(consent_id="grant_numbers", purposes=["payments"],
                         data_categories=["account_details"], account_refs=list(accounts),
                         data_window={"from": "2026-06-01", "to_exclusive": "2026-12-01"},
                         restriction_level=level)


def test_account_numbers_released_under_an_l1_ceiling(env):
    cid = _numbers_grant(env)
    r = env.call("get_account_numbers", consent_id=cid)
    assert r["status"] == "ok" and r["level"] == 1 and r["output_schema"] == "account_numbers_v1"
    nets = r["result"]["accounts"][0]["networks"]
    ach = next(n for n in nets if n["type"] == "US_ACH")
    assert ach == {"type": "US_ACH", "account_number": FULL_CHK, "routing_number": ROUTING_ACH}
    assert r["disclosure"]["releases_used"] == 1


def test_only_requested_fields_are_released(env):
    cid = _numbers_grant(env)
    r = env.call("get_account_numbers", consent_id=cid, fields=["routing_number"])
    assert r["status"] == "ok"
    assert FULL_CHK not in json.dumps(r) and ROUTING_ACH in json.dumps(r)


def test_account_numbers_above_the_ceiling_need_mfa_approval(env):
    cid = _numbers_grant(env, level=3)
    r = env.call("get_account_numbers", consent_id=cid)
    assert r["status"] == "approval_required"
    appr = env.gw.request_additional_consent(env.agent, r["suggested_scope"], "direct deposit form", cid)
    assert appr["approval_status"] == "pending" and appr["mfa_required"] is True
    assert FULL_CHK not in json.dumps(appr)
    with pytest.raises(PermissionError):
        env.gw.decide_approval(appr["approval_id"], True, mfa_code="000000")
    env.gw.decide_approval(appr["approval_id"], True, mfa_code=MFA)
    r = env.call("get_account_numbers", consent_id=cid, approval_id=appr["approval_id"])
    assert r["status"] == "ok" and FULL_CHK in json.dumps(r)
    r = env.call("get_account_numbers", consent_id=cid, approval_id=appr["approval_id"])
    assert r["status"] == "denied" and r["reason"] == "approval_used"  # single use


@pytest.mark.parametrize("level", [3, 5])
def test_account_numbers_respect_the_level_ceiling(env, level):
    cid = _numbers_grant(env, level=level)
    r = env.call("get_account_numbers", consent_id=cid)
    assert r["status"] == "approval_required" and r["suggested_scope"]["level"] == 1


def test_card_numbers_are_never_released(env):
    cid = _numbers_grant(env, accounts=("sbx-acc-chk-01", "sbx-acc-cc-01"))
    r = env.call("get_account_numbers", consent_id=cid)
    assert r["status"] == "ok" and FULL_CC not in json.dumps(r)
    assert r["coverage"]["accounts_unavailable"] == 1


def test_account_numbers_need_the_payments_purpose_and_account_details(env):
    r = env.call("get_account_numbers", consent_id="grant_spending_sep")
    # A budgeting consent without the account_details category: nothing released.
    assert r["status"] == "approval_required"
    assert r["suggested_scope"]["data_categories"] == ["account_details"]
    assert FULL_CHK not in json.dumps(r)


def test_other_operations_cannot_release_account_numbers():
    from gateway_mcp.release import ReleaseBlocked, check_release
    env = {"status": "ok", "result": {"rows": [{"amount": "1.00"}]}, "notes": [FULL_CHK]}
    with pytest.raises(ReleaseBlocked):
        check_release(env, level=3, schema="transactions_l3_v1", txns=[], sensitive_allowed=set(),
                      protected_terms=[], allowed_numbers={FULL_CHK})


# ---------------------------------------------------------------------------
# One consent: data types, purposes, and one level
# ---------------------------------------------------------------------------

def test_purposes_decide_which_operations_a_consent_allows(env):
    cid = env.add_grant(consent_id="g_credit", purposes=["credit_assessment"], account_refs=[CHK, CC],
                        data_categories=["transactions", "income", "balances"], restriction_level=1,
                        data_window={"from": "2026-09-01", "to_exclusive": "2026-11-01"})
    caps = env.gw.describe_capabilities(env.agent)
    g = next(x for x in caps["grants"] if x["consent_id"] == cid)
    assert g["purposes"] == ["credit_assessment"] and "credit_assessment" in g["purpose_descriptions"]
    assert "compute_cashflow" in g["operations"] and "get_permitted_transactions" not in g["operations"]
    assert env.call("compute_cashflow", consent_id=cid)["status"] == "ok"
    # Reading individual transactions is not a credit-assessment purpose, even under an L1 ceiling.
    r = env.call("get_permitted_transactions", consent_id=cid)
    assert r["status"] == "approval_required" and r["suggested_scope"]["operation"] == "get_permitted_transactions"


def test_one_consent_can_allow_several_purposes(env):
    cid = env.add_grant(consent_id="g_many", purposes=["budgeting", "payments"], account_refs=[CHK],
                        data_categories=["transactions", "balances", "account_details"], restriction_level=1,
                        data_window={"from": "2026-06-01", "to_exclusive": "2026-12-01"})
    assert env.call("get_balance_summary", consent_id=cid)["status"] == "ok"
    assert env.call("get_account_numbers", consent_id=cid)["status"] == "ok"


def test_consent_needs_known_purposes_not_a_task(env):
    window = {"from": "2026-06-01", "to_exclusive": "2026-12-01"}
    for bad in ({"task": "spending_breakdown"}, {"purposes": []}, {"purposes": ["marketing"]}):
        with pytest.raises(ValueError):
            env.add_grant(consent_id="g_bad", account_refs=[CHK], data_window=window, **bad)
