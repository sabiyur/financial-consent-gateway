"""The Financial Data Consent Gateway core (paper sections 4 to 12).

``Gateway.call`` is the single path from an authenticated client request to a
release. The MCP server (server.py) is a thin binding over it, and the trusted
consent console (console.py) uses the approval and grant methods that agents
cannot reach.

Request path (paper Diagram 2):

    authenticate -> resolve grant -> check status and expiry -> purposes,
    level, category, account, period checks -> (approval_required | denied)
    -> idempotent replay? -> allowance and rate pre-check -> load source
    (refresh allowance) -> derive and calculate -> output check -> atomic
    commit (re-check status, allowance, rate, approval use, inference
    families) -> release
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from decimal import Decimal

from . import calc
from .derive import SENSITIVE_CATEGORIES, RecurringGroup, Txn, enrich, find_recurring
from .policy import (ACCOUNT_NUMBER_FIELDS, APPROVAL_GRANT_TTL, APPROVAL_PENDING_TTL, LEVEL_NAMES, MAX_L1_RECORDS,
                     NON_OVERRIDABLE, OPERATIONS, OUTPUT_SCHEMAS, PURPOSES, SERVED_CATEGORIES,
                     account_number_fields_released, approval_needs_mfa, min_group_size, purpose_operations,
                     sensitive_released)
from .release import ReleaseBlocked, check_error, check_release
from .source import SandboxBankConnector, SourceAccount, SourceError
from .store import Store, letters, new_id, sha256

UNCLASSIFIED = "uncategorized"
SENSITIVE_CHOICES = set(SENSITIVE_CATEGORIES) | {UNCLASSIFIED}
AGGREGATE_OPS = {"compute_spending_total", "group_spending", "compute_cashflow"}

SPENDING_BASIS = ("Posted purchases and fees minus posted refunds, by transaction date. Excludes internal "
                  "transfers, card payments, pending items, and authorization holds. Currencies are not converted.")
CASHFLOW_BASIS = ("Inflows are posted income and interest. Outflows are spending (posted purchases and fees "
                  "minus refunds). Internal transfers and pending items are excluded. Outflows covering fewer "
                  "than 3 items are withheld (null).")


class Clock:
    def now(self) -> float:
        return time.time()


@dataclass(frozen=True)
class ClientContext:
    """Resolved from the authenticated credential, never from tool arguments."""
    client_id: str
    user_id: str
    display_name: str


@dataclass
class Grant:
    row_created_at: float
    status: str
    record: dict

    def __getattr__(self, k):
        try:
            return self.record[k]
        except KeyError:
            raise AttributeError(k)

    @property
    def window(self) -> tuple[dt.date, dt.date]:
        w = self.record["data_window"]
        return dt.date.fromisoformat(w["from"]), dt.date.fromisoformat(w["to_exclusive"])

    @property
    def expires_at(self) -> float:
        return self.row_created_at + self.record["valid_for_seconds"]

    @property
    def labels(self) -> dict[str, str]:
        """account ref -> label shown to agents (type and currency only)."""
        return self.record["account_labels"]

    @property
    def sensitive_allowed(self) -> set[str]:
        """Decided by the level ceiling alone (policy.sensitive_released)."""
        return sensitive_released(self.restriction_level, SENSITIVE_CHOICES)

    @property
    def operations(self) -> list[str]:
        """Operations the consent's purposes allow (policy.PURPOSES)."""
        return purpose_operations(self.purposes)

    @property
    def account_number_fields(self) -> list[str]:
        return account_number_fields_released(self.restriction_level)


@dataclass
class SourceData:
    accounts: list[SourceAccount]          # consented accounts, with details
    txns: list[Txn]
    failed_accounts: list[str]
    data_through: dt.date | None
    history_start: dt.date


@dataclass
class Plan:
    """A fully validated request, ready to compute."""
    grant: Grant
    operation: str
    level: int
    args: dict
    months: list[str]
    period: tuple[dt.date, dt.date]
    account_refs: list[str]
    sensitive_allowed: set[str]
    approval: sqlite3.Row | None = None
    families: list[str] = field(default_factory=list)
    variant: str = ""


class Denied(Exception):
    def __init__(self, reason: str, message: str, **extra):
        super().__init__(message)
        self.reason, self.message, self.extra = reason, message, extra


