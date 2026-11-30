"""Two read-only Kalshi tools over hand-written MCP Streamable HTTP."""
import hmac
import json
import os
import re

from bridge.markets import Reader

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
MAX_BODY = 16_384
TICKER = {"type": "string", "pattern": "^[A-Z0-9_-]{1,128}$"}
TOOLS = [
    {"name": "list_markets", "description": "List up to ten open Kalshi prediction markets. Optionally filter by series ticker.",
     "inputSchema": {"type": "object", "properties": {"series_ticker": TICKER, "limit": {
         "type": "integer", "minimum": 1, "maximum": 10}}, "additionalProperties": False},
     "annotations": {"readOnlyHint": True, "openWorldHint": True}},
    {"name": "get_market", "description": "Read public details for one exact Kalshi prediction market ticker.",
     "inputSchema": {"type": "object", "properties": {"ticker": TICKER}, "required": ["ticker"],
                     "additionalProperties": False},
     "annotations": {"readOnlyHint": True, "openWorldHint": True}},
]
TOOL_BY_NAME = {tool["name"]: tool for tool in TOOLS}


def error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle(raw, reader):
    try:
        req = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError):
        return error(None, -32700, "Parse error")
    if not isinstance(req, dict) or req.get("jsonrpc") != "2.0" or not isinstance(req.get("method"), str):
        return error(None, -32600, "Invalid request")
    if "id" not in req:
        return None
    req_id, method = req["id"], req["method"]
    params = req.get("params", {})
    if type(req_id) not in (str, int):
        return error(None, -32600, "Invalid request")
    if not isinstance(params, dict):
        return error(req_id, -32602, "Invalid parameters")
    if method == "initialize":
        version = params.get("protocolVersion")
        result = {"protocolVersion": version if version in VERSIONS else VERSIONS[0],
                  "capabilities": {"tools": {}},
                  "serverInfo": {"name": "kalshi-bridge", "version": "0.1.0"}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        name, args = params.get("name"), params.get("arguments", {})
        if not isinstance(name, str) or name not in TOOL_BY_NAME:
            return error(req_id, -32602, "Tool not available")
        schema = TOOL_BY_NAME[name]["inputSchema"]
        if (not isinstance(args, dict) or not args.keys() <= schema["properties"].keys()
                or not set(schema.get("required", [])) <= args.keys()):
            return error(req_id, -32602, "Invalid tool arguments")
        call = reader.list_markets if name == "list_markets" else reader.get_market
        try:
            data = call(**args)
            result = {"content": [{"type": "text", "text": json.dumps(data, allow_nan=False)}]}
        except ValueError as exc:
            result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
    else:
        return error(req_id, -32601, "Method not supported")
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def create_app(reader=None, token=None, origins=(), *, rpc_handler=handle):
    """Serve the hand-written MCP messages over FastAPI."""
    from fastapi import FastAPI
    from starlette.concurrency import run_in_threadpool
    from starlette.requests import ClientDisconnect, Request
    from starlette.responses import JSONResponse, Response

    if not re.fullmatch(r"[0-9a-fA-F]{64}", token or ""):
        raise ValueError("Set BRIDGE_TOKEN to 32 random bytes encoded as hex")
    authorization = ("Bearer " + token).encode()
    origins = frozenset(origins)
    app = FastAPI(title="Kalshi Bridge", docs_url=None, redoc_url=None, openapi_url=None)
    reader = Reader() if reader is None else reader

    def respond(status, result=None, headers=None):
        headers = {"Cache-Control": "no-store", **(headers or {})}
        if result is None:
            return Response(status_code=status, headers=headers)
        return JSONResponse(result, status_code=status, headers=headers)

    @app.api_route("/mcp", methods=["GET", "POST", "DELETE"])
    async def mcp(request: Request):
        if "origin" in request.headers and request.headers["origin"] not in origins:
            return respond(403)
        if not hmac.compare_digest(request.headers.get("authorization", "").encode(), authorization):
            return respond(401, headers={"WWW-Authenticate": "Bearer"})
        if request.method != "POST":
            return respond(405, headers={"Allow": "POST"})
        version = request.headers.get("mcp-protocol-version")
        if version is not None and version not in VERSIONS:
            return respond(400)
        kind = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if kind != "application/json":
            return respond(415)
        length = request.headers.get("content-length")
        if length is not None:
            if not re.fullmatch(r"[0-9]{1,10}", length):
                return respond(400)
            if int(length) > MAX_BODY:
                return respond(413)
        raw = bytearray()
        try:
            async for chunk in request.stream():
                if len(raw) + len(chunk) > MAX_BODY:
                    return respond(413)
                raw.extend(chunk)
        except ClientDisconnect:
            return respond(400)
        result = await run_in_threadpool(rpc_handler, raw, reader)
        return respond(202) if result is None else respond(200, result)

    return app


def from_env():
    origins = [value.strip() for value in os.getenv("BRIDGE_ALLOWED_ORIGINS", "").split(",") if value.strip()]
    return create_app(token=os.getenv("BRIDGE_TOKEN"), origins=origins)
