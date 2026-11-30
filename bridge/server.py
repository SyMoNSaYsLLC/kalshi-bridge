"""FastMCP tools served at /mcp by FastAPI."""
import hmac
import os
import re
from urllib.parse import urlencode, urlsplit
from typing import Annotated, Any

from fastapi import FastAPI, Request, Response
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from bridge.kalshi.websocket import CHANNELS, sample
from bridge.kalshi.market_data import BASE_URL, Reader
from bridge.kalshi.account import get_account
from bridge.kalshi.endpoint_catalog import CATALOG, detail
from bridge.kalshi.signing import REST_HOST, Credentials
from bridge.kalshi.prediction_routes import ROUTES, call_prediction

Ticker = Annotated[str, Field(pattern=r"^[A-Z0-9_-]{1,128}$")]
Limit = Annotated[int, Field(strict=True, ge=1, le=10)]


def signed_reader(reader: Reader, credentials: Credentials) -> Reader:
    """Sign market-data GETs with the same credentials as the account tools."""
    def fetch(url, _headers, **options):
        if not url.startswith(BASE_URL + "/"):
            raise ValueError("Expected a Kalshi API URL")
        target = urlsplit(url)
        return reader.fetch(REST_HOST[credentials.environment] + target.path
                            + ("?" + target.query if target.query else ""),
                            credentials.headers(target.path), **options)
    return Reader(fetch=fetch)


def make_mcp(reader: Reader, credentials: Credentials) -> FastMCP:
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

    @mcp.tool
    def list_perps(limit: Limit = 5) -> dict:
        """List markets on Kalshi's Perps API, subject to availability."""
        return call(reader.list_perps, limit)

    @mcp.tool
    def list_signed_endpoints(operation: str | None = None) -> dict:
        """List documented authenticated Predictions GETs, or inspect one by operation ID."""
        if operation is None:
            return {name: route["path"] for name, route in CATALOG.items()
                    if route["signed"] and route["method"] == "GET" and not route.get("excluded")}
        route = call(detail, operation)
        if not route["signed"] or route["method"] != "GET":
            raise ToolError("Use a signed GET operation ID")
        return route

    @mcp.tool
    def call_signed_endpoint(operation: str, arguments: dict[str, Any] | None = None) -> dict:
        """Perform one authenticated, allowlisted Kalshi Predictions GET as the connector owner."""
        return call(get_account, credentials, operation, arguments or {})

    @mcp.tool
    def list_feed_channels() -> list[str]:
        """List supported authenticated Predictions WebSocket channels."""
        return list(CHANNELS)

    @mcp.tool
    def sample_feed(channel: str, symbols: list[str] | None = None) -> dict:
        """Collect a short live sample. For market feeds use tickers, for CF use index IDs, and for Pyth use underlying tickers."""
        return call(sample, credentials, channel, symbols)

    @mcp.tool
    def get_benchmark_value(index_id: Ticker) -> dict:
        """Read a CF Benchmarks index value through Kalshi's production passthrough."""
        if credentials.environment != "production":
            raise ToolError("CF Benchmarks passthrough requires production credentials")
        return call(reader.fetch, BASE_URL + "/cfbenchmarks/values?" +
                    urlencode({"id": index_id}), {})

    return mcp


def call(function, *args):
    try:
        return function(*args)
    except ValueError as exc:
        raise ToolError(str(exc)) from None


def create_app(reader=None, token=None, origins=(), credentials=None):
    if not re.fullmatch(r"[0-9a-fA-F]{64}", token or ""):
        raise ValueError("Set BRIDGE_TOKEN to 32 random bytes encoded as hex")
    authorization = ("Bearer " + token).encode()
    origins = frozenset(origins)
    if credentials is None:
        raise ValueError("Set Kalshi credentials before starting the bridge")
    reader = signed_reader(Reader() if reader is None else reader, credentials)
    mcp_app = make_mcp(reader, credentials).http_app(path="/mcp", json_response=True)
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
    credentials = Credentials.from_env()
    return create_app(token=os.getenv("BRIDGE_TOKEN"), credentials=credentials,
                      origins=[origin.strip() for origin in origins.split(",") if origin.strip()])
