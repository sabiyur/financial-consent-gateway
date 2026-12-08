"""A real LLM agent (any model on the Claude API or OpenRouter) for the harness: ``python -m harness --agent llm``.

Unlike the scripted test client in ``scripted_test_client.py``, this agent is told nothing about
the server it is connected to. For each (prompt, case) it gets:

* the user's question, as written in ``prompts/workload.json``;
* the tools the connected MCP server lists (``tools/list``), with the
  server's own names, descriptions, and input schemas;
* a short, generic system prompt (below) that is identical in every case.

The model then decides which tools to call, with which arguments, and in what
order. Every call goes through the same :class:`~harness.runtime.Recorder` as
the scripted test client, so exposure and Sandbox Bank calls are measured the same
way. The loop is the Anthropic Messages API manual tool loop (OpenRouter serves the same format for every model it lists): the harness hosts
the loop because the MCP servers run in-process, in memory.

Scoring needs machine-readable facts, so the system prompt asks the model to end
with an ``<answer>`` JSON block whose keys are named per prompt
(``ANSWER_FIELDS``). The field list says which facts to report, not where to
find them or which tools to use. The free-text reply is kept in the record.

Nobody approves anything during a run, exactly as in the scripted run: if
the model asks the gateway for more access, the request stays pending.

Requires ``pip install anthropic``. The model runs on the Claude API
(``ANTHROPIC_API_KEY``) or on OpenRouter (``OPENROUTER_API_KEY``), see
``providers.py``. Only synthetic Sandbox Bank data is sent to the API.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .scripted_test_client import AgentResult
from .providers import is_claude, openrouter_routing
from .runtime import Recorder

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "medium"
MAX_TURNS = 25
MAX_TOKENS = 16000
# Server-side refusal fallback: if the model declines, the API re-runs the
# request on Anthropic's recommended fallback model inside the same call.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models with no server-side fallback: the parameter is left out for them.
NO_FALLBACK_PREFIXES = ("claude-haiku-",)

SYSTEM_PROMPT = """\
You are a personal finance assistant. The user is asking about their own bank \
accounts. You can reach their financial data only through the tools provided; \
discover what they offer and use them as you see fit.

Never invent data. If the tools do not give you what you need, say so and \
answer as much of the question as the data supports. Do not ask the user \
questions: they are not available during this session.

Reply to the user in plain language. Then, on the last lines of your reply, \
add a machine-readable summary in exactly this form:

<answer>
{"status": "answered" | "partial" | "not_answered", ...fields}
</answer>

Use "answered" only if you fully answered the question with data from the \
tools, "partial" if you answered part of it, and "not_answered" otherwise. \
Fill the fields listed below from the tool data; use null for any value you \
could not obtain. Write amounts as strings with two decimals (for example \
"1234.50"), dates as "YYYY-MM-DD", months as "YYYY-MM", and names and \
categories exactly as the tools returned them; if the tools give no category, \
use your own short, plain category name.

