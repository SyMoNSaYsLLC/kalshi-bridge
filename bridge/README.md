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

The compact entry point exposes `list_markets` and `get_market` directly. For any of the 44 published public GET operations from the Predictions 3.38.0 spec, use `list_public_endpoints` to discover the name and arguments, then `call_public_endpoint` to call it. This includes exchange status and schedule, markets, events, trades, order books, candles, series, and historical data. Calls always go to Kalshi; no sample data is served.

## 4. Enable signed reads and feeds (owner-only)

Public tools still need no Kalshi API key. Only follow these steps for signed account reads or feeds.

### Create a production API key

1. Sign in to your [Kalshi production profile](https://kalshi.com/account/profile). In **API Keys**, select **Create New API Key**.
2. Give the key a name you’ll recognize, such as **Kalshi Bridge Production**. Keep Ed25519, Kalshi’s default, or select RSA if another client that uses this key requires it. If the form lets you choose scopes, use `read` only for this bridge.
3. Save the downloaded `.txt` file immediately and record the matching **Key ID**. Kalshi won’t let you retrieve the private key again after you close the page. Keep the complete PEM file, including its `BEGIN` and `END` lines, unchanged. The name you entered is a label, not the Key ID.
4. Store the file outside the repo and synced folders, where only the account running the bridge can read it. On Windows, one option is to paste `%LOCALAPPDATA%` into File Explorer, create `KalshiBridge\secrets`, and save the file as `production-key.txt` there. That folder and filename are examples, not Kalshi requirements. You can keep the original filename and point the bridge to it.

See [Kalshi’s official API key guide](https://docs.kalshi.com/getting_started/api_keys).

### Configure the bridge

Set these variables in a separate, single-user bridge deployment:

| Setting | Purpose |
| --- | --- |
| `KALSHI_ENABLE_PRIVATE_TOOLS=1` | Register the signed and WebSocket tools |
| `KALSHI_KEY_ID` | The Kalshi key ID for this environment |
| `KALSHI_PRIVATE_KEY_FILE` | Path to your PEM private key, mounted as a host secret |
| `KALSHI_PRIVATE_ENV` | Defaults to `production`. Use `demo` only with a separate demo key. |

Keep the bridge bearer token private too. Anyone with that token can call the enabled tools as the account owner, so don't share a private connector or enter the Kalshi private key in Claude. Use the narrowest credentials and account entitlements available. A demo setting affects signed tools, not the public production market catalog.

Windows PowerShell example (adjust the filename or path if you saved the download elsewhere). Run this in the same window you use to start the server:

```powershell
$env:KALSHI_PRIVATE_KEY_FILE = Join-Path $env:LOCALAPPDATA 'KalshiBridge\secrets\production-key.txt'
$env:KALSHI_KEY_ID = (Read-Host 'Kalshi API key ID (not the private key)').Trim()
$env:KALSHI_PRIVATE_ENV = 'production'
$env:KALSHI_ENABLE_PRIVATE_TOOLS = '1'
```

On other hosts, set `KALSHI_PRIVATE_KEY_FILE` to the absolute path of a private file or mounted secret that the bridge can read.

- `list_signed_endpoints` shows the 42 published authenticated GETs in the supplied Predictions spec. `call_signed_endpoint` uses an operation ID such as `GetBalance`, `GetOrders`, `GetOrderGroups`, or `GetFills`. It cannot call a write operation.
- `list_feed_channels` and `sample_feed` cover bounded Predictions WebSocket reads. For example, pass `channel="orderbook_delta"` and one or more market tickers, `channel="cfbenchmarks_value_5hz"` with index IDs, or `channel="pyth_value"` with underlying tickers. Fill and user-order feeds use Kalshi's dedicated user host. Results are short samples, not a continuous relay.
- `list_perps` lists production margin markets where available. `get_benchmark_value` reads a CF Benchmarks index via Kalshi's authenticated production passthrough. These are entry points, not the full Perps or direct CF Benchmarks APIs. Entitled external feeds and Margin WebSockets are separate and not wired here.

## 5. Study the write requests without submitting them

[Order Groups](ORDER_GROUPS.md) walks through the Python request and all seven related operations. The metadata in `endpoint_catalog.json` covers 145 Predictions REST operations: 45 public GETs, 48 signed GETs, and 52 writes. `private_api.preview_write()` gives you the method, URL, header names, JSON body, and documented success fields for a write. It does not sign or send the request, and it isn't registered as a FastMCP tool. Seventeen entries are marked `x-excluded` by the spec. They stay in the catalog for reference and cannot be called or previewed. Field presence checks in a preview are not exchange validation.

[Kalshi production and demo URLs](https://docs.kalshi.com/getting_started/api_environments) · [Kalshi API keys](https://docs.kalshi.com/getting_started/api_keys) · [Kalshi WebSocket quickstart](https://docs.kalshi.com/getting_started/quick_start_websockets) · [FastMCP FastAPI integration](https://gofastmcp.com/docs/integrations/fastapi)

## Regenerate the catalog from the endpoint reference

The repository's [ApiEndpoints.md](../ApiEndpoints.md) is an OpenAPI YAML document saved with a Markdown extension. After editing the reference, use Python 3.11+ with PyYAML installed:

```bash
python -m pip install PyYAML
python -m bridge.build_endpoint_catalog ApiEndpoints.md
python -m bridge.build_endpoint_catalog ApiEndpoints.md --check
```

Commit the generated `bridge/endpoint_catalog.json` with source changes. The generator records route metadata; public operations still need the public dispatcher’s parameter and response handling before being exposed.
