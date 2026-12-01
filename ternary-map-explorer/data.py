"""Load and tidy the well and production data once at startup."""

from pathlib import Path

import numpy as np
import pandas as pd

from rock_types import ROCK_TYPES
from theme import FORMATION_COLORS, OTHER_FORMATIONS

DATA_DIR = Path(__file__).parent / "data"

FORMATION_NAMES = {
    "Ohio Sh": "Ohio Shale",
    "Clinton Sh": "Clinton Shale",
    "Clinton Sd": "Clinton Sandstone",
    "Big Six Sd": "Big Six Sandstone",
    "Salt Sd": "Salt Sandstone",
    "Maxon Sd": "Maxon Sandstone",
    "Lockport Dol": "Lockport Dolomite",
    "Olentangy Mbr, Ohio Sh": "Olentangy Member",
}


def _load_wells():
    wells = (
        pd.read_csv(DATA_DIR / "test_composition.csv")
        .drop_duplicates("RecordNumber")
        .rename(
            columns={
                "RecordNumber": "well_id",
                "nlat83": "lat",
                "wlon83": "lon",
                "op": "operator",
                "fm_name": "formation",
            }
        )
    )
    wells["formation"] = wells["formation"].replace(FORMATION_NAMES)
    wells["group"] = wells["formation"].where(
        wells["formation"].isin(FORMATION_COLORS), OTHER_FORMATIONS
    )
    wells["operator"] = wells["operator"].str.title().str.replace(", Inc", " Inc")

    # Two-digit years: every well in this dataset was completed before 2000
    completed = pd.to_datetime(wells["cmpl"], format="%d-%b-%y", errors="coerce")
    wells["completed"] = completed.where(
        completed.dt.year < 2000, completed - pd.DateOffset(years=100)
    ).dt.year.astype("Int64")

    wells = wells[
        [
            "well_id",
            "lat",
            "lon",
            "operator",
            "formation",
            "group",
            "completed",
            "Quartz",
            "Carbonate",
            "Clay",
        ]
    ].reset_index(drop=True)
    wells["lithofacies"] = lithofacies(wells["Quartz"], wells["Carbonate"], wells["Clay"])
    return wells


def _to_xy(quartz, carbonate, clay):
    """Ternary percentages to 2D cartesian coordinates (quartz at the apex)."""
    total = np.asarray(quartz, float) + np.asarray(carbonate, float) + np.asarray(clay, float)
    q, c = np.asarray(quartz, float) / total, np.asarray(carbonate, float) / total
    return c + q / 2, q * np.sqrt(3) / 2


def _inside(x, y, polygon):
    """Vectorized ray-casting point-in-polygon test (boundary points count as inside
    whichever region is tested first)."""
    px, py = polygon
    inside = np.zeros_like(x, dtype=bool)
    on_edge = np.zeros_like(x, dtype=bool)
    for i in range(len(px)):
        x1, y1, x2, y2 = px[i - 1], py[i - 1], px[i], py[i]
        crosses = (y1 > y) != (y2 > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            x_at_y = (x2 - x1) * (y - y1) / (y2 - y1) + x1
        inside ^= crosses & (x < x_at_y)
        # Points sitting on an edge (common: compositions are whole percentages)
        cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
        within = (np.minimum(x1, x2) - 1e-9 <= x) & (x <= np.maximum(x1, x2) + 1e-9) & (
            np.minimum(y1, y2) - 1e-9 <= y
        ) & (y <= np.maximum(y1, y2) + 1e-9)
        on_edge |= (np.abs(cross) < 1e-9) & within
    return inside | on_edge


def lithofacies(quartz, carbonate, clay):
    """Name of the ROCK_TYPES region each composition falls in."""
    x, y = _to_xy(quartz, carbonate, clay)
    names = np.full(len(x), None, dtype=object)
    for name, _, vertices in ROCK_TYPES:
        polygon = _to_xy(*zip(*vertices))
        hit = (names == None) & _inside(x, y, polygon)  # noqa: E711
        names[hit] = name
    return names


def _load_production():
    prod = pd.read_csv(DATA_DIR / "YearlyProduction_table_1.csv")
    prod = prod.rename(columns={"RecordNumber": "well_id", "VolumeMCF": "mcf"})
    return prod[["well_id", "Year", "mcf"]]


wells = _load_wells()
production = _load_production()

cumulative_mmcf = production.groupby("well_id")["mcf"].sum() / 1_000
wells["cum_mmcf"] = wells["well_id"].map(cumulative_mmcf).round(1)

OPERATORS = wells["operator"].value_counts().index.tolist()

# Fixed color ranges so a well keeps its color whatever the filters
GAS_RANGE = (np.log10(wells["cum_mmcf"].clip(lower=0.1)).min(), np.log10(wells["cum_mmcf"]).max())
YEAR_RANGE = (int(wells["completed"].min()), int(wells["completed"].max()))
