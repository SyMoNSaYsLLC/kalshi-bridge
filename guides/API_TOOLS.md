# Kalshi API tools

[Home](../README.md) / [Guides](README.md) / API tools

## Tool coverage

The compact entry point exposes `list_markets` and `get_market` directly. For any of the 44 published public GET operations from the Predictions 3.38.0 spec, use `list_public_endpoints` to discover the name and arguments, then `call_public_endpoint` to call it. This includes exchange status and schedule, markets, events, trades, order books, candles, series, and historical data. These are public-data endpoints in Kalshi’s documentation, but the bridge signs them too. No sample data is served.

- `list_signed_endpoints` shows the 42 published authenticated GETs in the supplied Predictions spec. `call_signed_endpoint` uses an operation ID such as `GetBalance`, `GetOrders`, `GetOrderGroups`, or `GetFills`. It cannot call a write operation.
- `list_feed_channels` and `sample_feed` cover bounded Predictions WebSocket reads. For example, pass `channel="orderbook_delta"` and one or more market tickers, `channel="cfbenchmarks_value_5hz"` with index IDs, or `channel="pyth_value"` with underlying tickers. Fill and user-order feeds use Kalshi's dedicated user host. Results are short samples, not a continuous relay.
- `list_perps` lists margin markets where available in the configured environment. `get_benchmark_value` reads a CF Benchmarks index via Kalshi's authenticated production passthrough. These are entry points, not the full Perps or direct CF Benchmarks APIs. Entitled external feeds and Margin WebSockets are separate and not wired here.

## Write examples

[Order Groups](../bridge/ORDER_GROUPS.md) walks through the Python request and all seven related operations. The metadata in `endpoint_catalog.json` covers 145 Predictions REST operations: 45 public GETs, 48 signed GETs, and 52 writes. `private_api.preview_write()` gives you the method, URL, header names, JSON body, and documented success fields for a write. It does not sign or send the request, and it isn't registered as a FastMCP tool. Seventeen entries are marked `x-excluded` by the spec. They stay in the catalog for reference and cannot be called or previewed. Field presence checks in a preview are not exchange validation.

[Kalshi production and demo URLs](https://docs.kalshi.com/getting_started/api_environments) · [Kalshi API keys](https://docs.kalshi.com/getting_started/api_keys) · [Kalshi WebSocket quickstart](https://docs.kalshi.com/getting_started/quick_start_websockets) · [FastMCP FastAPI integration](https://gofastmcp.com/docs/integrations/fastapi)
