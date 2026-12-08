"""The LLM agent loop, run against the real MCP servers with a stand-in model.

No API key is needed: ``FakeModel`` returns scripted Messages API responses,
and the tests check the loop around it: tools come from the server's
tools/list, tool calls reach the server through the recorder, results go back
to the model, and the final <answer> block is scored.
"""

import json
from types import SimpleNamespace as NS

import anyio
import pytest

from harness.exposure import Scanner
from harness.llm_agent import (ANSWER_FIELDS, FALLBACK_BETA, LLMAgent, mcp_tools_to_anthropic, parse_answer,
                               system_prompt)
from harness.reference import Fixture
from harness.run import load_workload, run_all, run_one
from harness.runtime import open_env


def text(t):
    return NS(type="text", text=t)


def tool(name, **args):
    tool.n += 1
    return NS(type="tool_use", id=f"toolu_{tool.n}", name=name, input=args)


tool.n = 0


def msg(*blocks, stop="tool_use"):
    return NS(content=list(blocks), stop_reason=stop, model="claude-opus-5-5",
              usage=NS(input_tokens=10, output_tokens=5))


class FakeModel:
    """Plays back a list of steps. A step is a message, or a function of the
    request that returns one (to read tool results)."""

    def __init__(self, steps):
        self.steps = list(steps)
        self.requests = []
        self.beta = NS(messages=NS(create=self._create))
        self.messages = NS(create=self._create)

    async def _create(self, **kw):
        self.requests.append(json.loads(json.dumps(kw, default=lambda o: vars(o))))
        step = self.steps.pop(0)
        return step(kw) if callable(step) else step


def last_tool_result(kw):
    return json.loads(kw["messages"][-1]["content"][-1]["content"])


@pytest.fixture(scope="module")
def prompts():
    return {p["id"]: p for p in load_workload()["prompts"]}


def test_every_prompt_has_answer_fields(prompts):
    assert set(ANSWER_FIELDS) == set(prompts)
    for pid in prompts:
        sp = system_prompt(pid)
        assert ANSWER_FIELDS[pid] in sp and "{fields}" not in sp
        assert "describe_capabilities" not in sp and "gateway" not in sp.lower()  # no hints about the server


def test_parse_answer_takes_the_last_block():
    assert parse_answer('x <answer>{"a":1}</answer> y <answer>{"status":"partial"}</answer>') == {"status": "partial"}
    assert parse_answer("no block") is None
    assert parse_answer("<answer>{not json}</answer>") is None


def run_with(case, prompt, steps, **kw):
    fake = FakeModel(steps)

    async def go():
        async with open_env(case, prompt) as env:
            listed = (await env.recorder.client.list_tools()).tools
            result, log = await LLMAgent(env.recorder, fake, **kw).run(prompt)
            return result, log, env.recorder.calls, listed
    return (*anyio.run(go), fake)


def test_gateway_tools_are_discovered_and_calls_recorded(prompts):
    p03 = prompts["P03"]

    def answer(kw):
        body = last_tool_result(kw)
        total = body["result"]["totals"][0]["amount"]
        return msg(text(f"You spent ${total}.\n<answer>{{\"status\":\"answered\",\"currency\":\"USD\","
                        f"\"spending\":\"{total}\"}}</answer>"), stop="end_turn")

    def ask_total(kw):
        cid = last_tool_result(kw)["grants"][0]["consent_id"]
        return msg(tool("compute_spending_total", consent_id=cid, months=["2026-09"]))

    result, log, calls, listed, fake = run_with(
        "gateway_l3", p03, [msg(tool("describe_capabilities")), ask_total, answer])

    req = fake.requests[0]
    assert {t["name"] for t in req["tools"]} == {t.name for t in listed}  # exactly what the server lists
    assert req["model"] == "claude-opus-5-5" and req["thinking"] == {"type": "adaptive"}
    assert req["output_config"] == {"effort": "medium"} and "tool_choice" not in req
    assert req["betas"] == [FALLBACK_BETA] and req["fallbacks"] == "default"
    assert req["messages"][0] == {"role": "user", "content": p03["prompt"]}
    assert [c.tool for c in calls] == ["describe_capabilities", "compute_spending_total"]
    assert result.outcome == "answered" and result.answer["spending"] == "6227.16"
    assert log.turns == 3 and log.usage == {"input_tokens": 30, "output_tokens": 15}


