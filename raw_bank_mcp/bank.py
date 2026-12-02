"""Pass-through client for Sandbox Bank (FICTIONAL data).

Unlike ``gateway_mcp.source``, this client does not normalize, filter, or
redact anything. It follows pagination and returns the FDX JSON as served,
including upstream error bodies. That is the point of the baseline.

It counts upstream calls and released bytes so the harness can compare the
baseline with the gateway.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import httpx

DEFAULT_BANK_URL = "http://127.0.0.1:8100"
DEFAULT_BANK_TOKEN = "sandbox-demo-token"
API_PREFIX = "/fdx/v6"
PAGE_LIMIT = 500


@dataclass
class UpstreamError(Exception):
    """A non-200 bank response, carried back to the agent unchanged."""

    path: str
    http_status: int
    body: object = field(default=None)


class RawBankClient:
    def __init__(self, base_url: str | None = None, token: str | None = None,
                 client: httpx.Client | None = None, timeout: float = 10.0):
        """``client`` lets tests pass an in-process client (Starlette's TestClient)."""
        self.base_url = base_url or os.environ.get("SANDBOX_BANK_URL", DEFAULT_BANK_URL)
        self._token = token or os.environ.get("SANDBOX_BANK_TOKEN", DEFAULT_BANK_TOKEN)
        self._client = client or httpx.Client(base_url=self.base_url, timeout=timeout)
        self._client.headers["Authorization"] = f"Bearer {self._token}"
        self.calls = 0  # upstream HTTP calls, for measurement

    def close(self) -> None:
        self._client.close()

    def get(self, path: str, **params) -> dict:
        self.calls += 1
        r = self._client.get(f"{API_PREFIX}{path}", params={k: v for k, v in params.items() if v is not None})
        try:
            body = r.json()
        except ValueError:
            body = r.text
        if r.status_code != 200:
            raise UpstreamError(path, r.status_code, body)
        return body

    def get_all_pages(self, path: str, key: str, **params) -> dict:
        """Follow ``page.nextOffset`` and return every item under ``key``."""
        items, offset = [], None
        while True:
            body = self.get(path, offset=offset, limit=PAGE_LIMIT, **params)
            items.extend(body.get(key, []))
            offset = body.get("page", {}).get("nextOffset")
            if not offset:
                return {"page": {"totalElements": len(items)}, key: items}
