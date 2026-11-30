import json
import unittest

from fastapi.testclient import TestClient

from bridge.markets import BASE_URL, Reader
from bridge.server import create_app


def mock_provider(url, headers):
    market = {"ticker": "KXHIGHNY-TEST", "title": "Mock market", "status": "active"}
    return {"markets": [market], "cursor": ""} if "?" in url else {"market": market}


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.token = "a" * 64
        self.headers = {"Authorization": f"Bearer {self.token}",
                        "Accept": "application/json, text/event-stream"}
        self.client = TestClient(create_app(reader=Reader(fetch=mock_provider), token=self.token))
        self.addCleanup(self.client.close)

    def rpc(self, method, params=None):
        return self.client.post("/mcp", headers=self.headers, json={
            "jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).json()

    def test_connector_flow(self):
        negotiated = self.rpc("initialize", {"protocolVersion": "2025-11-25"})["result"]
        self.assertEqual(negotiated["protocolVersion"], "2025-11-25")
        self.headers["MCP-Protocol-Version"] = negotiated["protocolVersion"]
        notification = self.client.post("/mcp", headers=self.headers, json={
            "jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(notification.status_code, 202)
        tools = self.rpc("tools/list")["result"]["tools"]
        self.assertEqual({tool["name"] for tool in tools}, {"get_market", "list_markets"})
        result = self.rpc("tools/call", {"name": "list_markets"})["result"]
        data = json.loads(result["content"][0]["text"])
        self.assertEqual(data["source"], "Kalshi public REST")
        ticker = data["markets"][0]["ticker"]
        result = self.rpc("tools/call", {"name": "get_market", "arguments": {"ticker": ticker}})["result"]
        self.assertEqual(json.loads(result["content"][0]["text"])["market"]["ticker"], ticker)

    def test_auth_and_transport(self):
        self.assertEqual(self.client.post("/mcp", json={}).status_code, 401)
        self.assertEqual(self.client.get("/mcp", headers=self.headers).status_code, 405)
        self.assertEqual(self.client.post("/mcp", headers={
            **self.headers, "Origin": "https://unknown.invalid"}, json={}).status_code, 403)
        self.assertEqual(self.client.post("/mcp", headers=self.headers, json={
            "data": "x" * 16_384}).status_code, 413)

    def test_reject_unknown_tool_and_invalid_args(self):
        self.assertEqual(self.rpc("tools/call", {"name": "place_order"})["error"]["code"], -32602)
        self.assertTrue(self.rpc("tools/call", {"name": "get_market",
                         "arguments": {"ticker": "../bad"}})["result"]["isError"])
        self.assertTrue(self.rpc("tools/call", {"name": "list_markets",
                         "arguments": {"limit": True}})["result"]["isError"])

    def test_live_routes_without_network(self):
        requests = []

        def fetch(url, headers):
            requests.append((url, headers))
            row = {"ticker": "KXHIGHNY-TEST", "title": "Read-only fixture", "unused": 1}
            return {"markets": [row], "cursor": "next"} if "?" in url else {"market": row}

        reader = Reader(fetch=fetch)
        batch = reader.list_markets(limit=1, series_ticker="KXHIGHNY")
        self.assertTrue(batch["has_more"])
        market = reader.get_market(batch["markets"][0]["ticker"])["market"]
        self.assertNotIn("unused", market)
        self.assertEqual(requests, [
            (BASE_URL + "/markets?limit=1&status=open&series_ticker=KXHIGHNY", {}),
            (BASE_URL + "/markets/KXHIGHNY-TEST", {})])

    def test_provider_failure_is_not_replaced_by_sample_data(self):
        def fail(url, headers):
            raise ValueError("Upstream HTTP 503")

        with TestClient(create_app(reader=Reader(fetch=fail), token=self.token)) as client:
            payload = client.post("/mcp", headers=self.headers, json={
                "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "list_markets"}}).json()["result"]
        self.assertTrue(payload["isError"])
        self.assertEqual(payload["content"][0]["text"], "Upstream HTTP 503")

    def test_missing_secret_refuses_startup(self):
        with self.assertRaisesRegex(ValueError, "BRIDGE_TOKEN"):
            create_app()
