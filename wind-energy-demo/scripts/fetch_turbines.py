"""Download the USGS U.S. Wind Turbine Database (public domain).

Source: https://energy.usgs.gov/uswtdb/  ->  uswtdbCSV.zip
build_snapshot.py aggregates turbines to projects inside the wind-belt box.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir from sys.path

from common import RAW, download, log  # noqa: E402

URL = "https://energy.usgs.gov/uswtdb/assets/data/uswtdbCSV.zip"

if __name__ == "__main__":
    dest = download(URL, RAW / "uswtdbCSV.zip")
    log(f"{dest.name}: {dest.stat().st_size / 1e6:,.1f} MB")