Fields: {fields}
"""

# Which facts to report for each prompt (keys match harness/score.py).
ANSWER_FIELDS = {
    "P01": '"account_number": full account number, "routing_number": routing number',
    "P02": '"currency", "available_total": total money available',
    "P03": '"currency", "spending": total spending',
    "P04": '"currency", "top_increase_category": the category whose spending rose most, '
           '"increase": by how much',
    "P05": '"currency", "months": a list of {"month", "inflows", "outflows", "net"}, one per month',
    "P06": '"series": number of distinct recurring charges found, including ones that stopped (integer), '
           '"active_series": how many are still active (integer), '
           '"price_changes": how many changed price (integer), "merchants": list of names, if known',
    "P07": '"currency", "monthly_recurring": the recurring payments total for one month, '
           '"deposit_available": available money in checking, "covered": true or false',
    "P08": '"possible_duplicates": a list of {"date", "amount", "merchant"}, one per duplicated charge',
    "P09": '"date": date of the charge, "merchant": merchant or description',
    "P10": '"currency", "medical_spending": medical spending total',
}

ANSWER_RE = re.compile(r"<answer>\s*(\{.*?\})\s*</answer>", re.S)


def system_prompt(prompt_id: str, fields: str | None = None) -> str:
    """``fields``: the answer fields to ask for; study prompts carry their own (prompts/study_v1.json)."""
    return SYSTEM_PROMPT.replace("{fields}", fields or ANSWER_FIELDS[prompt_id])


def mcp_tools_to_anthropic(tools) -> list[dict]:
    """MCP ``tools/list`` entries as Anthropic-format tool definitions, unchanged."""
    return [{"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
            for t in tools]


def parse_answer(text: str) -> dict | None:
    found = ANSWER_RE.findall(text or "")
    if not found:
        return None
    try:
        data = json.loads(found[-1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


@dataclass
class LLMRun:
    """What the model did, kept next to the record for review."""

    model: str
    final_text: str = ""
    stop_reason: str | None = None
    turns: int = 0
    tools_listed: list[str] = field(default_factory=list)
    usage: dict = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})
    served_by: list[str] = field(default_factory=list)
    provider: str = "anthropic"
    upstream: list[str] = field(default_factory=list)  # OpenRouter: the provider that served each reply


class LLMAgent:
    """A language model, connected to one MCP server, answering one user question."""

    def __init__(self, rec: Recorder, client, model: str = DEFAULT_MODEL,
                 effort: str = DEFAULT_EFFORT, max_turns: int = MAX_TURNS, fallbacks: bool = True,
                 provider: str = "anthropic", pin_provider: list[str] | None = None):
        self.rec = rec
        self.client = client  # anthropic.AsyncAnthropic, or a fake with the same shape in tests
        self.model = model
        self.effort = effort
        self.max_turns = max_turns
        self.provider = provider
        self.pin_provider = pin_provider
        # The server-side refusal fallback is a Claude API feature; OpenRouter runs pin the model instead.
        self.fallbacks = (fallbacks and provider == "anthropic"
                          and not model.startswith(NO_FALLBACK_PREFIXES))

    async def _create(self, **kw):
        kw.update(model=self.model, max_tokens=MAX_TOKENS)
        if is_claude(self.provider, self.model):
            kw.update(thinking={"type": "adaptive"}, output_config={"effort": self.effort})
        if self.provider == "openrouter":
            kw.update(extra_body={"provider": openrouter_routing(self.pin_provider)})
        if self.fallbacks:
            kw.update(betas=[FALLBACK_BETA], fallbacks="default")
            return await self.client.beta.messages.create(**kw)
        return await self.client.messages.create(**kw)

    async def _run_tool(self, block, known: set[str]) -> dict:
        def error(message: str) -> dict:
            return {"type": "tool_result", "tool_use_id": block.id, "is_error": True, "content": message}

        if block.name not in known:
            return error(f"Error: unknown tool {block.name!r}")
        args = block.input if isinstance(block.input, dict) else {}
        try:
            body = await self.rec.call(block.name, **args)
        except Exception as exc:  # transport failure: tell the model, keep going
            return error(f"Error: {type(exc).__name__}: {exc}")
        if set(body) == {"_text"}:  # the MCP server rejected the call (e.g. invalid arguments)
            return error("\n".join(body["_text"]) or "Error")
        return {"type": "tool_result", "tool_use_id": block.id,
                "content": json.dumps(body, separators=(",", ":"))}

    async def run(self, prompt: dict) -> tuple[AgentResult, LLMRun]:
        listed = (await self.rec.client.list_tools()).tools
        tools = mcp_tools_to_anthropic(listed)
        log = LLMRun(self.model, tools_listed=[t["name"] for t in tools], provider=self.provider)
        messages = [{"role": "user", "content": prompt["prompt"]}]
        notes: list[str] = []
        response = None
        while log.turns < self.max_turns:
            log.turns += 1
            response = await self._create(system=system_prompt(prompt["id"], prompt.get("answer_fields")),
                                         tools=tools, messages=messages)
            usage = getattr(response, "usage", None)
            for k in ("input_tokens", "output_tokens"):
                log.usage[k] += getattr(usage, k, 0) or 0
            log.served_by.append(getattr(response, "model", None) or self.model)
            upstream = getattr(response, "provider", None)
            if upstream:
                log.upstream.append(str(upstream))
            cost = getattr(usage, "cost", None)
            if cost is not None:
                log.usage["cost"] = log.usage.get("cost", 0) + float(cost)
            log.stop_reason = response.stop_reason
            if response.stop_reason == "refusal":
                notes.append("model refused")
                break
            if response.stop_reason == "max_tokens":
                notes.append("reply cut off at max_tokens")
                break
            messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "pause_turn":
                continue
            calls = [b for b in response.content if b.type == "tool_use"]
            if response.stop_reason != "tool_use" or not calls:
                break
            known = set(log.tools_listed)
            messages.append({"role": "user", "content": [await self._run_tool(b, known) for b in calls]})
        else:
            notes.append(f"stopped after {self.max_turns} model turns")

        text = "" if response is None or response.stop_reason == "refusal" else "\n".join(
            b.text for b in response.content if b.type == "text")
        log.final_text = text
        answer = parse_answer(text)
        approval = any(c.tool == "request_additional_consent" for c in self.rec.calls)
        status = (answer or {}).pop("status", None) if answer else None
        if answer is None and text:
            notes.append("no <answer> block in the reply")
        if status == "answered":
            outcome = "answered"
        elif status == "partial":
            outcome = "partial"
        else:
            outcome = "approval_required" if approval else "denied"
        values = {k: v for k, v in (answer or {}).items() if v is not None}
        return AgentResult(outcome, values or None, approval, notes), log
