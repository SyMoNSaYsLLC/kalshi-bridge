# Kalshi Bridge

Connect the Claude app to live Kalshi market data, account tools, and WebSocket feeds. The Python bridge uses FastMCP and FastAPI, signs requests with a Kalshi key held on your server, and defaults to production.

**[Start here: create your key, run the bridge, and connect Claude](bridge/README.md)** · [Open the server code](bridge/server.py)

## Find your way around

| Folder | What it contains |
| --- | --- |
| [`bridge/`](bridge/README.md) | Setup steps and a map of the Python server |
| [`guides/`](guides/README.md) | API coverage, examples, and links to maintenance instructions |
| [`scripts/`](scripts/README.md) | Maintenance commands for the endpoint catalog |
| [`tests/`](tests/README.md) | Offline tests. No real keys or network requests needed |
| [`legal/`](legal/README.md) | MIT license and project notices |

## What connects to what

```text
Desktop client ── local stdio ──> Kalshi Bridge ── signed reads ──> Kalshi
Claude Web connector ── HTTPS /mcp + bridge token ──> same tool set
```

The bridge token never replaces your Kalshi key. Keep the private key on the server, outside Git and synced folders. [See supported tools and limits](guides/API_TOOLS.md).
