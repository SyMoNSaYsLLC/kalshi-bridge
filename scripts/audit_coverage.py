"""Offline-only endpoint audit. Reads local provider specs and prints a Python data map.

Adapted from the existing FastMCP ZIP's endpoint_mapping.py. Nothing in this module
is imported by the MCP server and it cannot register or make provider requests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from pprint import pformat
from urllib.parse import urlsplit

from bridge.kalshi.benchmarks import CURRENT_PATH, HISTORY_PATH
from bridge.kalshi.prediction_routes import ROUTES
from bridge.kalshi.signed_reads import SIGNED_READS
from bridge.kalshi.websocket import CHANNELS

BASE = "/trade-api/v2"
KLEAR_BASE = "/klear-api/v1"
METHODS = {"get", "put", "post", "delete", "patch", "head", "options", "trace"}
AUTH_HEADERS = {"kalshi-access-key", "kalshi-access-signature", "kalshi-access-timestamp"}
SIGNED_SCHEMES = {"kalshiaccesskey", "kalshiaccesssignature", "kalshiaccesstimestamp"}
SECRET_HEADERS = AUTH_HEADERS | {"authorization", "proxy-authorization", "x-api-key", "cookie", "set-cookie"}
REST_SPECS = {"predictions": "openapi.yaml", "perps": "perps_openapi.yaml", "scm": "perps_scm_openapi.yaml"}
WS_SPECS = {"predictions": "asyncapi.yaml", "perps": "perps_asyncapi.yaml"}
MAX_SPEC_BYTES = 40 * 1024 * 1024


def load(path):
    import yaml

    with path.open("rb") as stream:
        blob = stream.read(MAX_SPEC_BYTES + 1)
    if len(blob) > MAX_SPEC_BYTES:
        raise ValueError(f"{path.name}: specification too large")
    doc = yaml.safe_load(blob)
    if not isinstance(doc, dict):
        raise ValueError(f"{path.name}: expected a YAML object")
    return doc, hashlib.sha256(blob).hexdigest()


def deref(obj, doc):
    """Resolve only local JSON pointers. Never fetch external refs."""
    seen = set()
    while isinstance(obj, dict) and '$ref' in obj:
        ref = obj['$ref']
        if not ref.startswith('#/') or ref in seen:
            raise ValueError(f'Unsupported or circular direct reference: {ref}')
        seen.add(ref)
        target = doc
        for part in ref[2:].split('/'):
            target = target[part.replace('~1','/').replace('~0','~')]
        obj = {**target, **{k:v for k,v in obj.items() if k != '$ref'}}
    return obj

def documented_server(servers):
    if not servers: return None, None
    entry=servers[0]; url=entry['url']
    for k,v in entry.get('variables',{}).items():
        url=url.replace('{'+k+'}', str(v['default']))
    parsed=urlsplit(url)
    if '{' in url: raise ValueError(f'Unresolved server variable: {url}')
    return parsed.hostname, parsed.path.rstrip('/')

def server_base(servers, service):
    _, path=documented_server(servers)
    if path: return path
    if service=='scm': return KLEAR_BASE
    return BASE+('/margin' if service=='perps' else '')

def full_path(path, prefix):
    if not path.startswith('/') or '?' in path or '#' in path or '..' in path.split('/'):
        raise ValueError(f'Invalid OpenAPI path: {path}')
    for base in (BASE,KLEAR_BASE):
        if path==base or path.startswith(base+'/'): return path
        if prefix==BASE+'/margin' and path.startswith('/portfolio/'): return BASE+path
        if prefix.startswith(base):
            suffix=prefix[len(base):]
            if suffix and (path==suffix or path.startswith(suffix+'/')): return base+path
    return prefix+path

def auth_details(op, doc, params):
    security=op.get('security',doc.get('security'))
    source='operation' if 'security' in op else 'inherited' if 'security' in doc else 'undocumented'
    explicit={p['name'].lower() for p in params if p.get('in')=='header' and p.get('required')}
    if AUTH_HEADERS <= explicit:
        return 'required','signed','required headers',security
    if explicit & AUTH_HEADERS:
        return 'required','unsupported','incomplete signing headers',security
    if security is None: return 'undocumented','unsupported',source,security
    if not security: return 'anonymous','anonymous',source,security
    schemes=doc.get('components',{}).get('securitySchemes',{})
    signed=False; bearer=False; anonymous=False
    for alternative in security:
        if not alternative: anonymous=True; continue
        names=set()
        for name in alternative:
            definition=deref(schemes.get(name,{}),doc)
            normalized=re.sub(r'[^a-z0-9]','',name.lower())
            header=str(definition.get('name','')).lower()
            if definition.get('type')=='apiKey' and definition.get('in')=='header' and header in AUTH_HEADERS:
                normalized=header.replace('-','')
            names.add(normalized)
        if names==SIGNED_SCHEMES: signed=True
        if len(alternative)==1:
            name=next(iter(alternative)); definition=deref(schemes.get(name,{}),doc)
            if (definition.get('type')=='http' and str(definition.get('scheme','')).lower()=='bearer') or definition.get('type') in {'oauth2','openIdConnect'}:
                bearer=True
    auth='optional' if anonymous else 'required'
    kind='signed' if signed else 'bearer' if bearer else 'anonymous' if anonymous else 'unsupported'
    return auth,kind,source,security

PUBLIC_TOOLS = {BASE + route[1]: name for name, route in ROUTES.items()}
SIGNED_TOOLS = {BASE + path: operation for operation, path in SIGNED_READS.items()}
REFERENCE_READS = {
    BASE + CURRENT_PATH: ("get_benchmark_value", ("id",), ("maxResolution",)),
    BASE + HISTORY_PATH: ("get_benchmark_history", ("id", "timespan", "timestamp"), ()),
}
CF_SOURCE = "https://docs.kalshi.com/cfbenchmarks/rest-passthrough"


def coverage(service, method, path, auth_kind, has_body):
    if method != "GET":
        return "intentionally excluded", None, "Only GET operations can be MCP tools."
    if has_body or any(c in path for c in ("{+", "*", "\\")):
        return "unresolved", None, "The route or body needs manual review."
    if service == "predictions" and path in REFERENCE_READS:
        status = "newly wired" if path == BASE + HISTORY_PATH else "already wired"
        return status, REFERENCE_READS[path][0], "Fixed production read with provider entitlement."
    if service == "predictions" and path in PUBLIC_TOOLS:
        if auth_kind != "anonymous":
            return "unresolved", None, "Documented auth differs from this bridge's public route; review."
        return "already wired", "call_public_endpoint:" + PUBLIC_TOOLS[path], "Static route; Kalshi request is signed."
    if service == "predictions" and path in SIGNED_TOOLS:
        if auth_kind != "signed":
            return "unresolved", None, "Documented auth differs from this bridge's signed route; review."
        return "already wired", "call_signed_endpoint:" + SIGNED_TOOLS[path], "Pinned signed GET ID and exact path."
    if (service == "perps" and path == BASE + "/margin/markets"
            and auth_kind in {"anonymous", "signed"}):
        return "already wired", "list_perps", "Bounded sample; availability depends on the configured environment."
    if service == "scm" or path.startswith(BASE + "/cfbenchmarks/"):
        return "intentionally excluded", None, "No Klear/SCM credential or generic CF passthrough tools."
    return "unresolved", None, "Documented operation is not in this bridge's static tool set."


def operation_rows(doc, service):
    if not str(doc.get("openapi", "")).startswith("3.") or not isinstance(doc.get("paths"), dict):
        raise ValueError(f"{service}: expected an OpenAPI 3 document with paths")
    for path, raw_item in doc["paths"].items():
        item = deref(raw_item, doc)
        for method, raw_op in item.items():
            if method.lower() not in METHODS:
                continue
            verb = method.upper()
            op = deref(raw_op, doc)
            servers = op.get("servers") or item.get("servers") or doc.get("servers")
            host, _ = documented_server(servers)
            full = full_path(path, server_base(servers, service))
            parameters = {}
            for raw_param in item.get("parameters", []) + op.get("parameters", []):
                param = deref(raw_param, doc)
                parameters[(param["in"], param["name"])] = param
            auth, auth_kind, security_source, _ = auth_details(op, doc, list(parameters.values()))
            body = deref(op.get("requestBody", {}), doc)
            formats = {}
            for media_type, media in body.get("content", {}).items():
                schema = deref(media.get("schema", {}), doc)
                formats[media_type] = {
                    "fields": sorted(schema.get("properties", {})),
                    "required": schema.get("required", []),
                }
            excluded = op.get("x-excluded") or item.get("x-excluded")
            if excluded:
                status, tool, reason = "intentionally excluded", None, "Marked excluded by the provider spec."
            else:
                status, tool, reason = coverage(service, verb, full, auth_kind, bool(body))
            yield (service, verb, full), {
                "operation_id": op.get("operationId"),
                "host": host, "auth": auth, "auth_kind": auth_kind, "security_source": security_source,
                "inputs": [
                    {"in": location, "name": name, "required": location == "path" or bool(param.get("required")),
                     "schema": json.loads(json.dumps(deref(param.get("schema", {}), doc), default=str))}
                    for (location, name), param in parameters.items()
                    if location != "header" or name.lower() not in SECRET_HEADERS
                ],
                "body_required": bool(body.get("required")), "body": formats,
                "status": status, "tool": tool, "reason": reason, "source": REST_SPECS[service],
            }


def markdown(specs, endpoints, channels):
    def cell(value):
        return str(value).replace("|", "\\|").replace("\n", " ").replace("\r", " ")

    def row(*columns):
        print("| " + " | ".join(cell(column) for column in columns) + " |")

    print("# Kalshi endpoint coverage\n\nOffline documentation audit, not live access or MCP registration proof.\n")
    for filename, spec in specs.items():
        print(f"- `{filename}` (version {spec['version']}): SHA-256 `{spec['sha256']}`")
    print("\n## REST\n")
    row("Service", "Method", "Path", "Documented auth", "Inputs", "Body", "Bridge status", "Tool / reason")
    row(*("---" for _ in range(8)))
    for (service, method, path), data in sorted(endpoints.items()):
        inputs = ", ".join(f"{p['in']}:{p['name']}{'*' if p['required'] else ''}" for p in data["inputs"])
        body = data.get("body", {})
        fields = "; ".join(f"{fmt}: {', '.join(v['fields'])}" for fmt, v in body.items()) or "None listed"
        row(service, method, path, data["auth"], inputs or "None", fields, data["status"],
            data["tool"] or data["reason"])
    print("\n*An asterisk marks a required parameter.*\n\n## WebSocket channels\n")
    row("Service", "Channel", "Address", "Status")
    row("---", "---", "---", "---")
    for (service, name), data in sorted(channels.items()):
        row(service, name, data["address"], data["status"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec_dir", type=Path, help="Local directory of official OpenAPI and AsyncAPI YAML files.")
    parser.add_argument("--format", choices=("python", "markdown"), default="python")
    args = parser.parse_args()
    specs, endpoints, channels = {}, {}, {}
    for service, filename in REST_SPECS.items():
        doc, digest = load(args.spec_dir / filename)
        specs[filename] = {"sha256": digest, "version": doc.get("info", {}).get("version")}
        for key, row in operation_rows(doc, service):
            if key in endpoints:
                raise ValueError(f"Duplicate REST method/path in {filename}: {key}")
            endpoints[key] = row
    for path, (tool, required, optional) in REFERENCE_READS.items():
        endpoints.setdefault(("predictions", "GET", path), {
            "auth": "required", "auth_kind": "signed", "host": "external-api.kalshi.com",
            "inputs": [{"in": "query", "name": name, "required": name in required}
                       for name in (*required, *optional)],
            "status": "newly wired" if path == BASE + HISTORY_PATH else "already wired", "tool": tool,
            "reason": "Reference-only route; provider entitlement required.", "source": CF_SOURCE,
        })
    for service, filename in WS_SPECS.items():
        doc, digest = load(args.spec_dir / filename)
        if not isinstance(doc.get("channels"), dict) or not doc.get("asyncapi"):
            raise ValueError(f"{filename}: expected an AsyncAPI document with channels")
        specs[filename] = {"sha256": digest, "version": doc.get("info", {}).get("version")}
        for key, raw in doc["channels"].items():
            channel = deref(raw, doc)
            address = channel.get("address", key)
            supported = service == "predictions" and (address in CHANNELS or key in CHANNELS)
            channels[(service, key)] = {"address": address, "status": "bounded sample" if supported else "not wired",
                                        "source": filename}
    if args.format == "markdown":
        markdown(specs, endpoints, channels)
    else:
        print("# Kalshi documentation inventory only. Never import for MCP registration.")
        for name, data in (("SPECIFICATIONS", specs), ("ENDPOINTS", endpoints), ("WEBSOCKET_CHANNELS", channels)):
            print(f"{name} = {pformat(data, sort_dicts=True, width=100)}\n")


if __name__ == "__main__":
    main()
