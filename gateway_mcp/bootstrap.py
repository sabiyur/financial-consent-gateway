"""Create the gateway store and load demo consents (FICTIONAL)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from .policy import PURPOSES
from .store import Store

DEFAULT_SEED = Path(__file__).resolve().parent / "seeds" / "demo_consents.json"
DEFAULT_DB = Path(".gateway") / "gateway.sqlite3"

GRANT_DEFAULTS = {
    "policy_version": 1,
    "restriction_level": 5,
    "valid_for_seconds": 86400,
    "max_disclosures": 3,
    "minimum_interval_seconds": 300,
    "max_source_refreshes": 1,
    "financial_actions": [],
    "status": "active",
}


def build_grant(spec: dict, user_id: str, account_labels: dict[str, str]) -> dict:
    rec = {**GRANT_DEFAULTS, **spec}
    rec["user_id"] = user_id
    rec["account_labels"] = {r: account_labels[r] for r in rec["account_refs"]}
    if rec["financial_actions"]:
        raise ValueError("financial actions are not supported by this gateway")
    if "task" in rec:
        raise ValueError("consents list purposes, not a task (see policy.PURPOSES)")
    unknown = set(rec.get("purposes") or []) - set(PURPOSES)
    if not rec.get("purposes") or unknown:
        raise ValueError(f"a consent needs one or more purposes from {sorted(PURPOSES)}")
    return rec


def seed_store(store: Store, seed: dict, now: float) -> None:
    for u in seed["users"]:
        store.add_user(u["user_id"], u.get("protected_terms", []))
    clients = {c["client_id"]: c for c in seed["clients"]}
    for c in seed["clients"]:
        store.add_client(c["token"], c["client_id"], c["user_id"], c["display_name"])
    for g in seed["grants"]:
        user_id = clients[g["client_id"]]["user_id"]
        store.put_grant(build_grant(g, user_id, seed["account_labels"]), now)


def open_store(db_path: str | os.PathLike | None = None, seed_path: str | os.PathLike | None = None,
               now: float | None = None, reset: bool = False) -> Store:
    """Open (and on first use, seed) the store. ``reset`` deletes it first."""
    import time

    path = Path(db_path or os.environ.get("GATEWAY_DB", DEFAULT_DB))
    path.parent.mkdir(parents=True, exist_ok=True)
    if reset:
        for suffix in ("", "-wal", "-shm"):
            Path(str(path) + suffix).unlink(missing_ok=True)
    store = Store(str(path))
    if not store.all_grants():
        seed = json.loads(Path(seed_path or os.environ.get("GATEWAY_SEED", DEFAULT_SEED)).read_text())
        seed_store(store, seed, now if now is not None else time.time())
    return store
