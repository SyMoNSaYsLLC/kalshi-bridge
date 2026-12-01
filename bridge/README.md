# Deploy the Kalshi OAuth connector

[Home](../README.md) / Bridge

The only MCP URL is `https://symoneural.com/mcp/kalshi`. This is a Python 3.11+
FastMCP Streamable HTTP server. It proxies five read-only tools to Kalshi's
official [hosted MCP endpoint](https://docs.kalshi.com/getting_started/mcp),
using each user's own OAuth token for that endpoint. It has no Kalshi API key,
private signing key, Anthropic key, or shared connector token.

## 1. Install and run behind the existing proxy

From the repository root on the host:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Generate two independent server-internal secrets and place them in the host's
secret store or protected service environment. Neither is sent to Claude or
Kalshi. Keep the same values across restarts:

```bash
.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))'
.venv/bin/python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

| Environment variable | Value |
| --- | --- |
| `OAUTH_JWT_SIGNING_KEY` | First generated value, at least 32 characters |
| `OAUTH_STORAGE_KEY` | Second generated Fernet key |
| `OAUTH_STORE_PATH` | Absolute persistent private directory, such as `/var/lib/kalshi-bridge/oauth` |

Restrict the storage directory to the service account. It must survive
restarts and must not be in Git or a synced folder. Run one Uvicorn worker:

```bash
.venv/bin/python -m uvicorn bridge.server:from_env --factory --host 127.0.0.1 --port 8787 --workers 1 --no-access-log
```

On the existing HTTPS proxy, forward these paths to `http://127.0.0.1:8787`
without changing DNS or other site routes:

- `/mcp/kalshi` and `/mcp/kalshi/*` for MCP, OAuth, callback, and the client document.
- `/.well-known/oauth-protected-resource/mcp/kalshi` for MCP discovery.
- `/.well-known/oauth-authorization-server/mcp/kalshi` for OAuth discovery.

For the existing Caddy 2.6.2 site block in `SyMoNeuRaL-Server/ops/Caddyfile`,
add this matcher and handler before the final `handle { file_server }` fallback.
Keep every existing route unchanged:

```caddyfile
@kalshi_mcp path /mcp/kalshi /mcp/kalshi/* /.well-known/oauth-protected-resource/mcp/kalshi /.well-known/oauth-authorization-server/mcp/kalshi
skip_log @kalshi_mcp
handle @kalshi_mcp {
    reverse_proxy 127.0.0.1:8787 {
        flush_interval -1
    }
}
```

`skip_log` is the spelling used by Caddy 2.6; later releases call it
`log_skip`. It keeps OAuth codes and query strings out of the site access log.
Preserve the request path, `Authorization`, `Host`, and HTTPS forwarding headers.
Do not log token responses or tool results in the bridge. The reverse proxy needs
no shared API key. Do not route `/authorize`, `/token`, or `/register` at the
site root; the bridge scopes those paths under `/mcp/kalshi`. Run `caddy validate`
against the full site config before reloading, then check existing site routes.

Before connecting Claude, verify these public documents return JSON:

```text
https://symoneural.com/mcp/kalshi/healthz
https://symoneural.com/mcp/kalshi/client.json
https://symoneural.com/.well-known/oauth-protected-resource/mcp/kalshi
https://symoneural.com/.well-known/oauth-authorization-server/mcp/kalshi
```

An unauthenticated POST to `/mcp/kalshi` must return `401` with a
`WWW-Authenticate` challenge. It must never return a balance, position, or fill.

## 2. Kalshi OAuth client and consent

Kalshi's authorization-server metadata advertises Client ID Metadata Documents
(CIMD), not automatic dynamic client registration. The bridge publishes its
public client document at `https://symoneural.com/mcp/kalshi/client.json`; that
URL is its client ID. The document declares the exact callback
`https://symoneural.com/mcp/kalshi/auth/callback` and portfolio-read scope.
FastMCP uses PKCE and its own consent page before redirecting to Kalshi.

Kalshi may still require you to approve this app or register it manually. If
Kalshi rejects the CIMD client, register this exact client ID and callback with
Kalshi, request `read::mcp_portfolio`, and supply any registration instructions
Kalshi provides. A Kalshi API key is not an OAuth client secret. The user who
connects must review Kalshi's consent screen and select **Authorize**; the
bridge cannot complete that sign-in on the user's behalf.

## 3. Add the connector in Claude

In the Claude app open **Customize → Connectors → Add custom connector**. Name
it **Kalshi Bridge** and paste `https://symoneural.com/mcp/kalshi`. Continue,
choose **Sign in now** or **Sign in when needed**, and leave request headers
empty. Follow the browser to Kalshi, sign in to the primary account, review
the requested **Read portfolio** permission, and authorize. Enable **Kalshi
Bridge** in a chat.

Ask Claude to search for one market and inspect its ticker, then read your
balance. In the tool activity, check for `search_markets`, `get_market`, and
`get_balance`. Positions and fills use the same Kalshi sign-in. No Claude Code,
local Desktop configuration, or Anthropic API key is required.

Use only this connector. Remove any earlier **Kalshi Public** test connector
whose temporary tunnel URL was used for an earlier test.

## Local tests

```bash
.venv/bin/python -m pip install -r tests/requirements.txt
.venv/bin/python -m unittest discover -s tests -v
```

The unit tests use fake user tokens and no live Kalshi account. They verify
OAuth discovery, client registration, denial of unauthenticated account
requests, and routing each tool call with the current user's token.
