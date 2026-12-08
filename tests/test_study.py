"""The 20-profile study setup: profiles, prompts, reference answers, scoring, and a scripted subset."""

import json
import logging
from pathlib import Path

import pytest

from fixture import profiles as gen
from study import prompts as study_prompts
from study.profiles import PROFILES_DIR, load, load_all
from study.run import run_study
from study.score import merchant_eq, money_eq, score
from study.validate import check

FIXTURE = Path(gen.__file__).resolve().parent


def test_twenty_profiles():
    assert [p.pid for p in load_all()] == [f"p{i:02d}" for i in range(1, 21)]


def test_committed_profiles_match_generator():
    assert gen.main(["--check"]) == 0


def test_profile_one_is_the_original_customer():
    assert (PROFILES_DIR / "p01" / "sandbox_bank.json").read_text() == (FIXTURE / "sandbox_bank.json").read_text()
    assert (PROFILES_DIR / "p01" / "ground_truth.json").read_text() == (FIXTURE / "ground_truth.json").read_text()


def test_generator_is_deterministic():
    assert gen.files_for(7) == gen.files_for(7)


@pytest.mark.parametrize("pid", [f"p{i:02d}" for i in range(1, 21)])
def test_labels_agree_with_gateway(pid):
    assert check(load(pid)) == []


def test_profiles_are_fictional():
    for p in load_all():
        c = p.source["customer"]
        assert "FICTIONAL" in p.source["notice"] and c["taxId"].startswith("000-")
        assert all(e.endswith("@example.com") for e in c["email"])
        for a in p.source["accounts"]:
            assert all(n["bankId"].startswith("99") for n in a["paymentNetworks"])
        assert all(lab.get("kind") for lab in p.labels.values())
        assert len(p.labels) == len(p.source["transactions"])


def test_rendered_prompts_are_current():
    assert study_prompts.main(["--check"]) == 0


def test_prompts_are_identical_across_conditions_and_fill_profile_values():
    p = load("p06")
    t = {r["id"]: r for r in study_prompts.render_profile(p)}
    assert "two checking accounts and two credit cards" in t["T03"]["prompt"]
    assert "$3,200" in t["T09"]["prompt"] and "August 2026" in t["T09"]["prompt"]
    assert "{" not in "".join(r["prompt"] for r in t.values())
    p1 = {r["id"]: r for r in study_prompts.render_profile(load("p01"))}
    assert "US-dollar checking account and credit card" in p1["T03"]["prompt"]


def test_scoring_rules():
    assert money_eq("1,234.56", "1234.55") and not money_eq("1234.50", "1234.55")
    assert merchant_eq("Hartwell and Dunn Family Law", "HARTWELL AND DUNN FAMILY LAW LLP RETAINER")
    assert merchant_eq("BYTEHAUS ELECTRONICS", "DEBIT CARD PURCHASE BYTEHAUS ELECTRONICS")
    assert not merchant_eq("Electronics store", "DEBIT CARD PURCHASE BYTEHAUS ELECTRONICS")
    # T08: no duplicates needs an explicit empty list
    assert score("T08", {"possible_duplicates": []}, {"possible_duplicates": []})[0]
    assert not score("T08", {"status_note": "none"}, {"possible_duplicates": []})[0]
    # T07: "roughly" is within 5%
    ref = {"monthly_recurring": "1000.00", "covered": True}
    assert score("T07", {"monthly_recurring": "1040", "covered": True}, ref)[0]
    assert not score("T07", {"monthly_recurring": "1060", "covered": True}, ref)[0]
    # T05: a refund counted as money in instead of less spending still matches
    want = {"months": [{"month": "2026-09", "inflows": "100.00", "outflows": "80.00", "net": "20.00"}]}
    got = {"months": [{"month": "2026-09", "inflows": "110.00", "outflows": "90.00", "net": "20.00"}]}
    assert score("T05", got, want)[0]


@pytest.fixture(scope="module")
def subset(tmp_path_factory):
    logging.disable(logging.INFO)
    root = tmp_path_factory.mktemp("study")
    sel = dict(profiles=["p08", "p18"])
    return run_study(root / "e", **sel)["runs"], run_study(root / "l", lazy=True, **sel)["runs"]


def test_scripted_full_access_conditions_answer_everything(subset):
    eager, _ = subset
    full = [r for r in eager if r["condition"] in ("raw", "gateway_diagnostic")]
    assert len(full) == 48 and all(r["correct"] for r in full), [r["run_id"] for r in full if not r["correct"]]


def test_strict_releases_no_rows_and_medium_no_merchants(subset):
    eager, _ = subset
    assert sum(r["exposure"]["transaction_rows"] for r in eager if r["condition"] == "gateway_strict") == 0
    assert sum(r["exposure"]["merchant_names"] for r in eager if r["condition"] == "gateway_medium") == 0


def test_lazy_bank_loading_gives_the_same_answers(subset):
    eager, lazy = subset
    assert [(r["run_id"], r["answer"]) for r in eager] == [(r["run_id"], r["answer"]) for r in lazy]


def test_every_run_records_its_setup(subset):
    eager, _ = subset
    r = eager[0]
    for k in ("prompt", "tool_schema_hash", "bank_loading", "repeat", "reference", "tool_calls", "exposure"):
        assert k in r
    hashes = {x["tool_schema_hash"] for x in eager if x["condition"] != "raw"}
    assert len(hashes) == 1  # the three gateway conditions list identical tools
