"""Run the workload under every case and collect the records."""

from __future__ import annotations

import json
from pathlib import Path

import anyio

from .agent import GatewayAgent, RawAgent
from .exposure import Scanner
from .reference import ROOT, Fixture, compute
from .runtime import CASES, open_env
from .score import score

WORKLOAD = ROOT / "prompts" / "workload.json"
# Calls that describe what is available rather than answer the question.
DISCOVERY_TOOLS = {"describe_capabilities", "list_accounts"}


def load_workload(path: Path = WORKLOAD) -> dict:
    return json.loads(path.read_text())


async def run_one(case: str, prompt: dict, fx: Fixture, scanner: Scanner, bank_url: str | None) -> dict:
    async with open_env(case, prompt, bank_url) as env:
        if CASES[case]["kind"] == "gateway":
            result = await GatewayAgent(env.recorder).run(prompt["id"])
        else:
            result = await RawAgent(env.recorder, prompt).run(prompt["id"])
        calls = env.recorder.calls
        bank_calls = env.bank_calls()
    ref = compute(fx, prompt)
    correct, why = score(prompt["id"], result.answer, ref)
    levels = sorted({c.response["level"] for c in calls if isinstance(c.response.get("level"), int)
                     and c.response.get("status") == "ok"})
    if CASES[case]["kind"] == "gateway":
        statuses = [c.response.get("status", "ok") for c in calls]
    else:  # raw responses are bank JSON; errors come back as {"error": {...}}
        statuses = ["error" if "error" in c.response else "ok" for c in calls]
    discovery = sum(c.response_bytes for c in calls if c.tool in DISCOVERY_TOOLS)
    return {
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


def run_all(cases: list[str] | None = None, prompt_ids: list[str] | None = None,
            bank_url: str | None = None, workload: dict | None = None) -> dict:
    workload = workload or load_workload()
    fx = Fixture()
    scanner = Scanner(fx)
    runs = []
    for case in cases or list(CASES):
        for p in workload["prompts"]:
            if prompt_ids and p["id"] not in prompt_ids:
                continue
            runs.append(anyio.run(run_one, case, p, fx, scanner, bank_url))
    return {
        "notice": ("FICTIONAL data. Deterministic scripted test agent, NOT an LLM. Prototype results from "
                   "controlled scenarios; not evidence about real banks, real agents, or production systems."),
        "workload_version": workload["version"],
        "cases": {k: v["label"] for k, v in CASES.items() if not cases or k in cases},
        "prompts": {p["id"]: p["prompt"] for p in workload["prompts"]},
        "runs": runs,
    }
