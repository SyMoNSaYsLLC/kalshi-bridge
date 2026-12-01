"""Two fixed reads through Kalshi's entitled production CF Benchmarks passthrough."""
from datetime import datetime
import re
from urllib.parse import urlencode

from bridge.kalshi.market_data import BASE_URL

CURRENT_PATH = "/cfbenchmarks/values"
HISTORY_PATH = "/cfbenchmarks/history/values"
RESOLUTIONS = ("PER_SECOND", "PER_200MS")
TIMESPANS = ("YEAR", "MONTH", "DAY", "HOUR")
INDEX = re.compile(r"[A-Z0-9_-]{1,128}", re.ASCII)
UTC_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.000)?Z")


def _production_index(environment, index_id):
    if environment != "production":
        raise ValueError("CF Benchmarks requires production credentials and a Kalshi entitlement")
    if type(index_id) is not str or not INDEX.fullmatch(index_id):
        raise ValueError("Use a CF Benchmarks index ID, not a URL or display name")


def current(reader, environment, index_id, max_resolution=None):
    _production_index(environment, index_id)
    query = {"id": index_id}
    if max_resolution is not None:
        if type(max_resolution) is not str or max_resolution not in RESOLUTIONS:
            raise ValueError("max_resolution must be PER_SECOND or PER_200MS")
        query["maxResolution"] = max_resolution
    return reader.fetch(BASE_URL + CURRENT_PATH + "?" + urlencode(query), {})


def history(reader, environment, index_id, timespan, timestamp):
    _production_index(environment, index_id)
    if type(timespan) is not str or timespan not in TIMESPANS:
        raise ValueError("timespan must be YEAR, MONTH, DAY, or HOUR")
    if type(timestamp) is not str or not UTC_TIMESTAMP.fullmatch(timestamp):
        raise ValueError("Use a UTC timestamp as YYYY-MM-DDTHH:MM:SS[.000]Z")
    try:
        value = datetime.fromisoformat(timestamp)
    except ValueError:
        raise ValueError("Timestamp is not a valid calendar date and time") from None
    if (value.minute or value.second or (timespan != "HOUR" and value.hour)
            or (timespan in {"MONTH", "YEAR"} and value.day != 1)
            or (timespan == "YEAR" and value.month != 1)):
        raise ValueError("Timestamp must be aligned to the requested UTC timespan")
    query = {"id": index_id, "timespan": timespan, "timestamp": value.isoformat(timespec="milliseconds").replace("+00:00", "Z")}
    return reader.fetch(BASE_URL + HISTORY_PATH + "?" + urlencode(query), {})
