# Run the bridge and connect Claude

`server.py` uses FastMCP to register typed Python functions and handle MCP messages. FastAPI hosts `/mcp`. `markets.py` contains the short market examples and HTTP client; `predictions.py` and `public_catalog.py` contain the allowlist and validation for the full public GET catalog.

## 1. Start it locally

From the repository root in a Python 3.11+ virtual environment:

```bash
python -m pip install -r bridge/requirements.txt
export BRIDGE_TOKEN="$(python -c 'import secrets; print(secrets.token_hex(32))')"
python -m uvicorn bridge.server:from_env --factory --host 127.0.0.1 --port 8787 --limit-concurrency 16 --no-access-log
```

On Windows PowerShell, replace the `export` line with:

```powershell
$env:BRIDGE_TOKEN = python -c "import secrets; print(secrets.token_hex(32))"
```

The address is `http://127.0.0.1:8787/mcp`. The running server reads live public Kalshi data automatically. If an upstream request fails, the tool reports an error. [Offline tests](../tests/README.md) use a mock provider.

## 2. Add it to the Claude app (not Claude Code)

1. On a host you control, keep Uvicorn private. Put an HTTPS reverse proxy or managed service in front and forward `/mcp` to it. Rate-limit requests, preserve `Authorization`, and do not log that header. Set a fresh `BRIDGE_TOKEN` in the host's secret settings, not in Git.
2. In Claude, open **Customize → Connectors → Add → Custom → Web** (or **Add custom connector**, depending on your plan). Enter your reachable URL, such as `https://bridge.example.com/mcp`.
3. Choose **No sign in** for OAuth, then add the fixed request header `Authorization` with value `Bearer YOUR_BRIDGE_TOKEN`. Use the actual host token and enable the connector in a chat.
4. Try: “Use Kalshi Bridge to list three open markets in the KXHIGHNY series. Show titles and tickers only.”

Claude's servers make the request, so localhost will not work as the connector address. If your connector setup does not offer fixed request headers, do not disable auth; use a supporting client or put an appropriate OAuth gateway in front. If your client sends an `Origin` header, configure only the specific trusted origin(s) in comma-separated `BRIDGE_ALLOWED_ORIGINS`; the server rejects unlisted origins.

[Claude remote connector instructions](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) · [Kalshi public market-data guide](https://docs.kalshi.com/getting_started/quick_start_market_data)

## 3. Use the ForBridge API coverage

The compact entry point exposes `list_markets` and `get_market` directly. For any of the 45 public GET operations from the Predictions 3.38.0 spec, use `list_public_endpoints` to discover the name and arguments, then `call_public_endpoint` to call it. This includes exchange status and schedule, markets, events, trades, order books, candles, series, and historical data. Calls always go to Kalshi; no sample data is served.

The ForBridge screenshots and text also describe signed REST calls (orders, queue positions, fills, balances, subaccounts, settlements), write operations (create, amend, and cancel orders; transfers; key management), and WebSocket channels. Those are separate from this public GET catalog. They are not automatically registered as tools. In particular, an order draft and the user's submission are separate steps. The repository does not include private Drive files or Kalshi credentials.

[FastMCP's FastAPI integration guide](https://gofastmcp.com/docs/integrations/fastapi) shows the ASGI mount and lifespan used here.
