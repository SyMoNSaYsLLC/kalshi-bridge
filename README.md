# Kalshi Bridge

**[Open the MCP server code → `bridge/server.py`](bridge/server.py)**

[Run it and connect Claude](bridge/README.md) · [See the Kalshi API calls](bridge/markets.py) · [Order Group Python example](bridge/ORDER_GROUPS.md) · [Run the tests](tests/README.md)

A Python connector for Claude web and Desktop built with FastMCP and FastAPI. It defaults to Kalshi production and signs market-data requests, account reads, and WebSocket connections with a Kalshi API key stored on the host. Write examples prepare requests without sending them.

## Run the offline tests

```bash
python -m pip install -r bridge/requirements.txt -r tests/requirements.txt
python -m unittest discover -s tests -v
```

These tests check the MCP handshake and bridge tools with a mocked provider. The running server always uses live Kalshi data.

## Run the server for the Claude app

[Create and configure your Kalshi API key](bridge/README.md#1-create-a-production-api-key) first. Then [set a separate bridge token](bridge/README.md#2-start-it-locally) and run the server from the repo root:

```bash
python -m uvicorn bridge.server:from_env --factory --host 127.0.0.1 --port 8787 --limit-concurrency 16 --no-access-log
```

The [weather quickstart](https://github.com/modelcontextprotocol/quickstart-resources/tree/main/weather-server-python) runs locally over standard input and output. This bridge serves HTTP so the Claude app can connect to it remotely. The token protects that endpoint. `export` is just the Bash way to pass the token to Python. On a deployed host, put it in the host’s secret settings instead. Claude uses the bridge token, not an Anthropic API key or your Kalshi private key. If Kalshi is unavailable, the tool reports the error rather than showing sample data.

| Folder | What you’ll find |
| --- | --- |
| [`bridge/`](bridge/README.md) | Server, Kalshi adapter, and Claude setup |
| [`tests/`](tests/README.md) | Offline handshake, tool, and access-control tests |
| [`legal/`](legal/README.md) | MIT license |
