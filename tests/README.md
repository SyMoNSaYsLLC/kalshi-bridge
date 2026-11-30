# Test the bridge

From the repository root:

```bash
python -m pip install -r bridge/requirements.txt -r tests/requirements.txt
python -m unittest discover -s tests -v
```

`test_bridge.py` runs the FastAPI endpoint in-process, from the MCP handshake through calling both tools. It covers blocked calls, upstream errors, and exact upstream GET URLs using a mock provider. It does not contact Claude, run a live deployment, or request Kalshi data.