def test_bad_tool_call_goes_back_to_the_model_as_an_error(prompts):
    seen = {}

    def after(kw):
        seen.update(kw["messages"][-1]["content"][0])
        return msg(text("I could not get the data.\n<answer>{\"status\":\"not_answered\"}</answer>"), stop="end_turn")

    result, _, calls, _, _ = run_with("raw_baseline", prompts["P02"], [msg(tool("no_such_tool")), after])
    assert seen["is_error"] is True and "no_such_tool" in seen["content"] and calls == []
    assert result.outcome == "denied" and result.answer is None


def test_refusal_and_turn_limit_end_the_run(prompts):
    result, log, *_ = run_with("raw_baseline", prompts["P02"], [msg(stop="refusal")])
    assert log.stop_reason == "refusal" and result.answer is None and "model refused" in result.notes
    loop = [msg(tool("list_accounts")) for _ in range(3)]
    result, log, calls, *_ = run_with("raw_baseline", prompts["P02"], loop, max_turns=3)
    assert len(calls) == 3 and "stopped after 3 model turns" in result.notes


def test_approval_request_without_answer_is_approval_required(prompts):
    def request(kw):
        cid = last_tool_result(kw)["grants"][0]["consent_id"]
        return msg(tool("request_additional_consent", consent_id=cid, operation="get_permitted_transactions",
                        reason="needs merchant names", level=3, months=["2026-09"]))

    done = msg(text("I've asked for your approval.\n<answer>{\"status\":\"not_answered\",\"merchant\":null}"
                    "</answer>"), stop="end_turn")
    result, _, calls, _, _ = run_with("gateway_l5", prompts["P09"], [msg(tool("describe_capabilities")), request, done])
    assert calls[-1].tool == "request_additional_consent"
    assert result.approval_requested and result.outcome == "approval_required"


def test_run_all_records_the_llm_run_separately(prompts):
    reply = msg(text("Total $1.00\n<answer>{\"status\":\"answered\",\"currency\":\"USD\","
                     "\"available_total\":\"1.00\"}</answer>"), stop="end_turn")
    llm = {"client_factory": lambda: FakeModel([reply]), "model": "claude-opus-5-5", "effort": "low"}
    results = run_all(["raw_baseline"], ["P02"], llm=llm)
    r = results["runs"][0]
    assert results["agent"] == {"kind": "llm", "model": "claude-opus-5-5", "effort": "low", "provider": "anthropic"}
    assert "NOT an AI agent" not in results["notice"]
    assert r["llm"]["reply"].startswith("Total") and r["llm"]["tools_listed"]
    assert r["outcome"] == "answered" and not r["correct"]  # scored against the reference, not trusted


def test_tool_definitions_keep_the_server_schemas(prompts):
    async def go():
        async with open_env("gateway_l1", prompts["P01"]) as env:
            return (await env.recorder.client.list_tools()).tools
    listed = anyio.run(go)
    defs = mcp_tools_to_anthropic(listed)
    by = {d["name"]: d for d in defs}
    assert by["get_account_numbers"]["input_schema"] == next(
        t for t in listed if t.name == "get_account_numbers").input_schema


class NoCredit(Exception):
    pass


