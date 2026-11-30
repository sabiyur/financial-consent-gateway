"""Sandbox Bank: a mock FDX 6.x-style data provider API (FICTIONAL data only).

This is a deliberately simple stand-in for a bank's data-sharing API, used as
the upstream source for the consent gateway and the raw-data baseline in this
prototype. It does not connect to any real bank and has no real credentials.

Run:  uvicorn mock_bank.app:app --port 8100

Authentication is a single static bearer token (env SANDBOX_BANK_TOKEN,
default ``sandbox-demo-token``) that maps to the one fictional customer. A real
FDX provider uses OAuth 2.0 / FAPI; that is out of scope for this mock.
"""

from __future__ import annotations

import datetime as dt
import os

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .store import BankStore, load_store

API_PREFIX = "/fdx/v6"
DEFAULT_TOKEN = "sandbox-demo-token"
MAX_LIMIT = 500
DEFAULT_LIMIT = 100


class FdxError(Exception):
    def __init__(self, http_status: int, code: int, message: str, debug: str = ""):
        self.http_status, self.code, self.message, self.debug = http_status, code, message, debug


def create_app(fixture_path: str | None = None, token: str | None = None) -> FastAPI:
    app = FastAPI(
        title="Sandbox Bank mock FDX API (FICTIONAL)",
        version="0.1.0",
        description="Mock FDX 6.x-style bank data API serving synthetic, fictional data only.",
    )
    expected_token = token or os.environ.get("SANDBOX_BANK_TOKEN", DEFAULT_TOKEN)
    store = load_store(fixture_path or os.environ.get("SANDBOX_BANK_FIXTURE"))

    @app.exception_handler(FdxError)
    async def _fdx_error(_: Request, exc: FdxError):
        return JSONResponse(status_code=exc.http_status,
                            content={"code": exc.code, "message": exc.message, "debugMessage": exc.debug})

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(x) for x in first.get("loc", ()))
        return JSONResponse(status_code=400, content={
            "code": 703, "message": "Invalid request parameter",
            "debugMessage": f"{where}: {first.get('msg', 'invalid')}"})

    @app.middleware("http")
    async def _headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Sandbox-Data"] = "FICTIONAL"
        iid = request.headers.get("x-fapi-interaction-id")
        if iid:
            response.headers["x-fapi-interaction-id"] = iid
        return response

    def authorized(authorization: str | None = Header(default=None)) -> BankStore:
        if authorization != f"Bearer {expected_token}":
            raise FdxError(401, 602, "Customer not authorized", "Missing or invalid bearer token")
        return store

    def account(accountId: str, s: BankStore = Depends(authorized)) -> str:
        if not s.has_account(accountId):
            raise FdxError(404, 701, "Account not found", f"No account with id {accountId}")
        return accountId

    def paginate(items: list, key: str, offset: str | None, limit: int) -> dict:
        try:
            start = int(offset or 0)
            if start < 0:
                raise ValueError
        except ValueError:
            raise FdxError(400, 703, "Invalid offset", "offset must be a non-negative integer string")
        page_items = items[start:start + limit]
        page: dict = {"totalElements": len(items)}
        if start + limit < len(items):
            page["nextOffset"] = str(start + limit)
            page["nextPageKey"] = str(start + limit)
        return {"page": page, key: page_items}

    def parse_date(value: str | None, name: str) -> str | None:
        if value is None:
            return None
        try:
            return dt.date.fromisoformat(value[:10]).isoformat()
        except ValueError:
            raise FdxError(400, 703, "Invalid start or end date", f"{name} must be YYYY-MM-DD")

    @app.get("/health", include_in_schema=False)
    def health():
        return {"status": "ok", "institution": "Sandbox Bank (FICTIONAL)"}

    @app.get(f"{API_PREFIX}/customers/current")
    def current_customer(s: BankStore = Depends(authorized)):
        return s.current_customer()

    @app.get(f"{API_PREFIX}/accounts")
    def list_accounts(
        s: BankStore = Depends(authorized),
        offset: str | None = None,
        limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    ):
        return paginate(s.list_accounts(), "accounts", offset, limit)

    @app.get(f"{API_PREFIX}/accounts/{{accountId}}")
    def get_account(accountId: str = Depends(account), s: BankStore = Depends(authorized)):
        return s.account_detail(accountId)

    @app.get(f"{API_PREFIX}/accounts/{{accountId}}/contact")
    def get_contact(accountId: str = Depends(account), s: BankStore = Depends(authorized)):
        return s.contact(accountId)

    @app.get(f"{API_PREFIX}/accounts/{{accountId}}/payment-networks")
    def get_payment_networks(
        accountId: str = Depends(account),
        s: BankStore = Depends(authorized),
        offset: str | None = None,
        limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    ):
        networks = s.payment_networks(accountId)
        if not networks:
            raise FdxError(422, 704, "Account type not supported",
                           f"{s.account_category(accountId)} has no payment networks")
        return paginate(networks, "paymentNetworks", offset, limit)

    @app.get(f"{API_PREFIX}/accounts/{{accountId}}/transactions")
    def get_transactions(
        accountId: str = Depends(account),
        s: BankStore = Depends(authorized),
        startTime: str | None = None,
        endTime: str | None = None,
        offset: str | None = None,
        limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    ):
        start, end = parse_date(startTime, "startTime"), parse_date(endTime, "endTime")
        if start and end and start > end:
            raise FdxError(400, 703, "Invalid start or end date", "startTime is after endTime")
        return paginate(s.transactions(accountId, start, end), "transactions", offset, limit)

    return app


app = create_app()
