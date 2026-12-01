import base64
import json
import unittest

from cryptography.hazmat.primitives.asymmetric import ed25519
from fastapi.testclient import TestClient

from bridge.kalshi.market_data import BASE_URL, Reader
from bridge.kalshi.prediction_routes import ROUTES
from bridge.kalshi.signing import Credentials
from bridge.server import create_app


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.requests = []

        def fetch(url, headers, **options):
            self.requests.append((url, headers))
            if url.endswith("/margin/markets"):
                return {"markets": [{"ticker": "FIRST"}, {"ticker": "SECOND"}]}
            if url.endswith("/series"):
                self.assertEqual(options, {"series_limit": 1})
                return {"series": [{"ticker": "FIRST"}, {"ticker": "SECOND"}]}
            if url.endswith("/exchange/status"):
                return {"exchange_active": True}
            market = {"ticker": "KXHIGHNY-TEST", "title": "Test market"}
            return {"markets": [market]} if "?" in url else {"market": market}

        self.key = ed25519.Ed25519PrivateKey.generate()
        credentials = Credentials("production", "test-key", self.key)
        self.token = "a" * 64
        self.client = self.enterContext(TestClient(create_app(Reader(fetch=fetch), token=self.token, credentials=credentials)))
        self.headers = {"Authorization": f"Bearer {self.token}",
                        "Accept": "application/json, text/event-stream"}
        init = self.rpc("initialize", {"protocolVersion": "2025-11-25",
                        "capabilities": {}, "clientInfo": {"name": "bridge-tests", "version": "1.0"}})
        self.headers["MCP-Protocol-Version"] = init["result"]["protocolVersion"]
        if init.get("_session"):
            self.headers["Mcp-Session-Id"] = init["_session"]
        reply = self.client.post("/mcp", headers=self.headers, json={
            "jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(reply.status_code, 202)

    def rpc(self, method, params=None):
        response = self.client.post("/mcp", headers=self.headers, json={
            "jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        result["_session"] = response.headers.get("Mcp-Session-Id")
        return result

    def tool(self, name, **kwargs):
        return self.rpc("tools/call", {"name": name, "arguments": kwargs})["result"]

    def test_tool_discovery_and_live_adapter(self):
        found = self.rpc("tools/list")["result"]["tools"]
        self.assertEqual(len(found), 11)
        self.assertIn("call_signed_endpoint", {tool["name"] for tool in found})
        self.assertEqual(len(ROUTES), 44)
        row = self.tool("list_markets", limit=1, series_ticker="KXHIGHNY")
        self.assertFalse(row.get("isError"), row)
        self.assertIn("KXHIGHNY-TEST", json.dumps(row))
        self.assert_signed_request("/markets", "?limit=1&status=open&series_ticker=KXHIGHNY")

    def test_catalog_call_is_allowlisted(self):
        row = self.tool("call_public_endpoint", endpoint="get_exchange_status")
        self.assertFalse(row.get("isError"), row)
        self.assert_signed_request("/exchange/status")
        self.assertTrue(self.tool("call_public_endpoint", endpoint="/portfolio/orders")["isError"])
        self.assertTrue(self.tool("get_market", ticker="../bad")["isError"])
        self.assertEqual(len(self.requests), 1)

    def test_perps_limit_is_applied_locally(self):
        row = self.tool("list_perps", limit=1)["structuredContent"]
        self.assertEqual(row["markets"], [{"ticker": "FIRST"}])
        self.assertTrue(row["truncated"])
        self.assert_signed_request("/margin/markets")

    def test_series_limit_is_applied_locally(self):
        row = self.tool("call_public_endpoint", endpoint="list_series", arguments={"limit": 1})
        self.assertEqual(row["structuredContent"]["data"],
                         {"series": [{"ticker": "FIRST"}], "truncated": True})
        self.assert_signed_request("/series")

    def assert_signed_request(self, path, query=""):
        self.assertEqual(len(self.requests), 1)
        url, headers = self.requests[0]
        self.assertEqual(url, BASE_URL + path + query)
        self.assertEqual(headers["KALSHI-ACCESS-KEY"], "test-key")
        payload = (headers["KALSHI-ACCESS-TIMESTAMP"] + "GET/trade-api/v2" + path).encode()
        self.key.public_key().verify(base64.b64decode(headers["KALSHI-ACCESS-SIGNATURE"]), payload)

    def test_missing_credentials_refuses_startup(self):
        with self.assertRaisesRegex(ValueError, "Kalshi credentials"):
            create_app(token=self.token)

    def test_auth(self):
        self.assertEqual(self.client.post("/mcp", json={}).status_code, 401)
        self.assertEqual(self.client.post("/mcp", headers={
            **self.headers, "Origin": "https://unknown.invalid"}, json={}).status_code, 403)

    def test_fixed_header_alternative_and_ambiguity(self):
        self.assertEqual(self.client.post("/mcp", headers={
            **self.headers, "x-api-key": self.token}, json={}).status_code, 401)
        self.headers.pop("Authorization")
        self.headers["x-api-key"] = self.token
        self.assertIn("tools", self.rpc("tools/list")["result"])

    def test_cf_history_route_and_aligned_timestamp(self):
        rejected = self.tool("get_benchmark_history", index_id="BRTI", timespan="HOUR",
                             timestamp="2026-08-21T14:15:00.000Z")
        self.assertTrue(rejected.get("isError"), rejected)
        self.assertEqual(self.requests, [])
        result = self.tool("get_benchmark_history", index_id="BRTI", timespan="HOUR",
                           timestamp="2026-08-21T14:00:00Z")
        self.assertFalse(result.get("isError"), result)
        self.assert_signed_request("/cfbenchmarks/history/values",
                                   "?id=BRTI&timespan=HOUR&timestamp=2026-08-21T14%3A00%3A00.000Z")

    def test_missing_token_refuses_startup(self):
        with self.assertRaisesRegex(ValueError, "BRIDGE_TOKEN"):
            create_app()
