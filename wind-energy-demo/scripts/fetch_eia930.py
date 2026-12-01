"""Download the EIA-930 six-month BALANCE and INTERCHANGE files the events need.

Source: EIA Hourly Electric Grid Monitor bulk files (no API key)
    https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/
Files are cached in data_raw/; build_snapshot.py does all the parsing.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir from sys.path

from common import EIA930_URL, FIXED_EVENTS, PEAK_YEAR_HALVES, RAW, download, log  # noqa: E402


def halves() -> list[tuple[str, str]]:
    out = []
    for ev in FIXED_EVENTS.values():
        out += ev["halves"]
    out += PEAK_YEAR_HALVES
    return sorted(set(out))


def main() -> None:
    for year, half in halves():
        for kind in ("BALANCE", "INTERCHANGE"):
            url = EIA930_URL.format(kind=kind, year=year, half=half)
            dest = RAW / f"EIA930_{kind}_{year}_{half}.csv"
            log(f"{kind} {year} {half} -> {dest.name}")
            download(url, dest)
            log(f"  {dest.stat().st_size / 1e6:,.1f} MB")


if __name__ == "__main__":
    main()
