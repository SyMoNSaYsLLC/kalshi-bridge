# Run the bridge and connect Claude

[Home](../README.md) / Bridge

**Start here:** [Create the Kalshi key](#1-create-a-production-api-key) → [Start the server](#2-start-it-locally) → [Connect Claude](#3-add-it-to-the-claude-app-not-claude-code).

The **Kalshi key** stays on the machine running the bridge. The **bridge token** is the only credential you give Claude. This configuration is for one account owner; don't reuse or share the token.

## 1. Create a production API key

1. Sign in to your [Kalshi production profile](https://kalshi.com/account/profile). In **API Keys**, select **Create New API Key**.
2. Give the key a name you’ll recognize, such as **Kalshi Bridge Production**. Keep Ed25519, Kalshi’s default, or select RSA if another client that uses this key requires it. If the form lets you choose scopes, use `read` only for this bridge.
3. Save the downloaded `.txt` file immediately and record the matching **Key ID**. Kalshi won’t let you retrieve the private key again after you close the page. Keep the complete PEM file, including its `BEGIN` and `END` lines, unchanged. The name you entered is a label, not the Key ID.
4. Store the file outside the repo and synced folders, where only the account running the bridge can read it. On Windows, one option is to paste `%LOCALAPPDATA%` into File Explorer, create `KalshiBridge\secrets`, and save the file as `production-key.txt` there. That folder and filename are examples, not Kalshi requirements. You can keep the original filename and point the bridge to it.

See [Kalshi’s official API key guide](https://docs.kalshi.com/getting_started/api_keys).

### Configure the bridge

Every running bridge needs a key ID and private key file. Configure these on the server, never in Claude:

| Setting | Purpose |
| --- | --- |
| `KALSHI_KEY_ID` | The Kalshi key ID for this environment |
| `KALSHI_PRIVATE_KEY_FILE` | Path to your PEM private key, mounted as a host secret |
| `KALSHI_PRIVATE_ENV` | Defaults to `production`. Use `demo` only with a separate demo key. |

Keep the bridge bearer token private too. Anyone with that token can call the enabled tools as the account owner, so don't share a private connector or enter the Kalshi private key in Claude. Use the narrowest credentials and account entitlements available. The server signs every Kalshi request with the configured key; there is no unsigned fallback. Keep this deployment single-user.

Windows PowerShell example (adjust the filename or path if you saved the download elsewhere). Run this in the same window you use to start the server:

```powershell
$env:KALSHI_PRIVATE_KEY_FILE = Join-Path $env:LOCALAPPDATA 'KalshiBridge\secrets\production-key.txt'
$env:KALSHI_KEY_ID = (Read-Host 'Kalshi API key ID (not the private key)').Trim()
$env:KALSHI_PRIVATE_ENV = 'production'
```

On other hosts, set `KALSHI_PRIVATE_KEY_FILE` to the absolute path of a private file or mounted secret that the bridge can read.

## 2. Start it locally

After setting your Kalshi credentials, run from the repository root in a Python 3.11+ virtual environment:

```bash
python -m pip install -r bridge/requirements.txt
export BRIDGE_TOKEN="$(python -c 'import secrets; print(secrets.token_hex(32))')"
python -m uvicorn bridge.server:from_env --factory --host 127.0.0.1 --port 8787 --limit-concurrency 16 --no-access-log
```

On Windows PowerShell, replace the `export` line with:

```powershell
$env:BRIDGE_TOKEN = python -c "import secrets; print(secrets.token_hex(32))"
```

The address is `http://127.0.0.1:8787/mcp`. The running server makes signed calls to Kalshi. If an upstream request fails, the tool reports an error. [Offline tests](../tests/README.md) use a mock provider.

## 3. Add it to the Claude app (not Claude Code)

1. On a host you control, keep Uvicorn private. Put an HTTPS reverse proxy on port 443 or managed service in front and forward `/mcp` to it. Rate-limit requests, preserve `Authorization`, and do not log that header. Set a fresh `BRIDGE_TOKEN` in the host's secret settings, not in Git.
2. In Claude, open **Customize → Connectors → Add → Custom → Web** (or **Add custom connector**, depending on your plan). Enter your reachable URL, such as `https://bridge.example.com/mcp`.
3. Choose **No sign in** under Authentication (the bridge uses a bearer token instead of OAuth), then add the fixed request header `Authorization` with value `Bearer YOUR_BRIDGE_TOKEN`. Use the actual host token and enable the connector in a chat.
4. Try: “Use Kalshi Bridge to list three open markets in the KXHIGHNY series. Show titles and tickers only.”

Claude's servers make the request, so localhost will not work as the connector address. If your connector setup does not offer fixed request headers, do not disable auth; use a supporting client or put an appropriate OAuth gateway in front. If your client sends an `Origin` header, configure only the specific trusted origin(s) in comma-separated `BRIDGE_ALLOWED_ORIGINS`; the server rejects unlisted origins.

[Claude remote connector instructions](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) · [Kalshi public market-data guide](https://docs.kalshi.com/getting_started/quick_start_market_data)

## Find the code

| File | What to look for |
| --- | --- |
| [`server.py`](server.py) | FastMCP tools, FastAPI hosting, and bridge-token checks |
| [`markets.py`](markets.py) | Market examples and the HTTP client |
| [`predictions.py`](predictions.py) and [`public_catalog.py`](public_catalog.py) | Market-data routes and input limits |
| [`private_api.py`](private_api.py) | Kalshi key loading, signatures, account reads, and offline write previews |
| [`feeds.py`](feeds.py) | Short WebSocket samples |
| [`build_endpoint_catalog.py`](build_endpoint_catalog.py) | Regenerates the runtime catalog from the source spec |

See the [API tools guide](../guides/API_TOOLS.md) for coverage and examples.

## Regenerate the catalog from the endpoint reference

The bridge uses the committed [endpoint catalog](endpoint_catalog.json). It does not need the raw OpenAPI document at runtime. To regenerate, obtain the version of the [Kalshi Predictions OpenAPI specification](https://docs.kalshi.com/llms.txt#openapi-specs) you intend to target and save it outside the repo. Pass its local path to the generator. Review any differences before updating the committed catalog; the live specification may be newer than the current catalog.

```bash
python -m pip install PyYAML
python -m bridge.build_endpoint_catalog /path/to/predictions.openapi.yaml
python -m bridge.build_endpoint_catalog /path/to/predictions.openapi.yaml --check
```

Commit the generated `bridge/endpoint_catalog.json` with source changes. The generator records route metadata; public operations still need the public dispatcher’s parameter and response handling before being exposed.
