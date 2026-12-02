"""Entry point: ``python -m raw_bank_mcp [--transport stdio|http]``.

Environment:
  SANDBOX_BANK_URL       Sandbox Bank base URL (default http://127.0.0.1:8100)
  SANDBOX_BANK_TOKEN     bank credential (default sandbox-demo-token)
  RAW_BANK_CLIENT_TOKEN  HTTP only: the agent client's bearer token (default demo-agent-token)
  RAW_BANK_MCP_LOG       optional JSONL file; one line per tool call
"""

from __future__ import annotations

import argparse

from .server import RawBankServer


def main() -> None:
    p = argparse.ArgumentParser(prog="raw_bank_mcp", description="Raw-data MCP baseline over Sandbox Bank")
    p.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8300)
    p.add_argument("--log", default=None, help="append one JSON line per tool call to this file")
    a = p.parse_args()

    server = RawBankServer(log_path=a.log)
    if a.transport == "stdio":
        server.build().run("stdio")
    else:
        base = f"http://{a.host}:{a.port}"
        server.build(http_base_url=base).run("streamable-http", host=a.host, port=a.port)


if __name__ == "__main__":
    main()
