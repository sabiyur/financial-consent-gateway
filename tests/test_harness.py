"""The workload harness: every case runs, exposure is measured from returned
data, and the committed results/scripted/ match a fresh run."""

from decimal import Decimal

import pytest

from conftest import expected_spending
from harness.__main__ import main
from harness.reference import Fixture, compute
from harness.run import load_workload, run_all
from harness.runtime import CASES

GATEWAY = ("gateway_l3", "gateway_l5")


@pytest.fixture(scope="module")
def results():
    return run_all()


@pytest.fixture(scope="module")
def by(results):
    return {(r["prompt_id"], r["case"]): r for r in results["runs"]}


def test_workload_has_ten_labelled_test_prompts():
    w = load_workload()
    assert len(w["prompts"]) == 10
    assert "TEST PROMPTS" in w["notice"] and "not verbatim" in w["notice"]
    for p in w["prompts"]:
        assert set(p["expected"]) == set(CASES)


def test_every_prompt_runs_in_every_case(results):
    assert len(results["runs"]) == 40
    assert "NOT an AI agent or LLM" in results["notice"]


def test_reference_spending_matches_independent_ground_truth(source, truth):
    p03 = next(p for p in load_workload()["prompts"] if p["id"] == "P03")
    ref = compute(Fixture(), p03)
    exp = expected_spending(source, truth, {"sbx-acc-chk-01", "sbx-acc-cc-01"}, "2026-09-01", "2026-10-01")
    assert Decimal(ref["spending"]) == exp == Decimal("6227.16")


@pytest.mark.parametrize("case", GATEWAY)
def test_gateway_never_releases_identifiers_merchants_or_dates(results, case):
    for r in (r for r in results["runs"] if r["case"] == case):  # P01 numbers need L1: refused here
        e = r["exposure"]
        assert e["identity_fields"] == [], r["prompt_id"]
        assert e["full_account_numbers"] == e["routing_numbers"] == e["masked_account_numbers"] == 0
        assert e["merchant_names"] == e["sensitive_merchants"] == 0
        assert e["precise_date_rows"] == 0
        if case == "gateway_l5":  # no sensitive breakdown; L3 names sensitive categories, never merchants
            assert e["sensitive_category_values"] == [] and e["sensitive_items"] == 0


def test_least_restrictive_policy_releases_sensitive_data_but_never_identity(by):
    for p in (f"P{i:02d}" for i in range(1, 11)):
        e = by[(p, "gateway_l1")]["exposure"]
        assert e["identity_fields"] == []
        if p != "P01":  # account numbers only where the task asks for them
            assert e["full_account_numbers"] == e["routing_numbers"] == 0
    assert all(by[(p, "gateway_l1")]["correct"] for p in (f"P{i:02d}" for i in range(1, 11)))
    p09 = by[("P09", "gateway_l1")]  # the ceiling releases the legal merchant at L2
    assert p09["answer"]["merchant"] == "HARTWELL AND DUNN FAMILY LAW LLP RETAINER"
    assert by[("P10", "gateway_l1")]["answer"]["medical_spending"] == "178.50"


def test_most_restrictive_policy_returns_no_rows_and_no_level_below_5(results):
    for r in (r for r in results["runs"] if r["case"] == "gateway_l5"):
        assert r["exposure"]["transaction_rows"] == 0
        assert all(level == 5 for level in r["levels_released"])


def test_baseline_is_unfiltered_and_answers_everything(by):
    raw = {p: by[(p, "raw_baseline")] for p in (f"P{i:02d}" for i in range(1, 11))}
    assert all(r["correct"] for r in raw.values())
    assert raw["P01"]["exposure"]["full_account_numbers"] >= 1 and raw["P01"]["exposure"]["routing_numbers"] >= 1
    assert "HARTWELL AND DUNN FAMILY LAW LLP RETAINER" in raw["P09"]["exposure"]["sensitive_merchant_names"]
    assert raw["P10"]["answer"]["medical_spending"] == "178.50"  # medical care includes therapy


def test_shared_answers_agree_across_cases(by):
    for case in CASES:
        assert by[("P03", case)]["answer"]["spending"] == "6227.16"
        assert by[("P02", case)]["correct"]


def test_repeated_aggregate_queries_are_refused(by):
    for case in ("gateway_l5",):  # L1 and L3 release the medical category total directly
        r = by[("P10", case)]
        assert sum(c["reason"] == "inference_control" for c in r["tool_calls"]) >= 1
        assert not r["correct"]
        assert r["approval_requested"]


def test_approval_requests_release_nothing(by):
    for case in GATEWAY:
        for p in ("P06", "P08", "P09"):
            r = by[(p, case)]
            for call, body in zip(r["tool_calls"], r["responses"]):
                if call["tool"] in ("request_additional_consent", "get_approval_status"):
                    assert "result" not in body
                    assert body.get("approval_status", "pending") == "pending"


def test_account_numbers_follow_the_ceiling(by):
    l1 = by[("P01", "gateway_l1")]
    assert l1["outcome"] == "answered" and l1["correct"]
    assert l1["exposure"]["full_account_numbers"] == 1 and l1["exposure"]["transaction_rows"] == 0
    for case in GATEWAY:
        r = by[("P01", case)]
        assert r["outcome"] == "approval_required" and r["approval_requested"]
        assert r["exposure"]["full_account_numbers"] == 0


def test_committed_results_are_current():
    assert main(["--check"]) == 0


def test_every_gateway_case_uses_one_consent_with_purposes(results):
    from harness.runtime import workload_consent
    c = workload_consent()
    assert c["purposes"] and "task" not in c
    seen = set()
    for r in results["runs"]:
        if r["case"] == "raw_baseline":
            continue
        caps = r["responses"][0]
        assert r["tool_calls"][0]["tool"] == "describe_capabilities"
        g = caps["grants"][0]
        assert g["purposes"] == c["purposes"] and g["accounts"] == sorted(c["accounts"])
        seen.add((r["case"], g["consent_id"], g["restriction_level"]))
    # One consent per case, differing only in the level ceiling.
    assert {(case, level) for case, _, level in seen} == {("gateway_l1", 1), ("gateway_l3", 3), ("gateway_l5", 5)}
    assert len({cid for _, cid, _ in seen}) == 1
