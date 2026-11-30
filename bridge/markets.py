"""Read live data from fixed public Kalshi GET routes."""
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE_URL = "https://external-api.kalshi.com/trade-api/v2"
TICKER_PATTERN = r"[A-Z0-9_-]{1,128}"
FIELDS = ("ticker", "event_ticker", "title", "status", "close_time", "yes_bid_dollars",
          "yes_ask_dollars", "no_bid_dollars", "no_ask_dollars", "rules_primary")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get_json(url, headers):
    req = Request(url, method="GET", headers={"Accept": "application/json", **headers})
    try:
        with build_opener(NoRedirect()).open(req, timeout=8) as rsp:
            raw = rsp.read(1_048_577)
    except HTTPError as exc:
        status = exc.code
        exc.close()
        hint = ("; check access and entitlements" if status in (401, 403)
                else "; wait and retry" if status == 429 else "")
        raise ValueError(f"Upstream HTTP {status}{hint}") from None
    except (URLError, OSError):
        raise ValueError("Data provider was unreachable or timed out") from None
    if len(raw) > 1_048_576:
        raise ValueError("Provider response exceeded the size limit")
    try:
        result = json.loads(raw)
    except (ValueError, UnicodeError):
        raise ValueError("Provider returned invalid JSON") from None
    if not isinstance(result, dict):
        raise ValueError("Unexpected provider response shape")
    return result


def ticker(value):
    if not isinstance(value, str) or not re.fullmatch(TICKER_PATTERN, value):
        raise ValueError("Enter an uppercase Kalshi ticker, not a URL")
    return value


def summarize(row):
    if not isinstance(row, dict):
        raise ValueError("Unexpected Kalshi market data")
    return {key: row[key] for key in FIELDS if key in row}


class Reader:
    def __init__(self, *, fetch=get_json):
        self.fetch = fetch

    def list_markets(self, limit=5, series_ticker=None):
        if type(limit) is not int or not 1 <= limit <= 10:
            raise ValueError("limit must be an integer from 1 through 10")
        query = {"limit": limit, "status": "open"}
        if series_ticker is not None:
            query["series_ticker"] = ticker(series_ticker)
        result = self.fetch(BASE_URL + "/markets?" + urlencode(query), {})
        rows = result.get("markets")
        if not isinstance(rows, list):
            raise ValueError("Unexpected Kalshi market list")
        return {"source": "Kalshi market-data REST", "markets": [summarize(row) for row in rows[:limit]],
                "has_more": bool(result.get("cursor"))}

    def get_market(self, ticker):
        if not isinstance(ticker, str) or not re.fullmatch(TICKER_PATTERN, ticker):
            raise ValueError("Enter an uppercase Kalshi ticker, not a URL")
        result = self.fetch(BASE_URL + "/markets/" + ticker, {})
        return {"source": "Kalshi market-data REST", "market": summarize(result.get("market"))}
