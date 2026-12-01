"""Allowlisted GET requests for Kalshi account data."""
from bridge.kalshi.endpoint_catalog import detail, request_path
from bridge.kalshi.market_data import get_json
from bridge.kalshi.signing import REST_HOST, Credentials
from bridge.kalshi.signed_reads import SIGNED_READS


def signed_detail(operation):
    route = detail(operation)
    if operation not in SIGNED_READS:
        raise ValueError("Use an allowlisted signed GET operation ID")
    if route["method"] != "GET" or not route["signed"] or route["path"] != SIGNED_READS[operation]:
        raise ValueError("The signed read does not match the pinned operation route")
    return route


def signed_endpoints():
    result = {}
    for operation in SIGNED_READS:
        try:
            result[operation] = signed_detail(operation)["path"]
        except ValueError:
            continue
    return result


def get_account(credentials: Credentials, operation, arguments, fetch=get_json):
    signed_detail(operation)
    path = request_path(operation, arguments)
    return {"source": f"Kalshi {credentials.environment} signed REST",
            "data": fetch(REST_HOST[credentials.environment] + path, credentials.headers(path))}
