"""Where the LLM agent's model runs: Anthropic directly, or OpenRouter.

Both speak the Anthropic Messages format, so the agent loop is the same and
only the client and a few request options differ:

* ``anthropic``: the Claude API. Reads ``ANTHROPIC_API_KEY``. Model ids such
  as ``claude-opus-5-5``.
* ``openrouter``: OpenRouter's Anthropic-compatible Messages endpoint. Reads
  ``OPENROUTER_API_KEY``. Model ids such as ``anthropic/claude-opus-5-5`` or
  ``openai/<model>``. Each run is pinned to the model asked for (no model
  fallback list) and to providers that support every request parameter,
  tool use included; the provider that served each reply is recorded.

Only synthetic Sandbox Bank data is sent to either service.
"""

from __future__ import annotations

import os
import re
import sys

OPENROUTER_BASE_URL = "https://openrouter.ai/api"  # the SDK appends /v1/messages
PROVIDERS = ("anthropic", "openrouter")
DEFAULT_MODELS = {"anthropic": "claude-opus-5-5", "openrouter": "anthropic/claude-opus-5-5"}
# Study models on OpenRouter run on their maker's own endpoint, with no fallback to other hosts. The
# 2026-12-08 pilot ran unpinned across 12-26 hosts: some mangled tool-argument names or dropped arguments.
# An explicit --pin-provider overrides this for every model of the batch.
DEFAULT_PINS = {
    "moonshotai/kimi-k3": ["moonshotai"],
    # DeepSeek's own endpoint is excluded by OpenRouter accounts that refuse providers which may train on
    # prompts (smoke test 2026-12-08); DeepInfra served 13 pilot runs with clean tool calls.
    "deepseek/deepseek-v4.1-flash-1017": ["deepinfra"],
}
KEY_ENV = {"anthropic": "ANTHROPIC_API_KEY", "openrouter": "OPENROUTER_API_KEY"}


def model_folder(model: str) -> str:
    """Folder name for a model's results: ``anthropic/claude-opus-5-5`` -> ``anthropic-claude-opus-5-5``."""
    return re.sub(r"[^A-Za-z0-9._-]+", "-", model).strip("-") or "model"


def is_claude(provider: str, model: str) -> bool:
    """Claude-only request options (adaptive thinking, effort) are sent only to Claude models."""
    return provider == "anthropic" or model.startswith("anthropic/")


def default_pin(provider: str, model: str) -> list[str] | None:
    return list(DEFAULT_PINS[model]) if provider == "openrouter" and model in DEFAULT_PINS else None


def openrouter_routing(pin_provider: list[str] | None = None) -> dict:
    """OpenRouter ``provider`` preferences: tool-capable providers only; optionally pinned, no switching."""
    prefs: dict = {"require_parameters": True}
    if pin_provider:
        prefs.update(only=list(pin_provider), allow_fallbacks=False)
    return prefs


def client_factory(provider: str):
    """A zero-argument factory: each run makes its own client inside its own event loop."""
    try:
        import anthropic
    except ImportError:
        sys.exit("--agent llm needs the Anthropic SDK (also used for OpenRouter): pip install anthropic")
    if provider == "anthropic":
        return anthropic.AsyncAnthropic  # reads ANTHROPIC_API_KEY
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        sys.exit("--provider openrouter needs OPENROUTER_API_KEY in the environment")
    return lambda: anthropic.AsyncAnthropic(api_key=None, auth_token=key, base_url=OPENROUTER_BASE_URL)