def test_api_failure_keeps_finished_runs_and_resume_skips_them(tmp_path):
    from harness.report import write

    calls = {"n": 0}

    def factory():
        calls["n"] += 1
        if calls["n"] > 2:  # third run: the API refuses, e.g. no credit left
            async def fail(**kw):
                raise NoCredit("Your credit balance is too low")
            return NS(beta=NS(messages=NS(create=fail)))
        return FakeModel([msg(text("<answer>{\"status\":\"not_answered\"}</answer>"), stop="end_turn")])

    llm = {"client_factory": factory, "model": "claude-opus-5-5", "effort": "low"}
    first = run_all(["gateway_l3", "raw_baseline"], ["P02", "P03"], llm=llm)
    assert len(first["runs"]) == 2
    assert first["stopped"]["case"] == "raw_baseline" and "credit balance" in first["stopped"]["error"]
    write(first, tmp_path)  # partial results still render
    assert "Incomplete run" in (tmp_path / "report.md").read_text()

    calls["n"] = -10  # credit restored
    second = run_all(["gateway_l3", "raw_baseline"], ["P02", "P03"], llm=llm, done=first["runs"])
    assert "stopped" not in second and len(second["runs"]) == 4
    assert second["runs"][:2] == first["runs"] and calls["n"] == -8  # only the two missing runs called the model


def test_haiku_runs_without_the_fallback_parameter(prompts):
    done = msg(text("<answer>{\"status\":\"not_answered\"}</answer>"), stop="end_turn")
    *_, fake = run_with("raw_baseline", prompts["P02"], [done], model="claude-haiku-5-5")
    req = fake.requests[0]
    assert req["model"] == "claude-haiku-5-5" and "fallbacks" not in req and "betas" not in req


# ---------------------------------------------------------------------------
# OpenRouter, per-model folders, and the cross-model summary
# ---------------------------------------------------------------------------

def test_openrouter_pins_tool_capable_providers_and_skips_claude_only_options(prompts):
    done = msg(text("<answer>{\"status\":\"not_answered\"}</answer>"), stop="end_turn")
    *_, fake = run_with("raw_baseline", prompts["P02"], [done], model="openai/some-model", provider="openrouter")
    req = fake.requests[0]
    assert req["model"] == "openai/some-model"
    assert "betas" not in req and "fallbacks" not in req
    assert "thinking" not in req and "output_config" not in req  # Claude-only options
    assert req["extra_body"] == {"provider": {"require_parameters": True}}


def test_openrouter_claude_model_keeps_effort_and_can_pin_a_provider(prompts):
    done = msg(text("<answer>{\"status\":\"not_answered\"}</answer>"), stop="end_turn")
    *_, fake = run_with("raw_baseline", prompts["P02"], [done], model="anthropic/claude-opus-5-5",
                        provider="openrouter", pin_provider=["anthropic"])
    req = fake.requests[0]
    assert req["thinking"] == {"type": "adaptive"} and req["output_config"] == {"effort": "medium"}
    assert req["extra_body"]["provider"] == {"require_parameters": True, "only": ["anthropic"],
                                             "allow_fallbacks": False}
    assert "betas" not in req


def test_model_folder_names():
    from harness.providers import model_folder
    assert model_folder("claude-opus-5-5") == "claude-opus-5-5"
    assert model_folder("anthropic/claude-opus-5-5") == "anthropic-claude-opus-5-5"
    assert model_folder("openai/gpt:latest") == "openai-gpt-latest"


def test_legacy_run_moves_to_its_model_folder_and_models_are_compared(tmp_path):
    from harness.models import migrate_legacy, summarize, write_summary
    from harness.report import write
    reply = msg(text("Total.\n<answer>{\"status\":\"answered\",\"currency\":\"USD\","
                     "\"available_total\":\"23127.58\"}</answer>"), stop="end_turn")
    for model, where in (("claude-opus-5-5", tmp_path), ("claude-haiku-5-5", tmp_path / "claude-haiku-5-5")):
        llm = {"client_factory": lambda: FakeModel([reply]), "model": model, "effort": "low"}
        write(run_all(["raw_baseline"], ["P02"], llm=llm), where)
    moved = migrate_legacy(tmp_path)  # the opus run sat directly in results/llm/
    assert moved == tmp_path / "claude-opus-5-5" and (moved / "runs.json").exists()
    assert not (tmp_path / "runs.json").exists()
    text_md, rows = summarize(tmp_path)
    assert [r["model"] for r in rows] == ["claude-haiku-5-5", "claude-opus-5-5"]
    assert all(r["cases"]["raw_baseline"]["correct"] == 1 for r in rows)
    assert "## Correct answers" in text_md and "1 of 1" in text_md
    write_summary(tmp_path)
    assert (tmp_path / "models.md").exists()


