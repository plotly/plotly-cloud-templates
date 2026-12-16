"""
Build data/pings.parquet and data/vessels.parquet from one day of NOAA AIS data.

Source: NOAA Office for Coastal Management / BOEM "AIS Data Handler"
https://coast.noaa.gov/htdata/CMSP/AISDataHandler/2024/index.html
One zip per day, one CSV row per vessel position report (thinned by NOAA to about
one report per vessel per minute), for US coastal and inland waters.

    pip install -r requirements.txt
    python scripts/build_data.py                  # downloads 2024-07-17 (~390 MB)
    python scripts/build_data.py path/to/AIS_2024_07_17.zip

The app reads only the two parquet files this writes.
"""

import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

DAY = "2024_07_17"
URL = f"https://coast.noaa.gov/htdata/CMSP/AISDataHandler/2024/AIS_{DAY}.zip"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data"

# AIS ship-type codes (ITU-R M.1371) plus the 1001-1025 codes NOAA uses for
# vessels whose type comes from the US Coast Guard vessel database
TYPE_GROUPS = {
    "Cargo": [*range(70, 80), 1003, 1004, 1016],
    "Tanker": [*range(80, 90), 1017, 1024],
    "Passenger": [*range(60, 70), 1012, 1013, 1014, 1015],
    "Fishing": [30, 1001, 1002],
    "Tug & tow": [21, 22, 31, 32, 52, 1023, 1025],
    "Pleasure & sail": [36, 37, 1019],
}
GROUP_NAMES = [*TYPE_GROUPS, "Other"]  # index = code stored in the parquet


def type_group(codes):
    out = np.full(len(codes), len(GROUP_NAMES) - 1, dtype="uint8")
    for i, values in enumerate(TYPE_GROUPS.values()):
        out[np.isin(codes, values)] = i
    return out


def download(dest):
    if dest.exists():
        return dest
    print(f"Downloading {URL}")
    tmp = dest.with_suffix(".part")
    urllib.request.urlretrieve(URL, tmp)
    tmp.rename(dest)
    return dest


def read_csv(zip_path):
    with zipfile.ZipFile(zip_path) as zf:
        name = next(n for n in zf.namelist() if n.endswith(".csv"))
        with zf.open(name) as f:
            table = pacsv.read_csv(
                f,
                convert_options=pacsv.ConvertOptions(
                    include_columns=["MMSI", "BaseDateTime", "LAT", "LON", "SOG",
                                     "VesselName", "VesselType", "Length", "CallSign"],
                    column_types={"MMSI": pa.int64(), "VesselType": pa.float64(),
                                  "Length": pa.float64(), "BaseDateTime": pa.timestamp("s")},
                ),
            )
    return table.to_pandas()


def main():
    zip_path = Path(sys.argv[1]) if len(sys.argv) > 1 else download(ROOT / f"AIS_{DAY}.zip")
    df = read_csv(zip_path)
    print(f"{len(df):,} raw reports, {df.MMSI.nunique():,} MMSIs")

    # Valid ship MMSIs are 9 digits starting 2-7. This drops search-and-rescue
    # aircraft (111...), base stations (00...), aids to navigation (99...) and junk.
    first = df.MMSI // 100_000_000
    df = df[(df.MMSI >= 200_000_000) & (df.MMSI < 800_000_000) & (first >= 2) & (first <= 7)]
    # 102.3 kn means "speed not available"; anything above 50 kn is a bad fix
    df = df[df.SOG.between(0, 50) & df.LAT.between(-10, 75) & df.LON.between(-180, -50)]
    df = df.drop_duplicates(["MMSI", "BaseDateTime"])

    # One row per vessel: its most frequent reported name and type, longest length
    by = df.groupby("MMSI")
    vessels = pd.DataFrame({
        "name": by.VesselName.agg(lambda s: s.mode().iat[0] if s.notna().any() else ""),
        "callsign": by.CallSign.agg(lambda s: s.mode().iat[0] if s.notna().any() else ""),
        "vtype": by.VesselType.agg(lambda s: s.mode().iat[0] if s.notna().any() else 0),
        "length": by.Length.max(),
    }).reset_index()
    vessels["group"] = type_group(vessels.vtype.fillna(0).astype(int).to_numpy())
    vessels["length"] = vessels.length.where(vessels.length.between(1, 500)).round().astype("Float32")
    vessels["name"] = vessels.name.fillna("").str.strip().str.title()
    vessels = vessels.reset_index(names="vid")
    vessels["vid"] = vessels.vid.astype("uint32")

    df = df.merge(vessels[["MMSI", "vid"]], on="MMSI")
    midnight = df.BaseDateTime.dt.normalize().min()
    pings = pd.DataFrame({
        "vid": df.vid.to_numpy(),
        "t": ((df.BaseDateTime - midnight).dt.total_seconds()).astype("int32").to_numpy(),
        # 1e-5 degrees is about a metre: plenty for a map, and integers sorted by
        # vessel then time delta-encode to a fraction of the size of float32s
        "lat": np.round(df.LAT.to_numpy() * 1e5).astype("int32"),
        "lon": np.round(df.LON.to_numpy() * 1e5).astype("int32"),
        "sog": np.round(df.SOG.to_numpy() * 10).astype("int16"),
    }).sort_values(["vid", "t"], kind="stable")

    OUT.mkdir(exist_ok=True)
    pq.write_table(
        pa.Table.from_pandas(pings, preserve_index=False),
        OUT / "pings.parquet",
        compression="zstd", compression_level=9, use_dictionary=False,
        column_encoding={c: "DELTA_BINARY_PACKED" for c in pings.columns},
        row_group_size=2_000_000,
    )
    vessels = vessels.drop(columns=["vtype"]).rename(columns={"MMSI": "mmsi"})
    vessels.attrs = {}
    table = pa.Table.from_pandas(vessels, preserve_index=False).replace_schema_metadata(
        {"groups": ",".join(GROUP_NAMES), "day": str(midnight.date())})
    pq.write_table(table, OUT / "vessels.parquet", compression="zstd")

    for f in OUT.glob("*.parquet"):
        print(f"{f.name}: {f.stat().st_size / 1e6:,.1f} MB")
    print(f"{len(pings):,} pings, {len(vessels):,} vessels on {midnight.date()}")
    print(vessels.group.map(dict(enumerate(GROUP_NAMES))).value_counts().to_string())


if __name__ == "__main__":
    main()
