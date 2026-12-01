"""One FastMCP tool set for local stdio and authenticated Streamable HTTP."""
import argparse
import hmac
import os
import re
from urllib.parse import urlsplit
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Response
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from bridge.kalshi.websocket import CHANNELS, sample
from bridge.kalshi.market_data import BASE_URL, Reader
from bridge.kalshi.account import get_account, signed_detail, signed_endpoints
from bridge.kalshi.benchmarks import current, history
from bridge.kalshi.signing import REST_HOST, Credentials
from bridge.kalshi.prediction_routes import ROUTES, call_prediction

Ticker = Annotated[str, Field(pattern=r"^[A-Z0-9_-]{1,128}$")]
Limit = Annotated[int, Field(strict=True, ge=1, le=10)]
Timestamp = Annotated[str, Field(strict=True, min_length=20, max_length=24)]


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
            return signed_endpoints()
        return call(signed_detail, operation)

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
    def get_benchmark_value(
        index_id: Ticker, max_resolution: Literal["PER_SECOND", "PER_200MS"] | None = None
    ) -> dict:
        """Read recent CF Benchmarks values on production with Kalshi entitlement."""
        return call(current, reader, credentials.environment, index_id, max_resolution)

    @mcp.tool
    def get_benchmark_history(
        index_id: Ticker, timespan: Literal["YEAR", "MONTH", "DAY", "HOUR"], timestamp: Timestamp
    ) -> dict:
        """Read exactly one documented CF Benchmarks UTC history window; entitlement required."""
        return call(history, reader, credentials.environment, index_id, timespan, timestamp)

    return mcp


def call(function, *args):
    try:
        return function(*args)
    except ValueError as exc:
        raise ToolError(str(exc)) from None


class ConnectorAuth:
    """Accept one fixed-header credential and remove it before MCP sees the request."""

    def __init__(self, app, *, token, origins):
        self.app = app
        self.token = token.encode("ascii")
        self.origins = {origin.encode("utf-8") for origin in origins}

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        received = [(key.lower(), val) for key, val in scope.get("headers", ())]
        origins = [val for key, val in received if key == b"origin"]
        no_store = {"Cache-Control": "no-store"}
        if origins and (len(origins) != 1 or origins[0] not in self.origins):
            await Response(status_code=403, headers=no_store)(scope, receive, send)
            return
        credential_names = {b"authorization", b"x-api-key"}
        candidates = [(key, val) for key, val in received if key in credential_names]
        valid = False
        if len(candidates) == 1:
            key, value = candidates[0]
            expected = b"Bearer " + self.token if key == b"authorization" else self.token
            valid = hmac.compare_digest(value, expected)
        if not valid:
            await Response(status_code=401, headers={**no_store, "WWW-Authenticate": "Bearer"})(
                scope, receive, send)
            return

        async def secure_response(message):
            if message["type"] == "http.response.start":
                headers = [(key, value) for key, value in message.get("headers", ())
                           if key.lower() != b"cache-control"]
                message = {**message, "headers": [*headers, (b"cache-control", b"no-store")]}
            await send(message)

        clean_scope = {**scope, "headers": [(key, value) for key, value in received
                                            if key not in credential_names]}
        await self.app(clean_scope, receive, secure_response)


def create_app(reader=None, token=None, origins=(), credentials=None):
    if not re.fullmatch(r"[0-9a-fA-F]{64}", token or ""):
        raise ValueError("Set BRIDGE_TOKEN to 32 random bytes encoded as hex")
    if credentials is None:
        raise ValueError("Set Kalshi credentials before starting the bridge")
    reader = signed_reader(Reader() if reader is None else reader, credentials)
    mcp_app = make_mcp(reader, credentials).http_app(path="/mcp", json_response=True)
    app = FastAPI(title="Kalshi Bridge", lifespan=mcp_app.lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)

    app.add_middleware(ConnectorAuth, token=token, origins=origins)
    app.mount("/", mcp_app)
    return app


def from_env():
    origins = os.getenv("BRIDGE_ALLOWED_ORIGINS", "")
    credentials = Credentials.from_env()
    return create_app(token=os.getenv("BRIDGE_TOKEN"), credentials=credentials,
                      origins=[origin.strip() for origin in origins.split(",") if origin.strip()])


def main():
    parser = argparse.ArgumentParser(description="Launch the Kalshi Bridge through local stdio.")
    parser.add_argument("--stdio", action="store_true", required=True,
                        help="Serve the local client without an HTTP listener or bridge token.")
    parser.parse_args()
    credentials = Credentials.from_env()
    make_mcp(signed_reader(Reader(), credentials), credentials).run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
