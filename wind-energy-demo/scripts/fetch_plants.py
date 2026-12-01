"""Download the EIA-860 generator table (with plant coordinates and balancing authority)
from Catalyst Cooperative's open PUDL data release.

Source: https://catalyst.coop/pudl/  (CC-BY-4.0; underlying data is EIA-860/860M, public domain)
    https://s3.us-west-2.amazonaws.com/pudl.catalyst.coop/stable/out_eia__yearly_generators.parquet
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir from sys.path

from common import RAW, download, log  # noqa: E402

URL = "https://s3.us-west-2.amazonaws.com/pudl.catalyst.coop/stable/out_eia__yearly_generators.parquet"

if __name__ == "__main__":
    dest = download(URL, RAW / "pudl_generators.parquet")
    log(f"{dest.name}: {dest.stat().st_size / 1e6:,.1f} MB")
