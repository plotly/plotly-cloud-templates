"""Download outlines for the Wind Field basemap.

- US states: PublicaMundi MappingAPI us-states.json (the file used across the Plotly docs)
- Mexico (the box reaches south of the border): Natural Earth 50m admin-0 countries (public domain)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir from sys.path

from common import RAW, download, log  # noqa: E402

FILES = {
    "us-states.json": "https://raw.githubusercontent.com/PublicaMundi/MappingAPI/master/data/geojson/us-states.json",
    "ne_50m_admin_0_countries.geojson": "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_countries.geojson",
}

if __name__ == "__main__":
    for name, url in FILES.items():
        dest = download(url, RAW / name)
        log(f"{dest.name}: {dest.stat().st_size / 1e6:,.1f} MB")
