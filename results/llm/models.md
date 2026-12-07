# LLM agents compared across models (generated)

> **FICTIONAL data.** Built by `python -m harness --agent llm` from every `results/llm/<model>/runs.json`. Each model ran the same 10 prompts in the same cases and saw only the question and each server's tool list. One run per model: a model's results can differ between runs. Prototype results from controlled scenarios, not evidence about real banks or production systems.

## Correct answers

| Model | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| anthropic/claude-opus-5-5 | 10 of 10 (2 manually verified)\* | 7 of 10 (2 manually verified)\* | 2 of 10 | 10 of 10 (2 manually verified)\* |
| claude-opus-5-5 | 7 of 10 | 5 of 10 | 2 of 10 | 5 of 10 |
| deepseek/deepseek-v4.1-flash-1017 | 10 of 10 (2 manually verified)\* | 6 of 10 (1 manually verified)\* | 2 of 10 | 10 of 10 (3 manually verified)\* |

\* includes answers manually verified by a person (see the model's `report.md`, "Manually verified answers").

## Sensitive items that reached the agent

Identifiers, full account and routing numbers, sensitive merchants, and sensitive categories, summed over prompts.

| Model | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| anthropic/claude-opus-5-5 | 27 | 15 | 0 | 39 |
| claude-opus-5-5 | n/a (older run) | n/a (older run) | n/a (older run) | n/a (older run) |
| deepseek/deepseek-v4.1-flash-1017 | 31 | 18 | 0 | 39 |

## Transaction rows returned

| Model | Gateway L1 | Gateway L3 | Gateway L5 | Raw baseline |
|---|---|---|---|---|
| anthropic/claude-opus-5-5 | 59 | 47 | 0 | 782 |
| claude-opus-5-5 | 50 | 47 | 0 | 803 |
| deepseek/deepseek-v4.1-flash-1017 | 54 | 88 | 0 | 782 |

## Model usage

| Model | Provider | Effort | Input tokens | Output tokens | Cost (USD) | Folder |
|---|---|---|---|---|---|---|
| anthropic/claude-opus-5-5 | openrouter | medium | 1162502 | 44986 | 5.5497 | `anthropic-claude-opus-5-5/` |
| claude-opus-5-5 | anthropic | medium | 1150964 | 45168 | - | `claude-opus-5-5/` |
| deepseek/deepseek-v4.1-flash-1017 | openrouter | medium | 369799 | 73418 | 0.0950 | `deepseek-deepseek-v4.1-flash-1017/` |
