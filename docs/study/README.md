# 20-profile study

> **FICTIONAL data.** Prototype evaluation on synthetic customers; not evidence about real banks,
> real agents, or production systems.

This folder holds the locked study design that follows the external review: four access
conditions, 20 synthetic profiles, one shared set of 12 task prompts plus 2 control prompts, and a
scoring rubric written before any results. The study measures data minimization: how much each
condition exposes, and what task success that costs.

| File | What it fixes |
|---|---|
| [access-conditions.md](access-conditions.md) | Exact rules for raw, diagnostic, medium (L3) and strict (L5): tools, fields, accounts, period, limits |
| [scoring-rubric.md](scoring-rubric.md) | Exposure measures (primary), outcome labels, the lenient task check, control prompts, review |
| [profiles.md](profiles.md) | The 20 profiles and their stress features |
| `prompts/study_v1.json` | The 12 task templates and 2 control templates (T13-T14) with answer fields and expected gateway behaviour |
| `prompts/study_v1_rendered.json` | The exact prompt text every condition receives, per profile |

## Commands

```bash
python -m fixture.profiles          # regenerate fixture/profiles/ (deterministic); --check to verify
python -m study.validate            # labels vs gateway derivation, per profile
python -m study.prompts             # regenerate the rendered prompts; --check to verify
python -m study                     # scripted client, 20 x 4 x 14 runs, eager and lazy bank loading
python -m study --check             # verify committed scripted results are current (about 4 minutes)
```

LLM runs (on a machine with `OPENROUTER_API_KEY`; not run from the cloud):

```bash
# Pilot: 3-5 profiles, 1 repeat. Pilot results stay out of the paper.
python -m study --agent llm --provider openrouter --model <deepseek model id> \
    --pin-provider <provider> --profiles p01,p05,p08,p17,p18 --repeats 1 --out results/study/pilot/<name>

# Main study: all profiles, 3 repeats.
python -m study --agent llm --provider openrouter --model <deepseek model id> --pin-provider <provider> --repeats 3

# Cross-model check: same command with another model (or several at once); one folder per model.
python -m study --agent llm --provider openrouter --models <deepseek id>,<kimi id> \
    --profiles p01,p02,p03,p04,p05,p06,p07,p08,p09,p10 --repeats 3
```

Each model writes `results/study/llm/<model>/` and `results/study/llm/models.md` compares them.

**Rate limits and credit.** Every finished run is written to `runs.jsonl` straight away. If the API
fails (rate limit after the SDK's own retries, no credit left, network), the batch stops, keeps the
finished runs, and prints where it stopped. Fix the cause and run the same command with `--resume`:
only the missing runs call the model. Re-running without `--resume` refuses to overwrite earlier
runs; `--fresh` starts that model's folder over.

`--rescore` scores the finished runs in each model folder again with the current scoring code (exposure
from the stored tool responses, outcome label, task check), then rewrites the reports. It calls no model
or tool, so a scoring fix never needs a paid re-run.

Study models listed in `harness/providers.py` `DEFAULT_PINS` (Kimi K3 on `moonshotai`, DeepSeek v4.1
Flash 1017 on `deepinfra`, because DeepSeek's own endpoint is excluded by OpenRouter accounts that
refuse providers which may train on prompts) are pinned automatically; the unpinned pilot
spread over 12-26 hosts and some of them mangled or dropped tool arguments. `--pin-provider` makes
OpenRouter use only the named upstream provider for every model of the batch (no fallback); the provider
that served each reply is still recorded per run. Every run records the model, settings, tool-schema
hash, prompt text, full reply, tokens, cost when reported, and latency (see access-conditions.md).

## What the scripted batch is for

The scripted client is a deterministic functional test, not an AI agent. With nothing withheld (raw
and diagnostic) it must complete all 240 task runs (T01-T12); any miss points at the fixture, the
reference answers, the tools, or the scoring. Its medium and strict results show which prompts each
policy can answer without approval. Results: `results/study/scripted/report.md`.
