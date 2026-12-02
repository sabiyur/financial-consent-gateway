"""Consent registry, approvals, disclosure records, and source cache (SQLite).

SQLite gives the prototype a store shared by the MCP server process and the
trusted consent console, with atomic reservations: every release is committed
inside ``BEGIN IMMEDIATE`` so two concurrent calls cannot both spend the last
allowance, and a revocation recorded first blocks the release.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import sqlite3
import uuid
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    protected_terms TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS clients (
    token_sha256 TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    display_name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS grants (
    consent_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    client_id TEXT NOT NULL,
    policy_version INTEGER NOT NULL,
    record TEXT NOT NULL,
    created_at REAL NOT NULL,
    status TEXT NOT NULL,
    status_changed_at REAL
);
CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY,
    consent_id TEXT NOT NULL,
    policy_version INTEGER NOT NULL,
    client_id TEXT NOT NULL,
    scope TEXT NOT NULL,
    reason TEXT NOT NULL,
    prompt TEXT NOT NULL,
    mfa_required INTEGER NOT NULL,
    status TEXT NOT NULL,
    created_at REAL NOT NULL,
    decided_at REAL,
    expires_at REAL NOT NULL,
    uses_left INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS disclosures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    consent_id TEXT NOT NULL,
    policy_version INTEGER NOT NULL,
    client_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    params_hash TEXT NOT NULL,
    level INTEGER NOT NULL,
    approval_id TEXT,
    payload TEXT NOT NULL,
    committed_at REAL NOT NULL,
    UNIQUE (consent_id, request_id)
);
CREATE TABLE IF NOT EXISTS query_families (
    consent_id TEXT NOT NULL,
    family TEXT NOT NULL,
    variant TEXT NOT NULL,
    PRIMARY KEY (consent_id, family)
);
CREATE TABLE IF NOT EXISTS source_loads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    consent_id TEXT NOT NULL,
    policy_version INTEGER NOT NULL,
    loaded_at REAL NOT NULL,
    data TEXT
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at REAL NOT NULL,
    client_id TEXT,
    consent_id TEXT,
    operation TEXT,
    outcome TEXT NOT NULL,
    detail TEXT
);
"""


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


_LETTERS = str.maketrans("0123456789abcdef", "ghjkmnpqrstvwxyz")


def letters(hexstr: str) -> str:
    """Hex rendered with letters only, so ids never look like account numbers
    to the output check's digit-run rule."""
    return hexstr.lower().translate(_LETTERS)


def new_id(prefix: str) -> str:
    return f"{prefix}_{letters(uuid.uuid4().hex[:16])}"


