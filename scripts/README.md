# Maintenance scripts

[Home](../README.md) / Scripts

[audit_coverage.py](audit_coverage.py) audits local provider specifications. It writes its report to stdout, never contacts an API, and cannot register tools. The separate [catalog helper](build_endpoint_catalog.py) produces a candidate metadata snapshot for manual review, not an automatically installed runtime catalog. The running bridge does not need YAML or PyYAML.

Download the intended files from the [Kalshi documentation index](https://docs.kalshi.com/llms.txt#openapi-specs) into one local folder: `openapi.yaml`, `perps_openapi.yaml`, `perps_scm_openapi.yaml`, `asyncapi.yaml`, and `perps_asyncapi.yaml`. From the repository root:

```bash
python -m pip install PyYAML
python -m scripts.audit_coverage /path/to/specs > endpoint_docs.py
python -m scripts.audit_coverage /path/to/specs --format markdown > ENDPOINT_COVERAGE.md
python -m scripts.build_endpoint_catalog /path/to/specs/openapi.yaml --output /path/to/scratch/catalog.json
```

The Python and Markdown audit maps include REST methods, paths, auth, input fields and coverage status, with WebSocket channels listed separately. These are documentation outputs, not executable endpoint definitions. A new signed read requires an explicit code review and static allowlist entry; no new provider operation is exposed by refreshing a report. Impact on live accounts and entitlements is not established by an offline inventory.