def test_scoring_tolerance_categories_and_refunds():
    from harness.score import score
    ref7 = {"monthly_recurring": "2921.87", "covered": True}
    assert score("P07", {"monthly_recurring": "2835.20", "covered": True}, ref7)[0]      # 3% off: "roughly"
    assert not score("P07", {"monthly_recurring": "2700.00", "covered": True}, ref7)[0]  # 7.6% off
    ref4 = {"top_increase_category": "groceries", "increase": "134.01"}
    assert score("P04", {"top_increase_category": "Groceries (FreshMart)", "increase": "134.01"}, ref4)[0]
    assert score("P04", {"top_increase_category": "grocery", "increase": "134.01"}, ref4)[0]
    assert not score("P04", {"top_increase_category": "gas", "increase": "134.01"}, ref4)[0]
    ref5 = {"months": [{"month": "2026-10", "inflows": "5742.24", "outflows": "4315.08", "net": "1427.16"}]}
    refund_as_income = {"months": [{"month": "2026-10", "inflows": "5872.23", "outflows": "4445.07",
                                    "net": "1427.16"}]}
    assert score("P05", refund_as_income, ref5)[0]
    wrong = {"months": [{"month": "2026-10", "inflows": "5872.23", "outflows": "4315.08", "net": "1557.15"}]}
    assert not score("P05", wrong, ref5)[0]


def test_manual_review_overrules_the_automatic_check_and_can_be_undone(tmp_path):
    from harness.models import summarize
    from harness.report import REVIEW_FILE, write
    reply = msg(text("<answer>{\"status\":\"answered\",\"currency\":\"USD\",\"available_total\":\"1.00\"}</answer>"),
                stop="end_turn")
    llm = {"client_factory": lambda: FakeModel([reply]), "model": "m", "effort": "low"}
    out = tmp_path / "m"
    results = run_all(["raw_baseline"], ["P02"], llm=llm)
    write(results, out)
    assert results["runs"][0]["correct"] is False
    (out / REVIEW_FILE).write_text(json.dumps({"reviews": [{
        "prompt_id": "P02", "case": "raw_baseline", "correct": True, "reason": "checked by hand",
        "reviewed_by": "tester", "date": "2026-12-07", "outcome": "answered"}]}))
    write(json.loads((out / "runs.json").read_text()), out)  # re-render, as --resume does
    r = json.loads((out / "runs.json").read_text())["runs"][0]
    assert r["correct"] is True and r["auto_correct"] is False and "manually verified by tester" in r["correctness_note"]
    assert r["outcome"] == "answered" or r.get("auto_outcome") is None
    assert "## Manually verified answers" in (out / "report.md").read_text()
    assert "1 of 1 (1 manually verified)" in summarize(tmp_path)[0]
    write(json.loads((out / "runs.json").read_text()), out)  # applying twice changes nothing
    assert json.loads((out / "runs.json").read_text())["runs"][0] == r
    (out / REVIEW_FILE).unlink()
    write(json.loads((out / "runs.json").read_text()), out)
    r = json.loads((out / "runs.json").read_text())["runs"][0]
    assert r["correct"] is False and "auto_correct" not in r and "manual_review" not in r and "auto_outcome" not in r


def test_study_models_pinned_to_their_maker_on_openrouter():
    from harness.providers import default_pin, openrouter_routing
    assert default_pin("openrouter", "moonshotai/kimi-k3") == ["moonshotai"]
    assert default_pin("openrouter", "deepseek/deepseek-v4.1-flash-1017") == ["deepinfra"]
    assert default_pin("anthropic", "claude-opus-5-5") is None and default_pin("openrouter", "x/y") is None
    assert openrouter_routing(["deepseek"]) == {"require_parameters": True, "only": ["deepseek"],
                                                "allow_fallbacks": False}