class Store:
    def __init__(self, path: str):
        self.path = path
        with self.read() as db:
            db.executescript(SCHEMA)

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        return db

    @contextlib.contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """An exclusive write transaction (BEGIN IMMEDIATE)."""
        db = self.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    @contextlib.contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        db = self.connect()
        try:
            yield db
        finally:
            db.close()

    # -- users and clients ---------------------------------------------------
    def add_user(self, user_id: str, protected_terms: list[str]) -> None:
        with self.tx() as db:
            db.execute("INSERT OR REPLACE INTO users VALUES (?, ?)", (user_id, json.dumps(protected_terms)))

    def protected_terms(self, user_id: str) -> list[str]:
        with self.read() as db:
            row = db.execute("SELECT protected_terms FROM users WHERE user_id=?", (user_id,)).fetchone()
        return json.loads(row["protected_terms"]) if row else []

    def add_client(self, token: str, client_id: str, user_id: str, display_name: str) -> None:
        with self.tx() as db:
            db.execute("INSERT OR REPLACE INTO clients VALUES (?, ?, ?, ?)",
                       (sha256(token), client_id, user_id, display_name))

    def client_for_token(self, token: str) -> sqlite3.Row | None:
        with self.read() as db:
            return db.execute("SELECT * FROM clients WHERE token_sha256=?", (sha256(token),)).fetchone()

    # -- grants ----------------------------------------------------------------
    def put_grant(self, record: dict, created_at: float) -> None:
        with self.tx() as db:
            db.execute("INSERT OR REPLACE INTO grants VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (record["consent_id"], record["user_id"], record["client_id"],
                        record["policy_version"], json.dumps(record), created_at,
                        record.get("status", "active"), None))

    def get_grant(self, consent_id: str) -> sqlite3.Row | None:
        with self.read() as db:
            return db.execute("SELECT * FROM grants WHERE consent_id=?", (consent_id,)).fetchone()

    def grants_for_client(self, client_id: str, user_id: str) -> list[sqlite3.Row]:
        with self.read() as db:
            return db.execute("SELECT * FROM grants WHERE client_id=? AND user_id=? ORDER BY consent_id",
                              (client_id, user_id)).fetchall()

    def all_grants(self) -> list[sqlite3.Row]:
        with self.read() as db:
            return db.execute("SELECT * FROM grants ORDER BY consent_id").fetchall()

    def set_grant_status(self, consent_id: str, status: str, at: float) -> bool:
        with self.tx() as db:
            cur = db.execute("UPDATE grants SET status=?, status_changed_at=? WHERE consent_id=?",
                             (status, at, consent_id))
            return cur.rowcount == 1

    def update_grant_record(self, consent_id: str, changes: dict, at: float) -> int:
        """Change a grant; bumps policy_version so older approvals, cached
        results, and replays no longer apply."""
        with self.tx() as db:
            row = db.execute("SELECT record, policy_version FROM grants WHERE consent_id=?",
                             (consent_id,)).fetchone()
            rec = json.loads(row["record"])
            rec.update(changes)
            rec["policy_version"] = row["policy_version"] + 1
            db.execute("UPDATE grants SET record=?, policy_version=?, status_changed_at=? WHERE consent_id=?",
                       (json.dumps(rec), rec["policy_version"], at, consent_id))
            return rec["policy_version"]

    # -- approvals -------------------------------------------------------------
    def add_approval(self, row: dict) -> None:
        with self.tx() as db:
            db.execute("INSERT INTO approvals VALUES (:approval_id, :consent_id, :policy_version, :client_id,"
                       " :scope, :reason, :prompt, :mfa_required, :status, :created_at, :decided_at,"
                       " :expires_at, :uses_left)", row)

    def get_approval(self, approval_id: str) -> sqlite3.Row | None:
        with self.read() as db:
            return db.execute("SELECT * FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()

    def list_approvals(self, status: str | None = None) -> list[sqlite3.Row]:
        with self.read() as db:
            if status:
                return db.execute("SELECT * FROM approvals WHERE status=? ORDER BY created_at",
                                  (status,)).fetchall()
            return db.execute("SELECT * FROM approvals ORDER BY created_at").fetchall()

    def decide_approval(self, approval_id: str, status: str, at: float, expires_at: float | None) -> bool:
        with self.tx() as db:
            cur = db.execute("UPDATE approvals SET status=?, decided_at=?, expires_at=COALESCE(?, expires_at)"
                             " WHERE approval_id=? AND status='pending'",
                             (status, at, expires_at, approval_id))
            return cur.rowcount == 1

    # -- audit -----------------------------------------------------------------
    def audit(self, at: float, client_id: str | None, consent_id: str | None, operation: str | None,
              outcome: str, detail: str = "") -> None:
        with self.tx() as db:
            db.execute("INSERT INTO audit (at, client_id, consent_id, operation, outcome, detail)"
                       " VALUES (?, ?, ?, ?, ?, ?)", (at, client_id, consent_id, operation, outcome, detail))

    def audit_rows(self, consent_id: str | None = None) -> list[sqlite3.Row]:
        with self.read() as db:
            if consent_id:
                return db.execute("SELECT * FROM audit WHERE consent_id=? ORDER BY id", (consent_id,)).fetchall()
            return db.execute("SELECT * FROM audit ORDER BY id").fetchall()

    def disclosures(self, consent_id: str) -> list[sqlite3.Row]:
        with self.read() as db:
            return db.execute("SELECT * FROM disclosures WHERE consent_id=? ORDER BY id", (consent_id,)).fetchall()
