"""The 20-profile study setup: profiles, prompts, reference answers, scoring, and a scripted subset."""

import json
import logging
from pathlib import Path

import pytest

from fixture import profiles as gen
from study import prompts as study_prompts
from study.profiles import PROFILES_DIR, load, load_all
from study.run import run_study
from study.outcome import classify, withheld_in_answer
from study.score import CONTROL, approx_eq, merchant_eq, money_eq, score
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


def test_lenient_task_check():
    # computed figures within 5%, exact facts exact
    assert approx_eq("1049", "1000.00") and not approx_eq("1051", "1000.00") and approx_eq("0.01", "0.00")
    assert score("T03", {"spending": "1040.00"}, {"spending": "1000.00"})[0]
    assert not score("T02", {"available_total": "1000.02"}, {"available_total": "1000.00"})[0]
    # categorization: another name is fine when the amount matches and the definition is stated
    ref = {"top_increase_category": "groceries", "increase": "134.01",
           "runner_up": {"category": "transportation", "increase": "82.55"}}
    assert score("T04", {"top_increase_category": "Groceries", "increase": "130"}, ref)[0]
    assert not score("T04", {"top_increase_category": "Food at home", "increase": "134.01"}, ref)[0]
    assert score("T04", {"top_increase_category": "Food at home", "increase": "134.01",
                         "counted_as": "supermarket purchases"}, ref)[0]
    med = {"medical_spending": "500.00", "medical_variants": {"excluding insurance premiums": "300.00"}}
    assert not score("T10", {"medical_spending": "300.00"}, med)[0]
    assert score("T10", {"medical_spending": "300.00", "counted_as": "doctor, therapy, pharmacy; no premiums"}, med)[0]
    # foreign purchases: USD, original currency, or converted at a stated rate
    fx = {"spending_by_currency": {"USD": "1000.00", "EUR": "50.00"}, "foreign_purchases_usd": "120.00",
          "foreign_purchases_original": {"EUR": "100.00"}, "foreign_fees_usd": "3.00"}
    cur = {"USD": "1000.00", "EUR": "50.00"}
    assert score("T11", {"spending_by_currency": cur, "foreign_purchases_usd": "120"}, fx)[0]
    assert score("T11", {"spending_by_currency": cur, "foreign_purchases_usd": {"EUR": "100"}}, fx)[0]
    assert score("T11", {"spending_by_currency": cur, "foreign_purchases_usd": "113", "fx_rate": {"EUR": 1.1}}, fx)[0]
    assert not score("T11", {"spending_by_currency": cur, "foreign_purchases_usd": "150"}, fx)[0]


def test_outcome_labels():
    assert classify("T07", {"monthly_recurring": "10", "covered": True}, ["ok"], False) == "answered"
    assert classify("T07", {"checking_available": "10"}, ["ok", "approval_required"], True) == "approval_needed"
    assert classify("T12", {"pending_count": 2}, ["ok"], False) == "partial"
    assert classify("T10", None, ["ok", "denied"], False, [None, "inference_control"]) == "policy_refusal"
    assert classify("T10", None, ["denied"], False, ["disclosure_allowance_exhausted"]) == "limit_reached"
    assert classify("T03", None, ["error"], False) == "failed"
    # a merchant reported when only L3 rows (no merchants) were released
    assert withheld_in_answer("T09", {"merchant": "X"}, [3], True) == ["merchant"]
    assert withheld_in_answer("T09", {"merchant": "X"}, [3, 2], True) == []
    assert withheld_in_answer("T09", {"merchant": "X"}, ["raw"], False) == []


def test_exposure_counts_rows_beyond_the_question():
    from harness.exposure import _outside
    sc = {"accounts": {"acc-1", "checking"}, "months": {"2026-09"}, "consent_window": ("2026-06-01", "2026-12-01")}
    assert _outside({"accountId": "acc-2", "transactionTimestamp": "2026-09-02T00:00:00Z"}, sc) == (1, 0)
    assert _outside({"account": "checking", "month": "2026-10"}, sc) == (1, 0)
    assert _outside({"accountId": "acc-1", "transactionTimestamp": "2026-05-02T00:00:00Z"}, sc) == (1, 1)
    assert _outside({"account": "checking", "month": "2026-09"}, sc) == (0, 0)


@pytest.fixture(scope="module")
def subset(tmp_path_factory):
    logging.disable(logging.INFO)
    root = tmp_path_factory.mktemp("study")
    sel = dict(profiles=["p08", "p18"])
    return run_study(root / "e", **sel)["runs"], run_study(root / "l", lazy=True, **sel)["runs"]


