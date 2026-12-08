"""Run the study: profiles x conditions x prompt templates x repeats (FICTIONAL data).

Every run is appended to ``runs.jsonl`` as soon as it finishes, so an interrupted LLM batch can
resume. ``metadata.json`` records what is fixed for the whole batch: template and fixture hashes,
code commit, agent settings, and the exact MCP tool schemas each condition listed.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import time
from importlib import metadata as pkg_metadata
from pathlib import Path

import anyio

from harness.exposure import Scanner
from harness.run import DISCOVERY_TOOLS

from .profiles import ROOT, ProfileData, load_all
from .prompts import TEMPLATES, load_templates, months_between, render_profile
from .reference import StudyFixture, compute
from .runtime import CONDITIONS, LIMIT_REASONS, STUDY_LIMITS, open_env, schema_hash, tool_schemas
from .outcome import classify, control_limited, review_flags, withheld_in_answer
from .score import CONTROL, fields_given, score
from .scripted import StudyGatewayClient, StudyRawClient

SCRIPTED_NOTICE = ("FICTIONAL data. Deterministic scripted test client, NOT an AI agent or LLM. It checks the study "
                   "setup (tools, fixtures, reference answers, scoring); it is not evidence about AI agents.")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def code_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True)
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                               capture_output=True, text=True).stdout.strip()
        return out.stdout.strip() + ("+uncommitted-changes" if dirty else "")
    except Exception:
        return None


def question_scope(p: ProfileData, prompt: dict, consent: dict) -> dict:
    """The accounts and months a question is about (labels and bank ids), and the consent window."""
    labels = set(prompt["scope"]["accounts"])
    for k, v in prompt["params"].items():
        if k.endswith("_accounts"):
            labels |= set(v)
    w = prompt["scope"]["window"]
    return {"accounts": labels | {p.account_id(x) for x in labels},
            "months": set(months_between(w["from"][:7], _prev_month(w["to_exclusive"][:7]))),
            "consent_window": (consent["window"]["from"], consent["window"]["to_exclusive"])}


def _prev_month(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[5:])
    return f"{y - 1:04d}-12" if m == 1 else f"{y:04d}-{m - 1:02d}"


def run_key(r: dict) -> tuple:
    return (r["profile"], r["condition"], r["prompt_id"], r["repeat"])


async def run_one(p: ProfileData, condition: str, prompt: dict, consent: dict, scanner: Scanner, fx: StudyFixture,
                  repeat: int, lazy: bool, llm: dict | None, keep_responses: bool) -> tuple[dict, list[dict]]:
    llm_log = None
    started = time.monotonic()
    async with open_env(condition, p, consent, lazy=lazy) as env:
        listed = tool_schemas((await env.recorder.client.list_tools()).tools)
        if llm is not None:
            from harness.llm_agent import LLMAgent
            client = llm["client_factory"]()
            try:
                result, llm_log = await LLMAgent(env.recorder, client,
                                                 **{k: v for k, v in llm.items() if k != "client_factory"}).run(prompt)
            finally:
                if hasattr(client, "close"):
                    await client.close()
        elif CONDITIONS[condition]["kind"] == "gateway":
            result = await StudyGatewayClient(env.recorder, prompt).run()
        else:
            ids = {v: k for k, v in p.meta["account_labels"].items()}
            result = await StudyRawClient(env.recorder, prompt, ids).run()
        calls = env.recorder.calls
        bank_calls = env.bank_calls()
    elapsed = time.monotonic() - started
    ref = compute(fx, prompt)
    gateway = CONDITIONS[condition]["kind"] == "gateway"
    if gateway:
        statuses = [c.response.get("status", "error" if "_text" in c.response else "ok") for c in calls]
    else:
        statuses = ["error" if "error" in c.response or "_text" in c.response else "ok" for c in calls]
    levels = sorted({c.response["level"] for c in calls if isinstance(c.response.get("level"), int)
                     and c.response.get("status") == "ok"}) if gateway else ["raw"]
    # 1. outcome label first; 2. task-success check (only an answered run can succeed)
    reasons = [c.response.get("reason") for c in calls]
    outcome = classify(prompt["id"], result.answer, statuses, result.approval_requested, reasons)
    passed, why = score(prompt["id"], result.answer, ref)
    correct = outcome == "answered" and passed
    discovery = sum(c.response_bytes for c in calls if c.tool in DISCOVERY_TOOLS)
    rec = {
        "run_id": f"{p.pid}/{condition}/{prompt['id']}/r{repeat}",
        "profile": p.pid, "condition": condition, "prompt_id": prompt["id"], "topic": prompt["topic"],
        "repeat": repeat, "bank_loading": "lazy" if lazy else "eager",
        "prompt": prompt["prompt"],
        "outcome": outcome, "agent_status": result.outcome, "correct": correct, "correctness_note": why,
        "fields_given": fields_given(prompt["id"], result.answer),
        "withheld_in_answer": withheld_in_answer(prompt["id"], result.answer, levels, gateway),
        "answer": result.answer, "reference": ref, "approval_requested": result.approval_requested,
        "levels_released": levels,
        "agent_notes": result.notes,
        "tool_calls": [{"seq": c.seq, "tool": c.tool, "args": c.args, "status": statuses[i],
                        "reason": c.response.get("reason"), "response_bytes": c.response_bytes}
                       for i, c in enumerate(calls)],
        "policy_refusals": sum(1 for c in calls if c.response.get("status") in ("approval_required", "denied")
                               and c.response.get("reason") not in LIMIT_REASONS),
        "limit_hits": sum(1 for r in reasons if r in LIMIT_REASONS),
        "bank_calls": bank_calls,
        "bytes_excluding_discovery": sum(c.response_bytes for c in calls) - discovery,
        "exposure": scanner.scan([c.response for c in calls], question_scope(p, prompt, consent)).as_dict(),
        "tool_schema_hash": schema_hash(listed),
        "expected": prompt["expected"][condition],
    }
    if prompt["id"] in CONTROL:
        rec["control_limited"] = control_limited(prompt["id"], outcome, rec["exposure"])
    if keep_responses:
        rec["responses"] = [c.response for c in calls]
    if llm_log is not None:
        rec["latency_seconds"] = round(elapsed, 2)
        rec["llm"] = {"model": llm_log.model, "provider": llm_log.provider,
                      "served_by": sorted(set(llm_log.served_by)),
                      "upstream_providers": sorted(set(llm_log.upstream)), "turns": llm_log.turns,
                      "stop_reason": llm_log.stop_reason, "usage": llm_log.usage, "reply": llm_log.final_text}
    rec["review_flags"] = review_flags(result.answer, llm_log.final_text if llm_log is not None else None,
                                       correct, why)
    return rec, listed


def run_study(out: Path, profiles: list[str] | None = None, conditions: list[str] | None = None,
              prompts: list[str] | None = None, repeats: int = 1, lazy: bool = False, llm: dict | None = None,
              resume: bool = False, keep_responses: bool | None = None, progress=None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    tpl = load_templates()
    consent = tpl["consent"]
    keep_responses = (llm is not None) if keep_responses is None else keep_responses
    runs_path = out / "runs.jsonl"
    done = {}
    if resume and runs_path.exists():
        for line in runs_path.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                done[run_key(r)] = r
    elif runs_path.exists():
        runs_path.unlink()
    plist = load_all(profiles)
    conds = conditions or list(CONDITIONS)
    todo = [(p, c, pr, rep) for p in plist for c in conds for pr in render_profile(p, tpl, prompts)
            for rep in range(1, repeats + 1)]
    schemas: dict[str, dict] = {}
    if resume and (out / "metadata.json").exists():  # keep the schemas listed by earlier, resumed runs
        old = json.loads((out / "metadata.json").read_text()).get("tool_schemas") or {}
        schemas.update({c: v for c, v in old.items() if v})
    stopped = None
    with runs_path.open("a") as fh:
        cache = {}
        for i, (p, c, pr, rep) in enumerate(todo, 1):
            key = (p.pid, c, pr["id"], rep)
            if key in done:
                continue
            if p.pid not in cache:
                fx = StudyFixture(p)
                cache = {p.pid: (fx, Scanner(fx))}
            fx, scanner = cache[p.pid]
            try:
                rec, listed = anyio.run(run_one, p, c, pr, consent, scanner, fx, rep, lazy, llm, keep_responses)
            except Exception as exc:
                if llm is None:
                    raise
                from harness.run import root_cause
                stopped = {"run": "/".join(map(str, key)), "error": root_cause(exc)}
                break
            schemas.setdefault(c, {"hash": rec["tool_schema_hash"], "tools": listed})
            fh.write(json.dumps(rec, separators=(",", ":"), sort_keys=True) + "\n")
            fh.flush()
            done[key] = rec
            if progress:
                progress(i, len(todo), rec)
    order = {k: n for n, k in enumerate((p.pid, c, pr["id"], rep) for p, c, pr, rep in todo)}
    runs = sorted((r for k, r in done.items() if k in order), key=lambda r: order[run_key(r)])
    if not stopped:  # rewrite in a stable order
        runs_path.write_text("".join(json.dumps(r, separators=(",", ":"), sort_keys=True) + "\n" for r in runs))
    meta = {
        "notice": SCRIPTED_NOTICE if llm is None else (
            "FICTIONAL data. LLM agent runs; each repeat is an independent run of a non-deterministic model. "
            "Prototype results from controlled scenarios, not evidence about real banks or production systems."),
        "study_version": tpl["version"],
        "templates_sha256": sha(TEMPLATES),
        "profiles": {p.pid: {"title": p.meta["title"], "fixture_sha256": sha(p.source_path),
                             "ground_truth_sha256": sha(p.dir / "ground_truth.json")} for p in plist},
        "conditions": {c: CONDITIONS[c]["label"] for c in conds},
        "prompts": prompts or [t["id"] for t in tpl["templates"]],
        "repeats": repeats, "bank_loading": "lazy" if lazy else "eager", "query_limits": dict(STUDY_LIMITS),
        "agent": {"kind": "scripted"} if llm is None else {
            "kind": "llm", "model": llm.get("model"), "provider": llm.get("provider"),
            "pin_provider": llm.get("pin_provider"), "effort": llm.get("effort"),
            "fallbacks": llm.get("fallbacks"), "max_turns": llm.get("max_turns")},
        "tool_schemas": {c: schemas.get(c) for c in conds},
    }
    if llm is not None:
        meta["environment"] = {"code_commit": code_commit(), "python": platform.python_version(),
                               "mcp": _version("mcp"), "anthropic": _version("anthropic"),
                               "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if stopped:
        meta["stopped"] = stopped
    (out / "metadata.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    return {"meta": meta, "runs": runs}


def rescore_runs(out: Path) -> dict:
    """Score finished runs again with the current scoring code, without calling any model or tool.

    Uses what each run kept: the tool responses (LLM runs keep them), the answer, the call statuses and
    the levels released. Recomputes exposure, outcome label, task check, withheld-data note, control
    result and review flags; everything the run recorded about the model (reply, usage, latency) stays.
    Runs without stored responses keep their exposure."""
    tpl = load_templates()
    consent = tpl["consent"]
    runs_path = out / "runs.jsonl"
    runs = [json.loads(line) for line in runs_path.read_text().splitlines() if line.strip()]
    meta = json.loads((out / "metadata.json").read_text())
    plist = {p.pid: p for p in load_all(sorted({r["profile"] for r in runs}))}
    cache: dict[str, tuple] = {}
    for rec in runs:
        p = plist[rec["profile"]]
        if p.pid not in cache:
            fx = StudyFixture(p)
            cache[p.pid] = (fx, Scanner(fx), {pr["id"]: pr for pr in render_profile(p, tpl, None)})
        fx, scanner, prompts = cache[p.pid]
        prompt = prompts[rec["prompt_id"]]
        gateway = CONDITIONS[rec["condition"]]["kind"] == "gateway"
        statuses = [c["status"] for c in rec["tool_calls"]]
        reasons = [c.get("reason") for c in rec["tool_calls"]]
        answer = rec["answer"]
        outcome = classify(prompt["id"], answer, statuses, rec["approval_requested"], reasons)
        passed, why = score(prompt["id"], answer, rec["reference"])
        rec["outcome"], rec["correct"], rec["correctness_note"] = outcome, outcome == "answered" and passed, why
        rec["fields_given"] = fields_given(prompt["id"], answer)
        rec["withheld_in_answer"] = withheld_in_answer(prompt["id"], answer, rec["levels_released"], gateway)
        if "responses" in rec:
            rec["exposure"] = scanner.scan(rec["responses"], question_scope(p, prompt, consent)).as_dict()
        if prompt["id"] in CONTROL:
            rec["control_limited"] = control_limited(prompt["id"], outcome, rec["exposure"])
        reply = rec["llm"].get("reply") if "llm" in rec else None
        rec["review_flags"] = review_flags(answer, reply, rec["correct"], why)
    runs_path.write_text("".join(json.dumps(r, separators=(",", ":"), sort_keys=True) + "\n" for r in runs))
    meta["rescored"] = {"code_commit": code_commit(), "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (out / "metadata.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    return {"meta": meta, "runs": runs}


def _version(pkg: str) -> str | None:
    try:
        return pkg_metadata.version(pkg)
    except pkg_metadata.PackageNotFoundError:
        return None
