# Test the bridge

From the repository root:

```bash
python -m pip install -r bridge/requirements.txt -r tests/requirements.txt
python -m unittest discover -s tests -v
```

`test_bridge.py` exercises the FastMCP handshake, tool listing, public route allowlist, and bearer-token checks using a mocked Kalshi response. No live credentials are needed. GitHub Actions runs the same tests.
