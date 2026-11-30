# Kalshi Bridge

**[Open the MCP server code → `bridge/server.py`](bridge/server.py)**

[Run it and connect Claude](bridge/README.md) · [See the Kalshi API calls](bridge/markets.py) · [Run the tests](tests/README.md)

A small, read-only Python connector built with FastMCP and FastAPI for Claude web and Desktop. It lists open Kalshi prediction markets and exposes the public Predictions GET catalog. It cannot place orders or access accounts.

## Run the offline tests

```bash
python -m pip install -r bridge/requirements.txt -r tests/requirements.txt
python -m unittest discover -s tests -v
```

These tests check the MCP handshake and both tools with a mocked provider. The running server always uses live Kalshi data.

## Run the server for the Claude app

[Set a bridge token](bridge/README.md#1-start-it-locally), then start the HTTP server from the repo root:

```bash
python -m uvicorn bridge.server:from_env --factory --host 127.0.0.1 --port 8787 --limit-concurrency 16 --no-access-log
```

The [weather quickstart](https://github.com/modelcontextprotocol/quickstart-resources/tree/main/weather-server-python) runs locally over standard input and output. This bridge serves HTTP so the Claude app can connect to it remotely. The token protects that endpoint. `export` is just the Bash way to pass the token to Python. On a deployed host, put it in the host’s secret settings instead. No Claude or Kalshi API key is needed for the public reads. If Kalshi is unavailable, the tool reports the error rather than showing sample data.

| Folder | What you’ll find |
| --- | --- |
| [`bridge/`](bridge/README.md) | Server, Kalshi adapter, and Claude setup |
| [`tests/`](tests/README.md) | Offline handshake, tool, and access-control tests |
| [`legal/`](legal/README.md) | MIT license |
