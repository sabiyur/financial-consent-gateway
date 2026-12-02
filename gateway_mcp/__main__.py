"""Entry point: ``python -m gateway_mcp [--transport stdio|http]``.

Environment:
  SANDBOX_BANK_URL       Sandbox Bank base URL (default http://127.0.0.1:8100)
  SANDBOX_BANK_TOKEN     the gateway's own bank credential (default sandbox-demo-token)
  GATEWAY_DB             SQLite path (default .gateway/gateway.sqlite3)
  GATEWAY_SEED           demo consent seed (default gateway_mcp/seeds/demo_consents.json)
  GATEWAY_CLIENT_TOKEN   stdio only: the agent client's credential (e.g. demo-agent-token)
  GATEWAY_REF_SECRET     key for opaque record refs (random per process if unset)
  GATEWAY_DEMO_MFA_CODE  mock MFA code for the consent console (default 246810)
"""

from __future__ import annotations

import argparse
import os

from .bootstrap import open_store
from .gateway import Gateway
from .server import build_server


def main() -> None:
    p = argparse.ArgumentParser(prog="gateway_mcp", description="Financial Data Consent Gateway MCP server")
    p.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8200)
    p.add_argument("--db", default=None)
    p.add_argument("--reset", action="store_true", help="delete the store and reseed demo consents")
    a = p.parse_args()

    store = open_store(a.db, reset=a.reset)
    gateway = Gateway(store)
    if a.transport == "stdio":
        build_server(gateway, stdio_token=os.environ.get("GATEWAY_CLIENT_TOKEN")).run("stdio")
    else:
        base = f"http://{a.host}:{a.port}"
        build_server(gateway, http_base_url=base).run("streamable-http", host=a.host, port=a.port)


if __name__ == "__main__":
    main()
