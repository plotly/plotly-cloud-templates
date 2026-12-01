"""Shared paths, event windows and a cached downloader for the fetch scripts.

Run every script from the project root with the project venv, e.g.
    .venv/bin/python -I scripts/fetch_eia930.py
Raw downloads land in data_raw/ (gitignored, cached); the compact snapshot the app
reads is written to data/ by build_snapshot.py.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data_raw"
DATA = ROOT / "data"
RAW.mkdir(exist_ok=True)
DATA.mkdir(exist_ok=True)

LOCAL_TZ = "America/Chicago"  # every event window is defined in US Central time

# Fixed, well-documented events. The third window ("peak-2026") is chosen from the
# data by build_snapshot.py: the week around the highest Lower-48 demand hour of 2026.
FIXED_EVENTS = {
    "uri-2021": {
        "label": "Winter Storm Uri",
        "short": "Uri · Feb 2021",
        "start": "2021-02-10",
        "end": "2021-02-20",  # inclusive (local days)
        "halves": [("2021", "Jan_Jun")],
    },
    "elliott-2022": {
        "label": "Winter Storm Elliott",
        "short": "Elliott · Dec 2022",
        "start": "2022-12-21",
        "end": "2022-12-27",
        "halves": [("2022", "Jul_Dec")],
    },
}
PEAK_YEAR_HALVES = [("2026", "Jan_Jun"), ("2026", "Jul_Dec")]

EIA930_URL = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_{kind}_{year}_{half}.csv"

HEADERS = {"User-Agent": "wind-grid-demo/1.0 (public-data research script)"}


def download(url: str, dest: Path, retries: int = 3) -> Path:
    """Stream `url` to `dest` unless it is already there (delete it to refetch)."""
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            with requests.get(url, headers=HEADERS, stream=True, timeout=120) as r:
                r.raise_for_status()
                with open(tmp, "wb") as fh:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        fh.write(chunk)
            tmp.rename(dest)
            return dest
        except Exception as exc:  # noqa: BLE001 - retry on any network error
            print(f"  attempt {attempt} failed for {url}: {exc}", file=sys.stderr)
            time.sleep(5 * attempt)
    raise RuntimeError(f"could not download {url}")


def log(msg: str) -> None:
    print(msg, flush=True)
