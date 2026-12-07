"""Trusted consent console (stands in for the user's consent UI and MFA).

Agents cannot reach this. It talks to the same store as the MCP server.

    python -m gateway_mcp.console grants
    python -m gateway_mcp.console pending
    python -m gateway_mcp.console show  <approval_id>
    python -m gateway_mcp.console approve <approval_id> [--mfa-code 246810]
    python -m gateway_mcp.console deny <approval_id>
    python -m gateway_mcp.console revoke <consent_id>
    python -m gateway_mcp.console audit [consent_id]
    python -m gateway_mcp.console reset

MFA here is a mock: a fixed demo code (GATEWAY_DEMO_MFA_CODE, default 246810).
MFA verifies the user; the approval is what authorizes the disclosure.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time

from .bootstrap import open_store
from .gateway import Gateway


def _ts(t: float | None) -> str:
    return dt.datetime.fromtimestamp(t).isoformat(timespec="seconds") if t else "-"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="gateway_mcp.console", description="Trusted consent console (demo)")
    p.add_argument("--db", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("grants")
    sub.add_parser("pending")
    for name in ("show", "deny"):
        sub.add_parser(name).add_argument("approval_id")
    ap = sub.add_parser("approve")
    ap.add_argument("approval_id")
    ap.add_argument("--mfa-code", default=None)
    sub.add_parser("revoke").add_argument("consent_id")
    sub.add_parser("audit").add_argument("consent_id", nargs="?")
    sub.add_parser("reset")
    a = p.parse_args(argv)

    store = open_store(a.db, reset=(a.cmd == "reset"))
    gw = Gateway(store)
    if a.cmd == "reset":
        print("Store reset and demo consents reseeded.")
    elif a.cmd == "grants":
        for row in store.all_grants():
            rec = json.loads(row["record"])
            state = gw._grant_state(gw._grant(row))
            print(f"{row['consent_id']:24} {state:8} v{row['policy_version']} client={row['client_id']} "
                  f"purposes={','.join(rec['purposes'])} L{rec['restriction_level']} accounts={sorted(rec['account_labels'].values())} "
                  f"window={rec['data_window']['from']}..{rec['data_window']['to_exclusive']}")
    elif a.cmd == "pending":
        rows = [r for r in store.list_approvals() if gw._approval_state(r) == "pending"]
        if not rows:
            print("No pending requests.")
        for r in rows:
            print(f"{r['approval_id']}  {r['consent_id']}  mfa={'yes' if r['mfa_required'] else 'no'}\n"
                  f"  {r['prompt']}\n  Agent's reason: {r['reason']}")
    elif a.cmd == "show":
        r = store.get_approval(a.approval_id)
        if not r:
            print("No such approval.", file=sys.stderr)
            return 1
        print(json.dumps({**dict(r), "scope": json.loads(r["scope"]), "state": gw._approval_state(r),
                          "created": _ts(r["created_at"]), "expires": _ts(r["expires_at"])}, indent=2))
    elif a.cmd in ("approve", "deny"):
        try:
            status = gw.decide_approval(a.approval_id, a.cmd == "approve", getattr(a, "mfa_code", None))
        except (ValueError, PermissionError) as e:
            print(f"Not changed: {e}", file=sys.stderr)
            return 1
        print(f"{a.approval_id}: {status}")
    elif a.cmd == "revoke":
        ok = store.set_grant_status(a.consent_id, "revoked", time.time())
        print("Revoked." if ok else "No such consent.")
        return 0 if ok else 1
    elif a.cmd == "audit":
        for r in store.audit_rows(a.consent_id):
            print(f"{_ts(r['at'])} {r['client_id'] or 'console':26} {r['consent_id'] or '-':24} "
                  f"{r['operation'] or '-':28} {r['outcome']} {r['detail'] or ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
