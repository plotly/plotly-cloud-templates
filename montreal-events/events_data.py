"""
Montreal public events (Ville de Montréal open data, "Événements publics").

Loads the live dataset from the city's CKAN datastore API and keeps it in memory,
refreshing every few hours (the city updates it daily). If the API can't be reached,
falls back to the bundled evenements.csv snapshot, so the app always has data.

Dataset: https://donnees.montreal.ca/dataset/evenements-publics
"""

import io
import json
import logging
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

API_URL = "https://donnees.montreal.ca/api/3/action/datastore_search"
RESOURCE_ID = "6decf611-6f11-4f34-bb36-324d804c9bad"  # the "Événements" CSV resource
USER_AGENT = "montreal-events-dash-app"
SNAPSHOT = Path(__file__).parent / "evenements.csv"
REFRESH_SECONDS = 6 * 3600
PAGE_SIZE = 1000

log = logging.getLogger(__name__)
_cache = {"df": None, "loaded_at": 0.0, "source": None}


def _fetch_live(timeout=20):
    rows, offset, total, fields = [], 0, None, None
    while total is None or offset < total:
        query = urllib.parse.urlencode({"resource_id": RESOURCE_ID, "limit": PAGE_SIZE, "offset": offset})
        req = urllib.request.Request(f"{API_URL}?{query}", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            result = json.load(resp)["result"]
        records = result["records"]
        if not records:
            break
        rows += records
        offset += len(records)
        total = result["total"]
        fields = [f["id"] for f in result["fields"] if f["id"] != "_id"]
    # Round-trip through CSV so types and missing values match the bundled snapshot exactly.
    buf = io.StringIO()
    pd.DataFrame(rows)[fields].to_csv(buf, index=False)
    buf.seek(0)
    return pd.read_csv(buf)


def get_events():
    """The events DataFrame, refreshed from the live API at most every REFRESH_SECONDS."""
    stale = time.time() - _cache["loaded_at"] > REFRESH_SECONDS
    if _cache["df"] is None or stale:
        try:
            _cache.update(df=_fetch_live(), source="live")
        except Exception as exc:  # network down, API change, etc.
            log.warning("Live events fetch failed (%s); using bundled snapshot", exc)
            if _cache["df"] is None:
                _cache.update(df=pd.read_csv(SNAPSHOT), source="snapshot")
        _cache["loaded_at"] = time.time()
    return _cache["df"]


def source():
    """'live' or 'snapshot', for the data note in the UI."""
    return _cache["source"]
