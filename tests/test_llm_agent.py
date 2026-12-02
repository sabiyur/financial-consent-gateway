"""The LLM agent loop, run against the real MCP servers with a stand-in model.

No API key is needed: ``FakeClaude`` returns scripted Messages API responses,
and the tests check the loop around it: tools come from the server's
tools/list, tool calls reach the server through the recorder, results go back
to the model, and the final <answer> block is scored.
"""

import json
from types import SimpleNamespace as NS

import anyio
import pytest

from harness.exposure import Scanner
from harness.llm_agent import (ANSWER_FIELDS, FALLBACK_BETA, LLMAgent, mcp_tools_to_claude, parse_answer,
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


class FakeClaude:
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
    fake = FakeClaude(steps)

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
    llm = {"client_factory": lambda: FakeClaude([reply]), "model": "claude-opus-5-5", "effort": "low"}
    results = run_all(["raw_baseline"], ["P02"], llm=llm)
    r = results["runs"][0]
    assert results["agent"] == {"kind": "llm", "model": "claude-opus-5-5", "effort": "low"}
    assert "NOT an LLM" not in results["notice"]
    assert r["llm"]["reply"].startswith("Total") and r["llm"]["tools_listed"]
    assert r["outcome"] == "answered" and not r["correct"]  # scored against the reference, not trusted


def test_tool_definitions_keep_the_server_schemas(prompts):
    async def go():
        async with open_env("gateway_l1", prompts["P01"]) as env:
            return (await env.recorder.client.list_tools()).tools
    listed = anyio.run(go)
    defs = mcp_tools_to_claude(listed)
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
        return FakeClaude([msg(text("<answer>{\"status\":\"not_answered\"}</answer>"), stop="end_turn")])

    llm = {"client_factory": factory, "model": "claude-opus-5-5", "effort": "low"}
    first = run_all(["gateway_l3", "raw_baseline"], ["P02", "P03"], llm=llm)
    assert len(first["runs"]) == 2
    assert first["stopped"]["case"] == "raw_baseline" and "credit balance" in first["stopped"]["error"]
    write(first, tmp_path)  # partial results still render
    assert "Incomplete run" in (tmp_path / "report.md").read_text()

    calls["n"] = -10  # credit restored
    second = run_all(["gateway_l3", "raw_baseline"], ["P02", "P03"], llm=llm, done=first["runs"])
    assert "stopped" not in second and len(second["runs"]) == 4
    assert second["runs"][:2] == first["runs"] and calls["n"] == -8  # only the two missing runs called Claude


def test_haiku_runs_without_the_fallback_parameter(prompts):
    done = msg(text("<answer>{\"status\":\"not_answered\"}</answer>"), stop="end_turn")
    *_, fake = run_with("raw_baseline", prompts["P02"], [done], model="claude-haiku-5-5")
    req = fake.requests[0]
    assert req["model"] == "claude-haiku-5-5" and "fallbacks" not in req and "betas" not in req