class Gateway:
    def __init__(self, store: Store, connector: SandboxBankConnector | None = None,
                 clock: Clock | None = None, ref_secret: str | None = None,
                 mfa_code: str | None = None, lazy_source: bool = False, enforce_policy: bool = True):
        """``lazy_source``: load from the bank only the accounts and months a request needs
        (balances only for a balance request), instead of every consented account for the whole
        consent window on the first request. ``enforce_policy=False`` is the study's diagnostic
        mode: the same tools and output schemas, but no inference-control check and no small-group
        suppression (pair it with an L1, all-purpose consent). Both default to the prototype's
        original behaviour."""
        self.store = store
        self.lazy_source = lazy_source
        self.enforce_policy = enforce_policy
        self.connector = connector or SandboxBankConnector()
        self.clock = clock or Clock()
        self._ref_secret = (ref_secret or os.environ.get("GATEWAY_REF_SECRET") or os.urandom(16).hex()).encode()
        self._mfa_code = mfa_code or os.environ.get("GATEWAY_DEMO_MFA_CODE", "246810")
        self._cache: dict[tuple[str, int], SourceData] = {}
        self._load_lock = threading.Lock()

    # ------------------------------------------------------------------ auth
    def authenticate(self, token: str | None) -> ClientContext:
        row = self.store.client_for_token(token or "")
        if not row:
            raise Denied("unauthenticated", "Client credential missing or not recognised.")
        return ClientContext(row["client_id"], row["user_id"], row["display_name"])

    # ---------------------------------------------------------------- grants
    def _grant(self, row) -> Grant:
        return Grant(row["created_at"], row["status"], json.loads(row["record"]))

    def _grant_state(self, g: Grant) -> str:
        if g.status != "active":
            return g.status
        if self.clock.now() >= g.expires_at:
            return "expired"
        return "active"

    def _resolve_grant(self, ctx: ClientContext, consent_id: str | None, operation: str | None) -> Grant:
        if consent_id:
            row = self.store.get_grant(consent_id)
            if not row or row["client_id"] != ctx.client_id or row["user_id"] != ctx.user_id:
                # Same answer whether the grant does not exist or belongs to someone else.
                raise Denied("unknown_consent", "No consent with that id is available to this client.")
            return self._grant(row)
        candidates = [self._grant(r) for r in self.store.grants_for_client(ctx.client_id, ctx.user_id)]
        candidates = [g for g in candidates if self._grant_state(g) == "active"
                      and (operation is None or operation in g.operations)]
        if len(candidates) == 1:
            return candidates[0]
        if not candidates:
            raise Denied("no_consent", "This client has no active consent covering that operation.")
        raise Denied("consent_id_required", "Several consents could apply; pass consent_id.",
                     grants=[g.consent_id for g in candidates])

    # -------------------------------------------------------------- discovery
    def describe_capabilities(self, ctx: ClientContext) -> dict:
        grants = []
        for row in self.store.grants_for_client(ctx.client_id, ctx.user_id):
            g = self._grant(row)
            state = self._grant_state(g)
            if state != "active":
                continue
            grants.append(self._grant_summary(g))
        env = {
            "status": "ok",
            "client": ctx.display_name,
            "grants": grants,
            "levels": {str(k): v for k, v in LEVEL_NAMES.items()},
            "operations": {n: {"data_categories": list(o.data_categories), "levels": list(o.levels),
                               "summary": o.summary, "excludes": o.excludes} for n, o in OPERATIONS.items()},
            "non_overridable": list(NON_OVERRIDABLE),
            "notes": ["Operations start at their least detailed level. More detail needs "
                      "request_additional_consent; the user approves outside this conversation."],
        }
        check_error(env)
        return env

    def _grant_summary(self, g: Grant) -> dict:
        now = self.clock.now()
        used = self._releases_used(g.consent_id)
        return {
            "consent_id": g.consent_id, "purposes": list(g.purposes),
            "purpose_descriptions": {p: PURPOSES[p]["description"] for p in g.purposes},
            "operations": g.operations, "data_categories": g.data_categories,
            "accounts": sorted(g.labels.values()), "data_window": g.data_window,
            "restriction_level": g.restriction_level,
            "restriction_level_name": LEVEL_NAMES[g.restriction_level],
            "sensitive_categories_released": sorted(g.sensitive_allowed),
            "account_number_fields_released": g.account_number_fields,
            "expires_in_seconds": max(0, int(g.expires_at - now)),
            "releases_used": used, "releases_remaining": max(0, g.max_disclosures - used),
            "minimum_interval_seconds": g.minimum_interval_seconds,
            "financial_actions": g.financial_actions,
        }

    def get_consent_status(self, ctx: ClientContext, consent_id: str | None = None) -> dict:
        try:
            g = self._resolve_grant(ctx, consent_id, None) if consent_id else None
            if g is None:
                rows = [self._grant(r) for r in self.store.grants_for_client(ctx.client_id, ctx.user_id)]
                env = {"status": "ok", "grants": [
                    {"consent_id": x.consent_id, "state": self._grant_state(x),
                     **({"detail": self._grant_summary(x)} if self._grant_state(x) == "active" else {})}
                    for x in rows]}
            else:
                state = self._grant_state(g)
                env = {"status": "ok", "consent_id": g.consent_id,
                       "grants": [{"consent_id": g.consent_id, "state": state,
                                   **({"detail": self._grant_summary(g)} if state == "active" else {})}]}
        except Denied as d:
            env = self._denied_env(d, consent_id, "get_consent_status")
        check_error(env)
        return env

    # ------------------------------------------------------------ main entry
    def call(self, ctx: ClientContext, operation: str, args: dict | None = None) -> dict:
        args = {k: v for k, v in (args or {}).items() if v is not None}
        consent_id = args.get("consent_id")
        try:
            if operation not in OPERATIONS:
                raise Denied("unknown_operation", "Unknown operation.")
            grant = self._resolve_grant(ctx, consent_id, operation)
            consent_id = grant.consent_id
            state = self._grant_state(grant)
            if state != "active":
                raise Denied(f"consent_{state}", f"Consent is {state}. Ask the user for a new consent.")
            plan = self._plan(ctx, grant, operation, args)
            replay = self._replay(ctx, plan)
            if replay:
                return replay
            self._precheck_limits(plan)
            if operation == "get_account_numbers":
                env, numbers = self._account_numbers(plan)
                check_release(env, level=plan.level, schema=env["output_schema"], txns=[],
                              sensitive_allowed=set(), allowed_numbers=numbers,
                              protected_terms=self.store.protected_terms(plan.grant.user_id))
            else:
                if self.lazy_source:
                    data = self._load_scoped(plan, refresh=bool(args.get("refresh")))
                else:
                    data = self._load(grant, refresh=bool(args.get("refresh")))
                env = self._compute(plan, data)
                self._check(plan, data, env)
            env = self._commit(ctx, plan, env)
            self.store.audit(self.clock.now(), ctx.client_id, consent_id, operation, "released",
                             f"level={plan.level}")
            return env
        except Denied as d:
            self.store.audit(self.clock.now(), ctx.client_id, consent_id, operation, d.reason)
            env = self._denied_env(d, consent_id, operation)
        except ReleaseBlocked as rb:
            self.store.audit(self.clock.now(), ctx.client_id, consent_id, operation, "release_blocked",
                             rb.reason)
            env = {"status": "error", "operation": operation, "reason": "release_blocked",
                   "message": "The output check blocked this result. Nothing was released."}
        except SourceError as se:
            self.store.audit(self.clock.now(), ctx.client_id, consent_id, operation, "source_error", str(se))
            env = {"status": "error", "operation": operation, "reason": "source_unavailable",
                   "message": "The financial source could not be reached. Nothing was released."}
        if consent_id:
            env["consent_id"] = consent_id
        check_error(env)
        return env

    def _denied_env(self, d: Denied, consent_id, operation) -> dict:
        status = "approval_required" if d.reason == "approval_required" else "denied"
        env = {"status": status, "operation": operation, "reason": d.reason, "message": d.message}
        if consent_id:
            env["consent_id"] = consent_id
        env.update(d.extra)
        return env

    # --------------------------------------------------------------- planning
    def _months(self, grant: Grant, months: list[str] | None) -> tuple[list[str], tuple[dt.date, dt.date]]:
        start, end = grant.window
        if not months:
            all_months = []
            m = dt.date(start.year, start.month, 1)
            while m < end:
                nxt = dt.date(m.year + (m.month == 12), m.month % 12 + 1, 1)
                all_months.append((m, nxt))
                m = nxt
            aligned = start.day == 1 and end.day == 1
            return ([a.strftime("%Y-%m") for a, _ in all_months] if aligned else []), (start, end)
        parsed = []
        for s in months:
            if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}", s):
                raise Denied("invalid_argument", "months must be a list of YYYY-MM strings.")
            y, mo = int(s[:4]), int(s[5:])
            if not 1 <= mo <= 12:
                raise Denied("invalid_argument", "months must be a list of YYYY-MM strings.")
            a = dt.date(y, mo, 1)
            b = dt.date(y + (mo == 12), mo % 12 + 1, 1)
            if a < start or b > end:
                raise Denied("outside_consent", "Requested month is outside the consented data window. "
                             "Only whole months inside the window can be requested.")
            parsed.append((a, b))
        parsed.sort()
        for (a1, b1), (a2, _) in zip(parsed, parsed[1:]):
            if b1 != a2:
                raise Denied("invalid_argument", "months must be consecutive.")
        return [a.strftime("%Y-%m") for a, _ in parsed], (parsed[0][0], parsed[-1][1])

    def _level_for(self, operation: str, args: dict, grant: Grant) -> int:
        if operation == "compute_cashflow":
            gb = args.get("group_by", "none")
            if gb not in ("none", "month"):
                raise Denied("invalid_argument", "group_by must be 'none' or 'month'.")
            return 4 if gb == "month" else 5
        if operation == "find_recurring_charges":
            return 2 if args.get("include_merchant") else 4
        if operation in ("get_balance_summary", "get_permitted_transactions"):
            levels = OPERATIONS[operation].levels
            default = max(levels)  # least detailed form by default
            level = int(args.get("level", default))
            if level not in levels:
                raise Denied("invalid_argument", f"level must be one of {list(levels)}.")
            return level
        return OPERATIONS[operation].levels[0]

    def _plan(self, ctx: ClientContext, grant: Grant, operation: str, args: dict) -> Plan:
        op = OPERATIONS[operation]
        level = self._level_for(operation, args, grant)
        months, period = self._months(grant, args.get("months"))

        labels = grant.labels
        by_label = {v: k for k, v in labels.items()}
        req_accounts = args.get("accounts")
        if req_accounts:
            unknown = [a for a in req_accounts if a not in by_label]
            if unknown:
                raise Denied("outside_consent", "Requested account is not part of this consent.")
            refs = sorted(by_label[a] for a in req_accounts)
        else:
            refs = sorted(labels)

        rid = args.get("request_id")
        if rid is not None and not re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", str(rid)) or re.search(r"\d{7,}", str(rid or "")):
            raise Denied("invalid_argument", "request_id must be 1-64 characters of letters, digits, _ . : - "
                         "with no run of 7 or more digits.")
        sensitive_req = set(args.get("include_sensitive") or [])
        bad = sensitive_req - SENSITIVE_CHOICES
        if bad:
            raise Denied("invalid_argument", f"include_sensitive accepts {sorted(SENSITIVE_CHOICES)}.")
        if operation == "get_permitted_transactions" and level == 1:
            r = args.get("refs") or []
            if not r or len(r) > MAX_L1_RECORDS:
                raise Denied("invalid_argument", f"Level 1 needs 1 to {MAX_L1_RECORDS} refs from a level 2 listing.")

        missing: dict = {}
        if operation not in grant.operations:
            missing["operation"] = operation
        if level < grant.restriction_level:
            missing["level"] = level
        extra_cats = [c for c in op.data_categories if c not in grant.data_categories]
        for c in extra_cats:
            if c not in SERVED_CATEGORIES:
                raise Denied("non_overridable", "That data category is not available through this gateway.")
        if extra_cats:
            missing["data_categories"] = extra_cats
        extra_sensitive = sorted(sensitive_req - grant.sensitive_allowed)
        if extra_sensitive:
            missing["include_sensitive"] = extra_sensitive
        if operation == "get_account_numbers":
            fields = args.get("fields") or list(ACCOUNT_NUMBER_FIELDS)
            if not isinstance(fields, list) or set(fields) - set(ACCOUNT_NUMBER_FIELDS):
                raise Denied("invalid_argument", f"fields accepts {list(ACCOUNT_NUMBER_FIELDS)}.")
            args["fields"] = sorted(set(fields))
            extra_fields = sorted(set(fields) - set(grant.account_number_fields))
            if extra_fields:
                missing["fields"] = extra_fields

        plan = Plan(grant, operation, level, args, months, period, refs, set(grant.sensitive_allowed))
        if operation in AGGREGATE_OPS:
            plan.families = [f"spend:{m}" for m in (months or [f"{period[0]}/{period[1]}"])]
            plan.variant = json.dumps({"accounts": refs,
                                       "dupes": bool(args.get("exclude_possible_duplicates"))})

        approval_id = args.get("approval_id")
        if missing or approval_id:
            if not approval_id:
                raise Denied("approval_required",
                             "This request needs more than the current consent allows. Ask the user with "
                             "request_additional_consent; nothing was released.",
                             suggested_scope=self._suggest(plan, missing))
            appr = self._approval_covering(ctx, grant, approval_id, plan, missing)
            plan.approval = appr
            plan.sensitive_allowed |= set(json.loads(appr["scope"]).get("include_sensitive", []))
        return plan

    def _suggest(self, plan: Plan, missing: dict) -> dict:
        s = {"operation": plan.operation, "level": plan.level}
        if plan.months:
            s["months"] = plan.months
        if plan.args.get("accounts"):
            s["accounts"] = sorted(plan.args["accounts"])
        if missing.get("include_sensitive"):
            s["include_sensitive"] = missing["include_sensitive"]
        if missing.get("data_categories"):
            s["data_categories"] = missing["data_categories"]
        if missing.get("fields"):
            s["fields"] = missing["fields"]
        return s

    # -------------------------------------------------------------- approvals
    def request_additional_consent(self, ctx: ClientContext, scope: dict, reason: str,
                                   consent_id: str | None = None) -> dict:
        """Hold a request for user approval. Never grants anything."""
        try:
            operation = scope.get("operation")
            if operation not in OPERATIONS:
                raise Denied("invalid_argument", "scope.operation must be a known operation.")
            g = self._resolve_grant(ctx, consent_id, None)
            consent_id = g.consent_id
            if self._grant_state(g) != "active":
                raise Denied(f"consent_{self._grant_state(g)}", "Consent is not active.")
            level = int(scope.get("level", max(OPERATIONS[operation].levels)))
            if level not in OPERATIONS[operation].levels:
                raise Denied("invalid_argument", "scope.level is not a level this operation produces.")
            months, _ = self._months(g, scope.get("months"))
            accounts = scope.get("accounts") or []
            if any(a not in g.labels.values() for a in accounts):
                raise Denied("outside_consent", "Accounts outside the consent need a new consent, "
                             "not an approval.")
            sensitive = sorted(set(scope.get("include_sensitive") or []))
            if set(sensitive) - SENSITIVE_CHOICES:
                raise Denied("invalid_argument", f"include_sensitive accepts {sorted(SENSITIVE_CHOICES)}.")
            cats = sorted(set(scope.get("data_categories") or []))
            if any(c not in SERVED_CATEGORIES for c in cats):
                raise Denied("non_overridable", "That data category is not available through this gateway.")
            fields = sorted(set(scope.get("fields") or []))
            if set(fields) - set(ACCOUNT_NUMBER_FIELDS) or (fields and operation != "get_account_numbers"):
                raise Denied("invalid_argument", f"fields accepts {list(ACCOUNT_NUMBER_FIELDS)} "
                             "for get_account_numbers only.")
            norm = {"operation": operation, "level": level, "months": months if scope.get("months") else [],
                    "accounts": sorted(accounts), "include_sensitive": sensitive, "data_categories": cats,
                    "fields": fields}
            mfa = approval_needs_mfa(level, sensitive, cats, fields)
            now = self.clock.now()
            for row in self.store.list_approvals("pending"):
                if (row["consent_id"] == consent_id and row["client_id"] == ctx.client_id
                        and row["policy_version"] == g.policy_version and json.loads(row["scope"]) == norm
                        and row["expires_at"] > now):
                    return self._approval_env(row, consent_id)
            row = {"approval_id": new_id("appr"), "consent_id": consent_id, "policy_version": g.policy_version,
                   "client_id": ctx.client_id, "scope": json.dumps(norm), "reason": str(reason)[:500],
                   "prompt": self._prompt(ctx, g, norm), "mfa_required": int(mfa), "status": "pending",
                   "created_at": now, "decided_at": None, "expires_at": now + APPROVAL_PENDING_TTL,
                   "uses_left": 1}
            self.store.add_approval(row)
            self.store.audit(now, ctx.client_id, consent_id, "request_additional_consent", "pending",
                             row["approval_id"])
            env = self._approval_env(self.store.get_approval(row["approval_id"]), consent_id)
        except Denied as d:
            env = self._denied_env(d, consent_id, "request_additional_consent")
        check_error(env)
        return env

    def _prompt(self, ctx: ClientContext, g: Grant, scope: dict) -> str:
        """What the trusted UI shows the user. Describes the change, never data."""
        op = OPERATIONS[scope["operation"]]
        period = ", ".join(scope["months"]) if scope["months"] else (
            f"{g.data_window['from']} to {g.data_window['to_exclusive']} (exclusive)")
        accounts = ", ".join(scope["accounts"] or sorted(g.labels.values()))
        parts = [f"{ctx.display_name} requests '{scope['operation']}' at level {scope['level']} "
                 f"({LEVEL_NAMES[scope['level']]}) for {accounts}, {period}."]
        if scope["level"] <= 2:
            parts.append("This includes merchant names, descriptions, and exact dates.")
        if scope["include_sensitive"]:
            parts.append("It also releases " + ", ".join(scope["include_sensitive"]).replace("_", " ")
                         + " merchants or categories, which may reveal medical, mental health, or legal activity.")
        if scope["data_categories"]:
            parts.append("It adds the data categories: " + ", ".join(scope["data_categories"]) + ".")
        if scope.get("fields"):
            parts.append("It releases the full " + " and ".join(f.replace("_", " ") for f in scope["fields"])
                         + ", which can be used to set up payments from the account.")
        parts.append(f"Current consent: level {g.restriction_level}. Allow one retrieval?")
        parts.append(f"(Operation scope: {op.summary})")
        return " ".join(parts)

    def _approval_env(self, row, consent_id) -> dict:
        status = self._approval_state(row)
        env = {"status": "ok", "consent_id": consent_id, "approval_id": row["approval_id"],
               "approval_status": status, "mfa_required": bool(row["mfa_required"]),
               "prompt_preview": row["prompt"]}
        if status in ("pending", "approved"):
            env["expires_in_seconds"] = max(0, int(row["expires_at"] - self.clock.now()))
        if status == "approved":
            env["message"] = "Approved. Repeat the same request with this approval_id."
        elif status == "pending":
            env["message"] = "Waiting for the user to decide in the consent console."
        return env

    def _approval_state(self, row) -> str:
        now = self.clock.now()
        if row["status"] == "pending" and row["expires_at"] <= now:
            return "expired"
        if row["status"] == "approved":
            if row["uses_left"] <= 0:
                return "used"
            if row["expires_at"] <= now:
                return "expired"
            g = self.store.get_grant(row["consent_id"])
            if not g or g["policy_version"] != row["policy_version"] or g["status"] != "active":
                return "invalidated"
        return row["status"]

    def get_approval_status(self, ctx: ClientContext, approval_id: str) -> dict:
        row = self.store.get_approval(approval_id or "")
        if not row or row["client_id"] != ctx.client_id:
            env = {"status": "denied", "reason": "unknown_approval", "message": "No such approval for this client."}
        else:
            env = self._approval_env(row, row["consent_id"])
        check_error(env)
        return env

    def _approval_covering(self, ctx, grant: Grant, approval_id: str, plan: Plan, missing: dict):
        row = self.store.get_approval(approval_id)
        if not row or row["client_id"] != ctx.client_id or row["consent_id"] != grant.consent_id:
            raise Denied("unknown_approval", "No such approval for this client and consent.")
        state = self._approval_state(row)
        if state != "approved":
            raise Denied(f"approval_{state}", f"Approval is {state}.")
        sc = json.loads(row["scope"])
        ok = (sc["operation"] == plan.operation and plan.level >= sc["level"]
              and (not sc["months"] or set(plan.months) <= set(sc["months"]) and plan.months)
              and (not sc["accounts"] or set(plan.args.get("accounts") or ["*"]) <= set(sc["accounts"]))
              and set(missing.get("include_sensitive", [])) <= set(sc["include_sensitive"])
              and set(missing.get("data_categories", [])) <= set(sc["data_categories"])
              and set(missing.get("fields", [])) <= set(sc.get("fields", [])))
        if not ok:
            raise Denied("approval_scope_mismatch", "The approval does not cover this exact request. "
                         "A changed request needs a new decision.")
        return row

    def decide_approval(self, approval_id: str, approve: bool, mfa_code: str | None = None) -> str:
        """Trusted console only. Returns the new status."""
        row = self.store.get_approval(approval_id)
        if not row:
            raise ValueError("unknown approval")
        if self._approval_state(row) != "pending":
            raise ValueError(f"approval is {self._approval_state(row)}")
        now = self.clock.now()
        if approve:
            if row["mfa_required"] and not hmac.compare_digest(str(mfa_code or ""), self._mfa_code):
                self.store.audit(now, None, row["consent_id"], "approval", "mfa_failed", approval_id)
                raise PermissionError("MFA verification failed")
            self.store.decide_approval(approval_id, "approved", now, now + APPROVAL_GRANT_TTL)
        else:
            self.store.decide_approval(approval_id, "denied", now, None)
        status = "approved" if approve else "denied"
        self.store.audit(now, None, row["consent_id"], "approval", status, approval_id)
        return status

    # ---------------------------------------------------------- idempotency
    def _params_hash(self, plan: Plan) -> str:
        a = {k: v for k, v in plan.args.items() if k not in ("request_id", "refresh")}
        return sha256(json.dumps([plan.operation, a], sort_keys=True, default=str))

    def _replay(self, ctx: ClientContext, plan: Plan) -> dict | None:
        rid = plan.args.get("request_id")
        if not rid:
            return None
        with self.store.read() as db:
            row = db.execute("SELECT * FROM disclosures WHERE consent_id=? AND request_id=?",
                             (plan.grant.consent_id, str(rid))).fetchone()
        if not row:
            return None
        if row["params_hash"] != self._params_hash(plan) or row["client_id"] != ctx.client_id:
            raise Denied("request_id_conflict", "request_id was already used for a different request.")
        if row["policy_version"] != plan.grant.policy_version:
            raise Denied("consent_changed", "Consent changed since this request; use a new request_id.")
        env = json.loads(row["payload"])
        env["disclosure"]["replayed"] = True
        self.store.audit(self.clock.now(), ctx.client_id, plan.grant.consent_id, plan.operation, "replayed", rid)
        return env

    # ------------------------------------------------------- allowance checks
    def _releases_used(self, consent_id: str, db=None) -> int:
        q = "SELECT COUNT(*) FROM disclosures WHERE consent_id=? AND approval_id IS NULL"
        if db is not None:
            return db.execute(q, (consent_id,)).fetchone()[0]
        with self.store.read() as d:
            return d.execute(q, (consent_id,)).fetchone()[0]

    def _limits(self, db, plan: Plan) -> None:
        g = plan.grant
        if plan.approval is not None:
            return  # an approved exception has its own single use
        used = self._releases_used(g.consent_id, db)
        if used >= g.max_disclosures:
            raise Denied("disclosure_allowance_exhausted", "This consent's release allowance is used up.")
        last = db.execute("SELECT MAX(committed_at) FROM disclosures WHERE consent_id=? AND approval_id IS NULL",
                          (g.consent_id,)).fetchone()[0]
        if last is not None:
            wait = last + g.minimum_interval_seconds - self.clock.now()
            if wait > 0:
                raise Denied("rate_limited", "Requests are too frequent for this consent.",
                             retry_after_seconds=int(wait) + 1)

    def _families(self, db, plan: Plan, write: bool) -> None:
        if not self.enforce_policy:
            return  # diagnostic mode: no inference control
        for fam in plan.families:
            row = db.execute("SELECT variant FROM query_families WHERE consent_id=? AND family=?",
                             (plan.grant.consent_id, fam)).fetchone()
            if row and row["variant"] != plan.variant:
                raise Denied("inference_control",
                             "A figure for this period was already released with different account or duplicate "
                             "filters. Releasing another variant could reveal details by subtraction.")
            if write and not row:
                db.execute("INSERT INTO query_families VALUES (?, ?, ?)", (plan.grant.consent_id, fam, plan.variant))

    def _precheck_limits(self, plan: Plan) -> None:
        with self.store.read() as db:
            self._limits(db, plan)
            self._families(db, plan, write=False)

    # ------------------------------------------------------------ source load
    def _load(self, grant: Grant, refresh: bool) -> SourceData:
        key = (grant.consent_id, grant.policy_version)
        with self._load_lock:
            if key in self._cache and not refresh:
                return self._cache[key]
            with self.store.tx() as db:
                n = db.execute("SELECT COUNT(*) FROM source_loads WHERE consent_id=? AND policy_version=?",
                               key).fetchone()[0]
                if n >= grant.max_source_refreshes:
                    if key in self._cache:
                        return self._cache[key]  # refresh refused; cached data still valid
                    raise Denied("source_refresh_allowance_exhausted",
                                 "The consent's source refresh allowance is used up.")
                db.execute("INSERT INTO source_loads (consent_id, policy_version, loaded_at) VALUES (?, ?, ?)",
                           (*key, self.clock.now()))
            data = self._fetch(grant)
            self._cache[key] = data
            return data

    def _load_scoped(self, plan: Plan, refresh: bool) -> SourceData:
        """Lazy loading: only the accounts and period this request covers. A balance request reads
        account details only. Loads of a new scope do not use up the refresh allowance; an explicit
        ``refresh`` still does."""
        g = plan.grant
        need_txns = plan.operation != "get_balance_summary"
        key = (g.consent_id, g.policy_version, tuple(plan.account_refs), plan.period, need_txns)
        with self._load_lock:
            if key in self._cache and not refresh:
                return self._cache[key]
            if refresh:
                with self.store.tx() as db:
                    n = db.execute("SELECT COUNT(*) FROM source_loads WHERE consent_id=? AND policy_version=?",
                                   key[:2]).fetchone()[0]
                    if n >= g.max_source_refreshes:
                        if key in self._cache:
                            return self._cache[key]
                        raise Denied("source_refresh_allowance_exhausted",
                                     "The consent's source refresh allowance is used up.")
                    db.execute("INSERT INTO source_loads (consent_id, policy_version, loaded_at) VALUES (?, ?, ?)",
                               (*key[:2], self.clock.now()))
            start, end = plan.period
            all_accounts = self.connector.list_accounts() if need_txns else []
            accounts, txns, failed, through = [], [], [], []
            for ref in plan.account_refs:
                try:
                    acct = self.connector.account_detail(ref)
                    if need_txns:
                        txns.extend(self.connector.transactions(acct, start, end - dt.timedelta(days=1)))
                    accounts.append(acct)
                    if acct.balance_as_of:
                        through.append(dt.date.fromisoformat(acct.balance_as_of[:10]))
                except SourceError:
                    failed.append(ref)
            data = SourceData(accounts, enrich(txns, all_accounts), failed,
                              min(through) if through else None, self.connector.history_start)
            self._cache[key] = data
            return data

    def _fetch(self, grant: Grant) -> SourceData:
        start, end = grant.window
        all_accounts = self.connector.list_accounts()  # masked numbers only, for transfer matching
        accounts, txns, failed, through = [], [], [], []
        for ref in sorted(grant.labels):
            try:
                acct = self.connector.account_detail(ref)
                txns.extend(self.connector.transactions(acct, start, end - dt.timedelta(days=1)))
                accounts.append(acct)
                if acct.balance_as_of:
                    through.append(dt.date.fromisoformat(acct.balance_as_of[:10]))
            except SourceError:
                failed.append(ref)
        return SourceData(accounts, enrich(txns, all_accounts), failed,
                          min(through) if through else None, self.connector.history_start)

    # ------------------------------------------------------------ calculation
    def _ref(self, consent_id: str, key: str, prefix: str) -> str:
        digest = hmac.new(self._ref_secret, f"{consent_id}|{key}".encode(), hashlib.sha256).hexdigest()[:12]
        return prefix + letters(digest)

    def _scoped(self, plan: Plan, data: SourceData) -> list[Txn]:
        a, b = plan.period
        refs = set(plan.account_refs)
        return [t for t in data.txns if t.account_id in refs and a <= t.date < b]

    def _coverage(self, plan: Plan, data: SourceData, scoped: list[Txn]) -> dict:
        a, b = plan.period
        failed = [r for r in data.failed_accounts if r in plan.account_refs]
        notes = []
        status = "complete"
        if failed:
            status = "partial"
            notes.append(f"{len(failed)} consented account(s) could not be retrieved; figures exclude them.")
        if a < data.history_start:
            status = "partial"
            notes.append(f"Source history starts {data.history_start.isoformat()}.")
        if data.data_through and b - dt.timedelta(days=1) > data.data_through:
            status = "partial"
            notes.append(f"Source data runs through {data.data_through.isoformat()}; later days are missing.")
        cov = {"status": status, "accounts_included": len(plan.account_refs) - len(failed),
               "accounts_unavailable": len(failed),
               "pending_excluded_count": sum(1 for t in scoped if not t.posted), "notes": notes}
        if data.data_through:
            cov["data_through"] = data.data_through.isoformat()
        return cov

    def _income_ok(self, plan: Plan) -> bool:
        return "income" in plan.grant.data_categories or (
            plan.approval is not None and "income" in json.loads(plan.approval["scope"])["data_categories"])

    def _compute(self, plan: Plan, data: SourceData) -> dict:
        op, level = plan.operation, plan.level
        scoped = self._scoped(plan, data)
        period = {"from": plan.period[0].isoformat(), "to_exclusive": plan.period[1].isoformat()}
        if plan.months:
            period["months"] = plan.months
        result: dict
        notes: list[str] = []
        sens = plan.sensitive_allowed

        if op == "compute_spending_total":
            r = calc.spending_total(scoped, bool(plan.args.get("exclude_possible_duplicates")),
                                    min_group=self._min_group(plan, calc.MIN_GROUP_SIZE))
            result = {"period": period, **r, "basis": SPENDING_BASIS}
            if r["suppressed_currencies"]:
                notes.append("Some currencies are withheld: fewer than 3 items contribute to them.")
        elif op == "group_spending":
            gb = plan.args.get("group_by", "category")
            if gb not in ("category", "month", "category_month"):
                raise Denied("invalid_argument", "group_by must be category, month, or category_month.")
            cats = set(plan.args.get("categories") or []) or None
            result = {"period": period, **calc.group_spending(scoped, gb, sens, cats,
                                                         self._min_group(plan, min_group_size(plan.grant.restriction_level))),
                      "basis": SPENDING_BASIS}
            if any(g.get("category") == "other_services" for g in result["groups"]):
                notes.append("other_services combines medical, mental health, and legal spending unless the "
                             "consent releases those categories separately.")
        elif op == "compute_cashflow":
            by_month = level == 4
            rows = calc.cashflow(scoped, by_month, min_group=self._min_group(plan, calc.MIN_GROUP_SIZE))
            result = {"period": period, ("months" if by_month else "totals"): rows, "basis": CASHFLOW_BASIS}
        elif op == "find_recurring_charges":
            data_end = plan.period[1] - dt.timedelta(days=1)
            if data.data_through:
                data_end = min(data_end, data.data_through)
            groups = find_recurring(scoped, data_end)
            rows, withheld = calc.recurring_rows(groups, level == 2, sens,
                                                 lambda k: self._ref(plan.grant.consent_id, k, "g_"))
            result = {"period": period, "groups": rows,
                      "basis": "Recurring purchases and fees at biweekly or longer cadence; weekly habits, cash, "
                               "and checks are not recurring charges. 'ended' means the next charge is overdue."}
            if level == 2:
                result["merchants_withheld"] = withheld
        elif op == "get_balance_summary":
            result = self._balances(plan, data)
        elif op == "get_permitted_transactions":
            result = self._rows(plan, data, scoped, period)
        else:  # pragma: no cover
            raise Denied("unknown_operation", "Unknown operation.")

        env = {"status": "ok", "consent_id": plan.grant.consent_id, "operation": op, "level": level,
               "level_name": LEVEL_NAMES[level], "output_schema": OUTPUT_SCHEMAS[(op, level)],
               "result": result, "coverage": self._coverage(plan, data, scoped),
               "excludes": OPERATIONS[op].excludes, "notes": notes}
        return env

    def _min_group(self, plan: Plan, default: int) -> int:
        return default if self.enforce_policy else 1

    def _account_numbers(self, plan: Plan) -> tuple[dict, set[str]]:
        """Full numbers for the fields this request may release (granted
        explicitly, or covered by an approval). Reads payment-networks only;
        no transactions or balances are loaded."""
        fields = set(plan.args["fields"])
        rows, numbers, failed = [], set(), 0
        for ref in plan.account_refs:
            try:
                acct = self.connector.account_detail(ref)
                if acct.category != "DEPOSIT_ACCOUNT":
                    raise SourceError("not a deposit account")  # cards have no payment networks
                nets = self.connector.payment_networks(ref)
            except SourceError:
                failed += 1
                continue
            out = []
            for n in nets:
                item = {"type": n.get("type", "")}
                if "account_number" in fields and n.get("identifier"):
                    item["account_number"] = n["identifier"]
                    numbers.add(n["identifier"])
                if "routing_number" in fields and n.get("bankId"):
                    item["routing_number"] = n["bankId"]
                    numbers.add(n["bankId"])
                out.append(item)
            rows.append({"account": plan.grant.labels[ref], "account_type": acct.account_type.lower(),
                         "networks": out})
        op = plan.operation
        notes = [f"{failed} consented account(s) have no payment networks (for example a credit card)."] if failed else []
        env = {"status": "ok", "consent_id": plan.grant.consent_id, "operation": op, "level": plan.level,
               "level_name": LEVEL_NAMES[plan.level], "output_schema": OUTPUT_SCHEMAS[(op, plan.level)],
               "result": {"accounts": rows, "fields_released": sorted(fields),
                          "basis": "Released because the consent (or a one-time approval) names these fields."},
               "coverage": {"status": "partial" if failed else "complete",
                            "accounts_included": len(rows), "accounts_unavailable": failed,
                            "pending_excluded_count": 0, "notes": notes},
               "excludes": OPERATIONS[op].excludes, "notes": []}
        return env, numbers

    def _balances(self, plan: Plan, data: SourceData) -> dict:
        accts = [a for a in data.accounts if a.account_id in plan.account_refs]
        as_of = min((a.balance_as_of for a in accts if a.balance_as_of), default="")
        z = Decimal(0)
        if plan.level == 5:
            tot: dict[str, dict] = {}
            for a in accts:
                t = tot.setdefault(a.currency, {"deposit_available": z, "deposit_current": z, "credit_owed": z})
                if a.category == "DEPOSIT_ACCOUNT":
                    t["deposit_available"] += a.balances.get("availableBalance", z)
                    t["deposit_current"] += a.balances.get("currentBalance", z)
                else:
                    t["credit_owed"] += a.balances.get("currentBalance", z)
            return {"as_of": as_of, "totals": [{"currency": c, **{k: calc.money(v) for k, v in t.items()}}
                                               for c, t in sorted(tot.items())]}
        if plan.level == 4:
            grp: dict[tuple, dict] = {}
            for a in accts:
                g = grp.setdefault((a.account_type.lower(), a.currency), {"current": z, "available": z})
                g["current"] += a.balances.get("currentBalance", z)
                g["available"] += a.balances.get("availableBalance", a.balances.get("availableCredit", z))
            return {"as_of": as_of, "groups": [{"account_type": t, "currency": c, "current": calc.money(v["current"]),
                                                "available": calc.money(v["available"])}
                                               for (t, c), v in sorted(grp.items())]}
        rows = []
        for a in accts:
            row = {"account": plan.grant.labels[a.account_id], "account_type": a.account_type.lower(),
                   "currency": a.currency, "current": calc.money(a.balances.get("currentBalance", z)),
                   "available": calc.money(a.balances.get("availableBalance", a.balances.get("availableCredit", z)))}
            if "creditLine" in a.balances:
                row["credit_line"] = calc.money(a.balances["creditLine"])
            rows.append(row)
        return {"as_of": as_of, "accounts": rows}

    def _rows(self, plan: Plan, data: SourceData, scoped: list[Txn], period: dict) -> dict:
        labels = plan.grant.labels
        sens = plan.sensitive_allowed
        income_ok = self._income_ok(plan)
        masks = {a.account_id: a.masked_number for a in data.accounts}
        cats = set(plan.args.get("categories") or [])
        rows_in = [t for t in scoped if income_ok or t.kind not in ("income", "interest")]
        if cats:
            rows_in = [t for t in rows_in if calc.released_category(t, sens) in cats]
        ref = lambda t: self._ref(plan.grant.consent_id, t.id, "r_")  # noqa: E731

        if plan.level == 3:
            rows = sorted(({"month": t.month, "category": calc.released_category(t, sens),
                            "direction": t.src.direction, "amount": calc.money(t.amount),
                            "currency": t.currency, "account": labels[t.account_id]}
                           for t in rows_in if t.posted),
                          key=lambda r: (r["month"], r["category"], r["account"], Decimal(r["amount"])))
            return {"period": period, "rows": rows,
                    "basis": "Posted transactions only, without merchant names, descriptions, or exact dates."}

        if plan.level == 2:
            rows, withheld = [], 0
            for t in sorted(rows_in, key=lambda t: (t.src.timestamp, t.id)):
                hidden = t.possibly_sensitive and (t.sensitive or UNCLASSIFIED) not in sens
                withheld += hidden
                row = {"ref": ref(t), "date": t.date.isoformat(),
                       "merchant": None if hidden else t.src.description,
                       "amount": calc.money(t.amount), "currency": t.currency, "direction": t.src.direction,
                       "status": t.src.status, "category": calc.released_category(t, sens),
                       "account": labels[t.account_id], "account_number_masked": masks.get(t.account_id)}
                if t.src.foreign_amount is not None:
                    row["foreign_amount"] = calc.money(t.src.foreign_amount)
                    row["foreign_currency"] = t.src.foreign_currency
                if t.possible_duplicate_of:
                    row["possible_duplicate"] = True
                rows.append(row)
            return {"period": period, "rows": rows, "merchants_withheld": withheld,
                    "basis": "Identity fields removed and account numbers masked. Merchants that may be "
                             "medical, mental health, legal, or unclassified are withheld unless approved."}

        # Level 1: selected original records.
        wanted = set(plan.args.get("refs") or [])
        chosen = [t for t in rows_in if ref(t) in wanted]
        if len(chosen) != len(wanted):
            raise Denied("invalid_argument", "Some refs do not match records in this consent's scope.")
        blocked = sorted({t.sensitive or UNCLASSIFIED for t in chosen
                          if t.possibly_sensitive and (t.sensitive or UNCLASSIFIED) not in sens})
        if blocked:
            raise Denied("approval_required", "Selected records need sensitive-data approval.",
                         suggested_scope={"operation": plan.operation, "level": 1, "include_sensitive": blocked})
        plan.args["_allowed_ids"] = [t.id for t in chosen]
        rows = []
        for t in chosen:
            s = t.src
            row = {"ref": ref(t), "transactionId": s.txn_id, "transactionTimestamp": s.timestamp,
                   "postedTimestamp": s.posted, "description": s.description, "debitCreditMemo": s.direction,
                   "status": s.status, "amount": calc.money(s.amount), "currency": s.currency,
                   "foreignAmount": calc.money(s.foreign_amount) if s.foreign_amount is not None else None,
                   "foreignCurrency": s.foreign_currency, "referenceTransactionId": s.reference_id,
                   "cardNumberDisplay": s.card_display, "checkNumber": s.check_number,
                   "accountNumberDisplay": masks.get(t.account_id), "account": labels[t.account_id]}
            rows.append({k: v for k, v in row.items() if v is not None})
        return {"period": period, "rows": rows,
                "basis": "Original source fields of the selected records only."}

    # ------------------------------------------------------- check and commit
    def _check(self, plan: Plan, data: SourceData, env: dict) -> None:
        allowed = set(plan.args.pop("_allowed_ids", [])) if plan.level == 1 else None
        check_release(env, level=plan.level, schema=env["output_schema"], txns=data.txns,
                      sensitive_allowed=plan.sensitive_allowed,
                      protected_terms=self.store.protected_terms(plan.grant.user_id), allowed_refs=allowed)

    def _commit(self, ctx: ClientContext, plan: Plan, env: dict) -> dict:
        g = plan.grant
        rid = str(plan.args.get("request_id") or new_id("req"))
        with self.store.tx() as db:
            row = db.execute("SELECT status, policy_version, created_at, record FROM grants WHERE consent_id=?",
                             (g.consent_id,)).fetchone()
            current = Grant(row["created_at"], row["status"], json.loads(row["record"]))
            state = self._grant_state(current)
            if state != "active" or row["policy_version"] != g.policy_version:
                raise Denied(f"consent_{state if state != 'active' else 'changed'}",
                             "Consent changed before release. Nothing was released.")
            self._limits(db, plan)
            self._families(db, plan, write=True)
            if plan.approval is not None:
                cur = db.execute("UPDATE approvals SET uses_left = uses_left - 1 WHERE approval_id=? "
                                 "AND uses_left > 0 AND status='approved' AND expires_at > ?",
                                 (plan.approval["approval_id"], self.clock.now()))
                if cur.rowcount != 1:
                    raise Denied("approval_used", "Approval was already used or expired.")
            used = self._releases_used(g.consent_id, db) + (0 if plan.approval is not None else 1)
            env["disclosure"] = {"request_id": rid, "releases_used": used,
                                 "releases_remaining": max(0, g.max_disclosures - used), "replayed": False}
            if plan.approval is not None:
                env["disclosure"]["approval_id"] = plan.approval["approval_id"]
            try:
                db.execute("INSERT INTO disclosures (consent_id, policy_version, client_id, request_id, operation,"
                           " params_hash, level, approval_id, payload, committed_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                           (g.consent_id, g.policy_version, ctx.client_id, rid, plan.operation,
                            self._params_hash(plan), plan.level,
                            plan.approval["approval_id"] if plan.approval is not None else None,
                            json.dumps(env), self.clock.now()))
            except sqlite3.IntegrityError:
                raise Denied("request_in_progress", "A request with this request_id was just committed; retry "
                             "to receive it.")
        return env
