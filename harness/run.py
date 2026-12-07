"""Run the workload under every case and collect the records."""

from __future__ import annotations

import json
from pathlib import Path

import anyio

from .scripted_test_client import ScriptedGatewayClient, ScriptedRawClient
from .exposure import Scanner
from .reference import ROOT, Fixture, compute
from .runtime import CASES, open_env
from .score import score

WORKLOAD = ROOT / "prompts" / "workload.json"
# Calls that describe what is available rather than answer the question.
DISCOVERY_TOOLS = {"describe_capabilities", "list_accounts"}


def load_workload(path: Path = WORKLOAD) -> dict:
    return json.loads(path.read_text())


async def run_one(case: str, prompt: dict, fx: Fixture, scanner: Scanner, bank_url: str | None,
                  llm: dict | None = None) -> dict:
    """``llm`` selects the Claude agent: {"client_factory", "model", "effort", "fallbacks"}. A new client is
    made for each run because each run has its own event loop."""
    llm_log = None
    async with open_env(case, prompt, bank_url) as env:
        if llm is not None:
            from .llm_agent import LLMAgent
            opts = {k: v for k, v in llm.items() if k != "client_factory"}
            client = llm["client_factory"]()
            try:
                result, llm_log = await LLMAgent(env.recorder, client, **opts).run(prompt)
            finally:  # close inside this run's event loop, or httpx warns at exit
                if hasattr(client, "close"):
                    await client.close()
        elif CASES[case]["kind"] == "gateway":
            result = await ScriptedGatewayClient(env.recorder, prompt).run(prompt["id"])
        else:
            result = await ScriptedRawClient(env.recorder, prompt).run(prompt["id"])
        calls = env.recorder.calls
        bank_calls = env.bank_calls()
    ref = compute(fx, prompt)
    correct, why = score(prompt["id"], result.answer, ref)
    levels = sorted({c.response["level"] for c in calls if isinstance(c.response.get("level"), int)
                     and c.response.get("status") == "ok"})
    if CASES[case]["kind"] == "gateway":
        statuses = [c.response.get("status", "error" if "_text" in c.response else "ok") for c in calls]
    else:  # raw responses are bank JSON; errors come back as {"error": {...}}
        statuses = ["error" if "error" in c.response or "_text" in c.response else "ok" for c in calls]
    discovery = sum(c.response_bytes for c in calls if c.tool in DISCOVERY_TOOLS)
    record = {
        "prompt_id": prompt["id"],
        "topic": prompt["topic"],
        "case": case,
        "outcome": result.outcome,
        "approval_requested": result.approval_requested,
        "levels_released": levels if CASES[case]["kind"] == "gateway" else ["raw"],
        "answer": result.answer,
        "reference": ref,
        "correct": correct,
        "correctness_note": why,
        "agent_notes": result.notes,
        "tool_calls": [{"seq": c.seq, "tool": c.tool, "args": c.args,
                        "status": statuses[i], "reason": c.response.get("reason"),
                        "response_bytes": c.response_bytes} for i, c in enumerate(calls)],
        "bank_calls": bank_calls,
        "bytes_excluding_discovery": sum(c.response_bytes for c in calls) - discovery,
        "exposure": scanner.scan([c.response for c in calls]).as_dict(),
        "responses": [c.response for c in calls],
        "expected": prompt["expected"][case],
    }
    if llm_log is not None:
        record["llm"] = {"model": llm_log.model, "provider": llm_log.provider,
                         "served_by": sorted(set(llm_log.served_by)),
                         "upstream_providers": sorted(set(llm_log.upstream)),
                         "turns": llm_log.turns, "stop_reason": llm_log.stop_reason,
                         "tools_listed": llm_log.tools_listed, "usage": llm_log.usage,
                         "reply": llm_log.final_text}
    return record


def run_all(cases: list[str] | None = None, prompt_ids: list[str] | None = None,
            bank_url: str | None = None, workload: dict | None = None, llm: dict | None = None,
            done: list[dict] | None = None, progress=None) -> dict:
    """``done``: runs from an earlier, interrupted LLM batch to keep instead of re-running.
    ``progress(i, total, record)`` is called after each run. In LLM mode an API failure
    (for example no credit left) stops the batch; the finished runs are still returned,
    and ``stopped`` says where and why."""
    workload = workload or load_workload()
    fx = Fixture()
    scanner = Scanner(fx)
    kept = {(r["case"], r["prompt_id"]): r for r in done or []}
    todo = [(case, p) for case in cases or list(CASES) for p in workload["prompts"]
            if not prompt_ids or p["id"] in prompt_ids]
    runs, stopped = [], None
    for i, (case, p) in enumerate(todo, 1):
        record = kept.get((case, p["id"]))
        if record is None:
            if stopped:
                continue
            try:
                record = anyio.run(run_one, case, p, fx, scanner, bank_url, llm)
            except Exception as exc:
                if llm is None:
                    raise
                stopped = {"case": case, "prompt_id": p["id"], "error": root_cause(exc)}
                continue
        runs.append(record)
        if progress:
            progress(i, len(todo), record)
    if llm is None:
        notice = ("FICTIONAL data. Deterministic scripted test client, NOT an AI agent or LLM. Prototype results from "
                  "controlled scenarios; not evidence about real banks, real agents, or production systems.")
    else:
        notice = (f"FICTIONAL data. LLM agent ({llm.get('model', 'claude')}) that discovered the MCP tools "
                  "itself. One run of a non-deterministic model: results can differ between runs. Prototype "
                  "results from controlled scenarios; not evidence about real banks or production systems.")
    out = {
        "notice": notice,
        "workload_version": workload["version"],
        "cases": {k: v["label"] for k, v in CASES.items() if not cases or k in cases},
        "prompts": {p["id"]: p["prompt"] for p in workload["prompts"]},
        "runs": runs,
    }
    if llm is not None:
        out["agent"] = {"kind": "llm", "model": llm.get("model"), "effort": llm.get("effort"),
                        "provider": llm.get("provider", "anthropic")}
    if stopped:
        out["stopped"] = stopped
    return out


def root_cause(exc: BaseException) -> str:
    """The innermost error, unwrapped from task-group exception groups."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return f"{type(exc).__name__}: {exc}"
