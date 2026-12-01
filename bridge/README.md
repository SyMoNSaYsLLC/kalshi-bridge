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

## 2. Choose how to start it

### Local stdio (desktop client starts the process)

From the repository root, with the Kalshi read-only credentials above set in the
client's process environment:

```bash
python -m pip install -r bridge/requirements.txt
python -m bridge.server --stdio
```

Configure a stdio-capable desktop client to launch the virtual environment's
Python with arguments `-m`, `bridge.server`, `--stdio` and with the repository
root as its working directory. If that client cannot select a working
directory, set `PYTHONPATH` to the absolute repository root in its local
launch environment instead. This mode opens no listener and doesn't use
`BRIDGE_TOKEN`. Keep the private key in a file outside the repo, not inline in
client settings. The Claude Web custom-connector flow below is not stdio.

### Hosted Streamable HTTP (existing FastAPI factory)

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

1. On a host you control, keep Uvicorn private. Put an HTTPS reverse proxy on port 443 or managed service in front and forward `/mcp` to it. Rate-limit requests and preserve the one credential header you use. Don't log `Authorization` or `x-api-key`. Set a fresh `BRIDGE_TOKEN` in host secret settings, not in Git.
2. In Claude, open **Customize → Connectors → Add → Custom → Web** (or **Add custom connector**, depending on your plan). Enter your reachable URL, such as `https://bridge.example.com/mcp`.
3. Choose **No sign in** only if your client allows fixed headers. Send either `Authorization: Bearer YOUR_BRIDGE_TOKEN` (the existing setup) or `x-api-key: YOUR_BRIDGE_TOKEN` (the fixed-header alternative). Use the same actual host token either way. Sending both or duplicate credential headers is rejected. The token never becomes a Kalshi signing header.
4. Try: “Use Kalshi Bridge to list three open markets in the KXHIGHNY series. Show titles and tickers only.”

Claude's servers make the request, so localhost will not work as the connector address. If your connector setup does not offer fixed request headers, do not disable auth; use a supporting client or put an appropriate OAuth gateway in front. If your client sends an `Origin` header, configure only the specific trusted origin(s) in comma-separated `BRIDGE_ALLOWED_ORIGINS`; the server rejects unlisted origins.

[Claude remote connector instructions](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) · [Kalshi public market-data guide](https://docs.kalshi.com/getting_started/quick_start_market_data)

## Find the code

- [server.py](server.py): Start here for tool registration, the stdio command, and the authenticated FastAPI app.
- [kalshi/](kalshi/README.md): The Kalshi API client, signing, route catalogs, and WebSocket samples.
- [API tools and examples](../guides/README.md): Learn which tools are available and how to use them.
- [Maintenance scripts](../scripts/README.md): Regenerate the endpoint catalog.
