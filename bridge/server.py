"""FastMCP tools served at /mcp by FastAPI."""
import hmac
import os
import re
from typing import Annotated, Any

from fastapi import FastAPI, Request, Response
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from bridge.markets import Reader
from bridge.predictions import ROUTES, call_prediction

Ticker = Annotated[str, Field(pattern=r"^[A-Z0-9_-]{1,128}$")]
Limit = Annotated[int, Field(strict=True, ge=1, le=10)]


def make_mcp(reader: Reader) -> FastMCP:
    mcp = FastMCP("Kalshi Bridge", mask_error_details=True)

    @mcp.tool
    def list_markets(limit: Limit = 5, series_ticker: Ticker | None = None) -> dict:
        """List open Kalshi prediction markets, optionally filtered by series."""
        return call(reader.list_markets, limit, series_ticker)

    @mcp.tool
    def get_market(ticker: Ticker) -> dict:
        """Look up a public prediction market by its exact Kalshi ticker."""
        return call(reader.get_market, ticker)

    @mcp.tool
    def list_public_endpoints(endpoint: str | None = None) -> dict:
        """List all public GET operations, or show the parameters for one named operation."""
        if endpoint is None:
            return {name: route[0] for name, route in ROUTES.items()}
        if endpoint not in ROUTES:
            raise ToolError("Unknown public endpoint name")
        description, path, params, required, defaults = ROUTES[endpoint]
        return {"method": "GET", "path": path, "description": description,
                "parameters": params, "required": required, "defaults": defaults}

    @mcp.tool
    def call_public_endpoint(endpoint: str, arguments: dict[str, Any] | None = None) -> dict:
        """Read one allowlisted Kalshi public GET. Use list_public_endpoints to discover its arguments."""
        if endpoint not in ROUTES:
            raise ToolError("Unknown public endpoint name")
        return call(call_prediction, reader, endpoint, arguments or {})

    return mcp


def call(function, *args):
    try:
        return function(*args)
    except ValueError as exc:
        raise ToolError(str(exc)) from None


def create_app(reader=None, token=None, origins=()):
    if not re.fullmatch(r"[0-9a-fA-F]{64}", token or ""):
        raise ValueError("Set BRIDGE_TOKEN to 32 random bytes encoded as hex")
    authorization = ("Bearer " + token).encode()
    origins = frozenset(origins)
    mcp_app = make_mcp(Reader() if reader is None else reader).http_app(path="/mcp", json_response=True)
    app = FastAPI(title="Kalshi Bridge", lifespan=mcp_app.lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        headers = {"Cache-Control": "no-store"}
        if "origin" in request.headers and request.headers["origin"] not in origins:
            return Response(status_code=403, headers=headers)
        if not hmac.compare_digest(request.headers.get("authorization", "").encode(), authorization):
            return Response(status_code=401, headers={**headers, "WWW-Authenticate": "Bearer"})
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    app.mount("/", mcp_app)
    return app


def from_env():
    origins = os.getenv("BRIDGE_ALLOWED_ORIGINS", "")
    return create_app(token=os.getenv("BRIDGE_TOKEN"),
                      origins=[origin.strip() for origin in origins.split(",") if origin.strip()])
