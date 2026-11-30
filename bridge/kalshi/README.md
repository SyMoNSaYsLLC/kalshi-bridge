# Kalshi API adapter

[Home](../../README.md) / [Bridge](../README.md) / Kalshi adapter

| When you need to… | Open this file |
| --- | --- |
| Fetch market data or change the HTTP response limits | [market_data.py](market_data.py) |
| Look up or extend a Predictions market route | [prediction_routes.py](prediction_routes.py), [market_routes.py](market_routes.py) |
| Work on signed account reads | [account.py](account.py) |
| Load keys or change how requests are signed | [signing.py](signing.py) |
| Add or adjust a bounded WebSocket sample | [websocket.py](websocket.py) |
| Inspect route metadata or preview a write offline | [endpoint_catalog.py](endpoint_catalog.py), [generated catalog](endpoint_catalog.json) |

Start with the [API tools guide](../../guides/API_TOOLS.md) and Kalshi's linked docs before adding routes. Keep the allowlist narrow, add an offline test for URL construction and response handling, and don't embed credentials. To refresh generated metadata, use the [catalog script](../../scripts/README.md).
