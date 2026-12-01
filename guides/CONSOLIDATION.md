# FastMCP consolidation

Baseline: `bf0e4ad`, the existing public kalshi-bridge server. Incoming reference: the 17-file Kalshi FastMCP bundle. This update keeps the original entry point, FastMCP 4.2.6 pin, and existing tools. It doesn't publish the incoming alternate FastMCP 2 server, install its dependencies over the existing pin, or make provider specs executable.

| Incoming file | Existing bridge integration |
| --- | --- |
| `server.py`, `remote_auth.py` | Stdio added to `bridge/server.py`; the existing Streamable HTTP factory remains. The fixed header uses the existing bridge token as a compatible alternative, and only one credential header is accepted. |
| `reference_reads.py` | `bridge/kalshi/benchmarks.py` explicitly implements the existing recent read and the new history read. |
| `endpoint_mapping.py`, `coverage_report.py` | `scripts/audit_coverage.py` uses local specs to emit a Python data map or Markdown documentation. It does not modify runtime registration. |
| `setup_specs.py` and generated inventory | Not used by the server. Obtain official docs separately, then run the optional offline audit. |
| `CLAUDE_SETUP.md`, `README.md`, `ENDPOINT_COVERAGE.md` | Consolidated into the existing setup, API, and scripts guides. |
| `auth.py`, alternate `requirements.txt`, examples and prior results | Existing signing and pinned dependencies retained. No credentials or old test-result claims are imported. |

All signing remains in the existing Kalshi client. Account reads now pin both operation ID and path to the already exposed signed GET set. The new tool does not expose order placement, fund transfers, cancellation, or account writes. The repo retains its [MIT license](../legal/LICENSE).

Verification: this revision was prepared without running tests, contacting live trading APIs, or deploying.