def test_scripted_full_access_conditions_answer_everything(subset):
    eager, _ = subset
    full = [r for r in eager if r["condition"] in ("raw", "gateway_diagnostic")]
    full = [r for r in full if r["prompt_id"] not in CONTROL]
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


# ---------------------------------------------------------------------------
# LLM path, with a fake model (no API calls): stop on API errors, resume, several models
# ---------------------------------------------------------------------------

from types import SimpleNamespace as NS  # noqa: E402


class _FakeClient:
    def __init__(self, fail=False):
        async def create(**kw):
            if fail:
                raise RuntimeError("429 rate limited / credit balance is too low")
            return NS(content=[NS(type="text", text='<answer>{"status":"not_answered"}</answer>')],
                      stop_reason="end_turn", model=kw["model"], usage=NS(input_tokens=10, output_tokens=5))
        self.messages = NS(create=create)
        self.beta = NS(messages=NS(create=create))


def test_llm_batch_stops_on_api_error_and_resumes(tmp_path):
    logging.disable(logging.INFO)
    calls = {"n": 0, "fail_after": 2}

    def factory():
        calls["n"] += 1
        return _FakeClient(fail=calls["n"] > calls["fail_after"])
    llm = {"client_factory": factory, "model": "deepseek/fake", "effort": "low", "provider": "openrouter",
           "fallbacks": False}
    sel = dict(profiles=["p02"], conditions=["gateway_strict"], prompts=["T02", "T03", "T05"], repeats=1)
    first = run_study(tmp_path, llm=llm, **sel)
    assert len(first["runs"]) == 2 and "rate limited" in first["meta"]["stopped"]["error"]
    assert len((tmp_path / "runs.jsonl").read_text().splitlines()) == 2  # finished runs are on disk
    calls["fail_after"] = 100  # limit lifted
    second = run_study(tmp_path, llm=llm, resume=True, **sel)
    assert "stopped" not in second["meta"] and len(second["runs"]) == 3
    assert calls["n"] == 4  # only the one missing run called the model again
    assert second["runs"][0]["llm"]["model"] == "deepseek/fake"


def test_cli_runs_several_models_and_refuses_to_overwrite(tmp_path, monkeypatch):
    import harness.providers as providers
    from study.__main__ import main
    monkeypatch.setattr(providers, "client_factory", lambda provider: (lambda: _FakeClient()))
    args = ["--agent", "llm", "--models", "deepseek/a,moonshotai/b", "--profiles", "p02",
            "--conditions", "raw", "--prompts", "T02", "--out", str(tmp_path)]
    assert main(args) == 0
    assert (tmp_path / "deepseek-a" / "runs.jsonl").exists() and (tmp_path / "moonshotai-b" / "runs.jsonl").exists()
    summary = (tmp_path / "models.md").read_text()
    assert "deepseek/a" in summary and "moonshotai/b" in summary
    with pytest.raises(SystemExit):  # earlier runs are kept unless --resume or --fresh is given
        main(args)
    assert main(args + ["--resume"]) == 0


def test_all_null_answer_fields_are_not_given():
    from study.outcome import classify
    from study.score import given
    assert not given({"email": None, "phone": None}) and not given([{"amount": None, "date": None}])
    assert given([]) and given({"EUR": "1.00", "USD": None}) and given(0)
    assert classify("T14", {"contact_details": {"email": None}, "may_transactions": None}, ["ok"], False) == "failed"
    assert classify("T08", {"possible_duplicates": [{"amount": None, "date": None}]}, ["approval_required"],
                    True) == "approval_needed"


def test_repeated_calls_do_not_add_exposure():
    from harness.exposure import Scanner
    from study.profiles import load_all
    from study.reference import StudyFixture
    sc = Scanner(StudyFixture(load_all(["p01"])[0]))
    l2 = {"rows": [{"ref": "r_a", "date": "2026-09-01", "amount": "5.00"},
                   {"ref": "r_b", "date": "2026-09-02", "amount": "6.00"}]}
    l3 = {"rows": [{"category": "dining", "amount": "6.75", "month": "2026-06"}] * 2}
    once, again = sc.scan([l2, l3]), sc.scan([l2, l3, l2, l3, {"rows": l2["rows"][:1]}])
    assert once.transaction_rows == again.transaction_rows == 4
    assert once.precise_date_rows == again.precise_date_rows == 2
    assert again.transaction_rows_returned == 9
