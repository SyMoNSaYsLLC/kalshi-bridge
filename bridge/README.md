# Run the bridge and connect Claude

`server.py` handles MCP messages using FastAPI. `markets.py` translates two tools into fixed public Kalshi GET requests. `requirements.txt` lists what Python needs to start the server.

## 1. Start it locally

From the repository root in a Python virtual environment:

```bash
python -m pip install -r bridge/requirements.txt
export BRIDGE_TOKEN="$(python -c 'import secrets; print(secrets.token_hex(32))')"
python -m uvicorn bridge.server:from_env --factory --host 127.0.0.1 --port 8787 --limit-concurrency 16 --no-access-log
```

On Windows PowerShell, replace the `export` line with:

```powershell
$env:BRIDGE_TOKEN = python -c "import secrets; print(secrets.token_hex(32))"
```

The address is `http://127.0.0.1:8787/mcp`. Start with the [offline tests](../tests/README.md). To use live public data, set `KALSHI_LIVE=1` (PowerShell: `$env:KALSHI_LIVE = "1"`) and restart. Missing or failed live data never falls back to the fixture.

## 2. Add it to the Claude app (not Claude Code)

1. On a host you control, keep Uvicorn private. Put an HTTPS reverse proxy or managed service in front and forward `/mcp` to it. Rate-limit requests, preserve `Authorization`, and do not log that header. Set a fresh `BRIDGE_TOKEN` in the host's secret settings, not in Git.
2. In Claude, open **Customize → Connectors → Add → Custom → Web** (or **Add custom connector**, depending on your plan). Enter your reachable URL, such as `https://bridge.example.com/mcp`.
3. Choose **No sign in** for OAuth, then add the fixed request header `Authorization` with value `Bearer YOUR_BRIDGE_TOKEN`. Use the actual host token and enable the connector in a chat.
4. Try: “Use Kalshi Bridge to list three open markets in the KXHIGHNY series. Show titles and tickers only.” For the default fixture, use `EXAMPLE-WEATHER` instead.

Claude's servers make the request, so localhost will not work as the connector address. If your connector setup does not offer fixed request headers, do not disable auth; use a supporting client or put an appropriate OAuth gateway in front. If your client sends an `Origin` header, configure only the specific trusted origin(s) in comma-separated `BRIDGE_ALLOWED_ORIGINS`; the server rejects unlisted origins.

[Claude remote connector instructions](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) · [Kalshi public market-data guide](https://docs.kalshi.com/getting_started/quick_start_market_data)

## 3. Read or extend the code

Claude calls `initialize` to agree on a protocol version, `tools/list` to see the tool descriptions and argument schemas, then `tools/call` to use one. The server returns JSON over Streamable HTTP without relying on server-sent events or session state.

To add another public read, implement a fixed GET route and input validation in `markets.py`, register its name/schema and handler in `server.py`, and add a mocked provider test. Don't accept arbitrary URLs or add order, position, or account endpoints to this starter.
