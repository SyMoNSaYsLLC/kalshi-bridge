# Kalshi Bridge

A small, read-only Python/FastAPI MCP server for Claude web and Desktop. It can list open Kalshi prediction markets and look up one market by ticker. It cannot place orders, access accounts, or handle money.

**Start here:** [Run the server and connect Claude](bridge/README.md). The default mode uses labeled sample data. One environment variable switches to Kalshi's public REST API. Neither a Claude API key nor a Kalshi key is needed for those reads; the bridge uses its own access token.

| Folder | What you'll find |
| --- | --- |
| [bridge/](bridge/README.md) | Setup, Claude connector instructions, MCP server, and Kalshi adapter |
| [tests/](tests/README.md) | Offline tests for the connector handshake, tools, and access controls |
| [legal/](legal/README.md) | MIT license |

No server is hosted by this repository. The Claude app connects to your deployed HTTPS URL, not to GitHub or localhost.
