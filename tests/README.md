# Test the bridge

[Home](../README.md) / Tests

From the repository root:

```bash
python -m pip install -r bridge/requirements.txt -r tests/requirements.txt
python -m unittest discover -s tests -v
```

`test_bridge.py` exercises the FastMCP handshake, tool listing, market route allowlist, signed market requests, and bearer-token checks using a mocked Kalshi response. No live credentials are needed. GitHub Actions runs the same tests.

`test_kalshi_account.py` verifies production URL selection, signature input, socket subscriptions, and that write previews never contact Kalshi.

`test_market_data.py` checks unpaginated list handling and hard response limits.
