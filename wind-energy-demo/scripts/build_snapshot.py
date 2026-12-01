"""Turn the raw downloads in data_raw/ into the compact snapshot in data/ that the app reads.

Run after fetch_eia930.py, fetch_plants.py, fetch_turbines.py and fetch_outlines.py:
    .venv/bin/python -I scripts/build_snapshot.py
Then run fetch_era5.py (it reads data/events.json written here).

Outputs (all in data/):
    events.json            event windows (fixed + the data-selected 2026 peak week)
    ba_hourly.csv.gz       EIA-930 hourly demand / forecast / interchange / generation by fuel, per BA
    links_hourly.csv.gz    EIA-930 hourly interchange per BA pair, reconciled from both sides
    nodes.csv              where each BA is drawn on the map, per event
    plants.csv.gz          EIA-860 plants operating at each event (plant-level, primary fuel)
    wind_projects.csv      USGS USWTDB turbines aggregated to projects inside the wind-belt box
    outlines.json          state + Mexico outlines for the Wind Field basemap
"""

from __future__ import annotations

import io
import json
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir from sys.path

from common import DATA, FIXED_EVENTS, LOCAL_TZ, PEAK_YEAR_HALVES, RAW, log  # noqa: E402

FUELS = ["nuclear", "coal", "gas", "oil", "hydro", "wind", "solar", "storage", "other"]
UTC_FMT = "%m/%d/%Y %I:%M:%S %p"

# Wind Field box (lon/lat) — the central-US wind belt, Texas to the Dakotas.
WIND_BOX = {"lon": (-112.0, -82.0), "lat": (25.0, 49.0)}

# Foreign neighbours have no EIA-860 plants, so they are drawn at their main load
# centre (approximate, documented in the README). CENACE ties to two separate US
# areas, so it gets one node per side.
FOREIGN_ANCHORS = {
    "AESO": ("Alberta (AESO)", -114.07, 51.05),
    "BCHA": ("British Columbia Hydro", -123.12, 49.28),
    "HQT": ("Hydro-Québec", -73.57, 45.50),
    "IESO": ("Ontario IESO", -79.38, 43.65),
    "MHEB": ("Manitoba Hydro", -97.14, 49.90),
    "NBSO": ("New Brunswick Power", -66.64, 45.96),
    "SPC": ("SaskPower", -104.61, 50.45),
    "CEN-W": ("CENACE (Baja California)", -115.45, 32.62),
    "CEN-E": ("CENACE (Northeast Mexico)", -100.31, 25.67),
}
# BAs created after the EIA-860 year we use for placement: place them at the plants
# of the areas / utilities they were formed from.
PLACEMENT_ALIASES = {
    "SWPW": {"ba": ["WACM", "WAUW"]},  # SPP RTO West (Apr 2026) took over WACM + WAUW
    "BHBA": {"utility": "Black Hills Power"},
    "SIKE": {"utility": "Sikeston"},
}


# ── EIA-930 BALANCE ────────────────────────────────────────────────────────────
def _fuel_of(col: str) -> str | None:
    """Map an EIA-930 'Net Generation (MW) from …' column (any schema year) to a fuel group."""
    name = re.sub(r"\s+", " ", col)
    m = re.match(r"Net Generation \(MW\) from (.+?)(?: \((?:Imputed|Adjusted)\))?$", name)
    if not m:
        return None
    src = m.group(1).lower()
    rules = [
        ("coal", "coal"), ("natural gas", "gas"), ("nuclear", "nuclear"), ("petroleum", "oil"),
        ("hydro", "hydro"), ("pumped storage", "hydro"), ("solar", "solar"), ("wind", "wind"),
        ("battery", "storage"), ("energy storage", "storage"), ("geothermal", "other"),
        ("other fuel", "other"), ("unknown fuel", "other"),
    ]
    for key, fuel in rules:
        if key in src:
            return fuel
    raise ValueError(f"unmapped fuel column: {col}")


def load_balance(year: str, half: str) -> pd.DataFrame:
    path = RAW / f"EIA930_BALANCE_{year}_{half}.csv"
    raw = pd.read_csv(path, thousands=",", low_memory=False)
    raw.columns = [re.sub(r"\s+", " ", c).strip() for c in raw.columns]
    out = pd.DataFrame(
        {
            "ts": pd.to_datetime(raw["UTC Time at End of Hour"], format=UTC_FMT, utc=True),
            "ba": raw["Balancing Authority"],
            "demand": raw["Demand (MW) (Adjusted)"].fillna(raw["Demand (MW)"]),
            "forecast": raw["Demand Forecast (MW)"],
            "netgen": raw["Net Generation (MW) (Adjusted)"].fillna(raw["Net Generation (MW)"]),
            "interchange": raw["Total Interchange (MW) (Adjusted)"].fillna(raw["Total Interchange (MW)"]),
        }
    )
    gen_cols = [c for c in raw.columns if c.startswith("Net Generation (MW) from")]
    for fuel in FUELS:
        adj = [c for c in gen_cols if c.endswith("(Adjusted)") and _fuel_of(c) == fuel]
        base = [c for c in gen_cols if not c.endswith(("(Adjusted)", "(Imputed)")) and _fuel_of(c) == fuel]
        a = raw[adj].sum(axis=1, min_count=1) if adj else pd.Series(np.nan, index=raw.index)
        b = raw[base].sum(axis=1, min_count=1) if base else pd.Series(np.nan, index=raw.index)
        out[fuel] = a.fillna(b)
    return out


# ── Events ─────────────────────────────────────────────────────────────────────
def local_window(start: str, end: str) -> pd.DatetimeIndex:
    """UTC hour-ending timestamps covering local days start..end inclusive."""
    t0 = pd.Timestamp(start, tz=LOCAL_TZ)
    t1 = pd.Timestamp(end, tz=LOCAL_TZ) + pd.Timedelta(days=1)
    return pd.date_range(t0 + pd.Timedelta(hours=1), t1, freq="h").tz_convert("UTC")


def pick_peak_event(bal: pd.DataFrame, ref: pd.DataFrame) -> dict:
    us = set(ref.loc[(ref["U.S. BA"] == "Yes") & (ref["Generation Only BA"] == "No"), "BA Code"])
    d = bal[bal.ba.isin(us)].dropna(subset=["demand"])
    per_hour = d.groupby("ts").agg(total=("demand", "sum"), n=("ba", "nunique"))
    per_hour = per_hour[per_hour.n >= 0.95 * per_hour.n.median()]
    peak_ts = per_hour.total.idxmax()
    peak_local = peak_ts.tz_convert(LOCAL_TZ)
    start = (peak_local - pd.Timedelta(days=3)).strftime("%Y-%m-%d")
    end = (peak_local + pd.Timedelta(days=3)).strftime("%Y-%m-%d")
    last_local = bal.ts.max().tz_convert(LOCAL_TZ) - pd.Timedelta(days=1)
    if pd.Timestamp(end, tz=LOCAL_TZ) > last_local:  # keep the window inside published data
        end = last_local.strftime("%Y-%m-%d")
    log(f"  2026 Lower-48 peak: {per_hour.total.max():,.0f} MW at {peak_local:%Y-%m-%d %H:%M} CT")
    return {
        "label": f"{peak_local:%B} {peak_local.year} demand peak",
        "short": f"Peak · {peak_local:%b} {peak_local.year}",
        "start": start,
        "end": end,
        "peak_ts": peak_ts.isoformat(),
        "peak_mw": int(round(per_hour.total.max())),
    }


# ── Interchange ────────────────────────────────────────────────────────────────
def load_links(year: str, half: str, hours: pd.DatetimeIndex) -> pd.DataFrame:
    path = RAW / f"EIA930_INTERCHANGE_{year}_{half}.csv"
    raw = pd.read_csv(
        path,
        usecols=["Balancing Authority", "Directly Interconnected Balancing Authority", "Interchange (MW)", "UTC Time at End of Hour", "DIBA_Region"],
        thousands=",",
        low_memory=False,
    )
    raw["ts"] = pd.to_datetime(raw["UTC Time at End of Hour"], format=UTC_FMT, utc=True)
    raw = raw[raw.ts.isin(hours)].copy()
    a = raw["Balancing Authority"].astype(str)
    b = raw["Directly Interconnected Balancing Authority"].astype(str)
    # CENACE: split by which side of the border it ties into.
    is_cen = b == "CEN"
    b = b.where(~is_cen, np.where(a.isin(["CISO", "IID"]), "CEN-W", "CEN-E"))
    mw = raw["Interchange (MW)"].astype(float)  # EIA: positive = net outflow from the reporting BA
    lo = np.where(a < b, a, b)
    hi = np.where(a < b, b, a)
    signed = np.where(a < b, mw, -mw)  # positive = flow lo -> hi
    df = pd.DataFrame({"ts": raw.ts.values, "a": lo, "b": hi, "mw": signed}).dropna()
    links = df.groupby(["ts", "a", "b"], as_index=False).agg(mw=("mw", "mean"), n_reports=("mw", "size"))
    return links


# ── Node placement ─────────────────────────────────────────────────────────────
def load_generators() -> pd.DataFrame:
    g = pd.read_parquet(
        RAW / "pudl_generators.parquet",
        columns=[
            "report_date", "operational_status", "plant_id_eia", "plant_name_eia", "utility_name_eia",
            "balancing_authority_code_eia", "latitude", "longitude", "capacity_mw",
            "fuel_type_code_pudl", "energy_source_code_1", "state",
        ],
    )
    g["year"] = pd.to_datetime(g.report_date.astype(str)).dt.year
    g = g[(g.operational_status == "existing") & g.latitude.notna() & g.longitude.notna()].copy()
    fuel = g.fuel_type_code_pudl.astype(str).replace({"waste": "other", "nan": "other"})
    fuel = fuel.where(g.energy_source_code_1.astype(str) != "MWH", "storage")
    g["fuel"] = fuel
    return g


def plants_for(gens: pd.DataFrame, year: int) -> pd.DataFrame:
    """Plant-level table from the EIA-860 year closest to (and not after) `year`."""
    yr = max(y for y in gens.year.unique() if y <= year)
    g = gens[gens.year == yr]
    cap_by_fuel = g.groupby(["plant_id_eia", "fuel"]).capacity_mw.sum().reset_index()
    primary = cap_by_fuel.sort_values("capacity_mw").groupby("plant_id_eia").tail(1).set_index("plant_id_eia").fuel
    p = g.groupby("plant_id_eia").agg(
        name=("plant_name_eia", "first"),
        utility=("utility_name_eia", "first"),
        ba=("balancing_authority_code_eia", "first"),
        lat=("latitude", "first"),
        lon=("longitude", "first"),
        mw=("capacity_mw", "sum"),
        state=("state", "first"),
    )
    p["fuel"] = primary
    p = p[p.mw >= 1].reset_index()
    p.attrs["eia860_year"] = int(yr)
    return p


def spread(nodes: pd.DataFrame, min_sep: float = 1.15, iters: int = 80) -> pd.DataFrame:
    """Nudge overlapping nodes apart (in cos-lat scaled degrees); bigger nodes move less."""
    x = nodes.lon.to_numpy(float).copy()
    y = nodes.lat.to_numpy(float).copy()
    w = np.sqrt(nodes.cap_mw.clip(lower=200).to_numpy(float))
    k = np.cos(np.radians(38))
    for _ in range(iters):
        moved = False
        for i in range(len(x)):
            for j in range(i + 1, len(x)):
                dx, dy = (x[j] - x[i]) * k, y[j] - y[i]
                d = np.hypot(dx, dy)
                if d < min_sep:
                    if d < 1e-6:
                        dx, dy, d = 0.01, 0.01, 0.0141
                    push = (min_sep - d) / 2
                    ux, uy = dx / d, dy / d
                    wi, wj = w[j] / (w[i] + w[j]), w[i] / (w[i] + w[j])
                    x[i] -= ux * push * wi / k
                    y[i] -= uy * push * wi
                    x[j] += ux * push * wj / k
                    y[j] += uy * push * wj
                    moved = True
        if not moved:
            break
    out = nodes.copy()
    out["lon"], out["lat"] = x.round(3), y.round(3)
    return out


def build_nodes(event: str, bas: list[str], plants: pd.DataFrame, ref: pd.DataFrame) -> pd.DataFrame:
    names = ref.set_index("BA Code")
    rows = []
    for ba in bas:
        if ba in FOREIGN_ANCHORS:
            name, lon, lat = FOREIGN_ANCHORS[ba]
            rows.append({"ba": ba, "name": name, "region": "Canada" if lat > 43 else "Mexico", "kind": "foreign", "lon": lon, "lat": lat, "cap_mw": 0.0, "placed_by": "load centre"})
            continue
        sel = plants[plants.ba == ba]
        placed_by = "plants"
        if sel.empty and ba in PLACEMENT_ALIASES:
            alias = PLACEMENT_ALIASES[ba]
            sel = plants[plants.ba.isin(alias["ba"])] if "ba" in alias else plants[plants.utility.str.contains(alias["utility"], case=False, na=False)]
            placed_by = "alias"
        if sel.empty:
            log(f"  [{event}] no plants to place {ba}; skipped")
            continue
        wts = sel.mw.to_numpy()
        info = names.loc[ba] if ba in names.index else None
        rows.append(
            {
                "ba": ba,
                "name": (info["BA Name"] if info is not None else ba),
                "region": (info["Region/Country Name"] if info is not None else ""),
                "kind": "gen_only" if info is not None and info["Generation Only BA"] == "Yes" else "us",
                "lon": float(np.average(sel.lon, weights=wts)),
                "lat": float(np.average(sel.lat, weights=wts)),
                "cap_mw": float(sel.mw.sum()) if placed_by == "plants" else 0.0,
                "placed_by": placed_by,
            }
        )
    nodes = spread(pd.DataFrame(rows))
    nodes.insert(0, "event", event)
    return nodes


# ── Wind projects + outlines ───────────────────────────────────────────────────
def build_wind_projects() -> pd.DataFrame:
    with zipfile.ZipFile(RAW / "uswtdbCSV.zip") as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        t = pd.read_csv(io.BytesIO(z.read(name)), low_memory=False)
    (lo0, lo1), (la0, la1) = WIND_BOX["lon"], WIND_BOX["lat"]
    t = t[t.xlong.between(lo0, lo1) & t.ylat.between(la0, la1)]
    t = t[t.t_cap.notna() & (t.t_cap > 0)]
    key = t.p_name.fillna("Unnamed") + "|" + t.t_state.fillna("")
    proj = t.groupby(key).agg(
        name=("p_name", "first"),
        state=("t_state", "first"),
        lon=("xlong", "mean"),
        lat=("ylat", "mean"),
        mw=("t_cap", lambda s: s.sum() / 1000.0),
        year=("p_year", "min"),
        turbines=("case_id", "size"),
        model=("t_model", lambda s: s.mode().iat[0] if s.notna().any() else ""),
        manufacturer=("t_manu", lambda s: s.mode().iat[0] if s.notna().any() else ""),
        hub_height=("t_hh", "median"),
    )
    proj = proj.reset_index(drop=True)
    proj["lon"], proj["lat"], proj["mw"] = proj.lon.round(4), proj.lat.round(4), proj.mw.round(1)
    proj["year"] = proj.year.fillna(0).astype(int)
    return proj.sort_values("mw", ascending=False)


def _rings(geom: dict) -> list[list[list[float]]]:
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    return [[[round(x, 3), round(y, 3)] for x, y in poly[0]] for poly in polys]


def build_outlines() -> dict:
    (lo0, lo1), (la0, la1) = WIND_BOX["lon"], WIND_BOX["lat"]

    def touches(ring):
        xs = [p[0] for p in ring]
        ys = [p[1] for p in ring]
        return max(xs) >= lo0 - 3 and min(xs) <= lo1 + 3 and max(ys) >= la0 - 3 and min(ys) <= la1 + 3

    states = json.loads((RAW / "us-states.json").read_text())
    out = {"states": [], "mexico": []}
    for f in states["features"]:
        for ring in _rings(f["geometry"]):
            if touches(ring):
                out["states"].append({"name": f["properties"]["name"], "ring": ring})
    countries = json.loads((RAW / "ne_50m_admin_0_countries.geojson").read_text())
    for f in countries["features"]:
        if f["properties"].get("ADM0_A3") == "MEX":
            out["mexico"] = [r for r in _rings(f["geometry"]) if touches(r)]
    return out


# ── Main ───────────────────────────────────────────────────────────────────────
def main() -> None:
    ref = pd.read_excel(RAW / "EIA930_Reference_Tables.xlsx", sheet_name="BAs")
    gens = load_generators()

    events: dict[str, dict] = {k: dict(v) for k, v in FIXED_EVENTS.items()}
    log("Picking the 2026 peak-demand week…")
    bal_2026 = pd.concat([load_balance(y, h) for y, h in PEAK_YEAR_HALVES], ignore_index=True)
    events["peak-2026"] = {**pick_peak_event(bal_2026, ref), "halves": PEAK_YEAR_HALVES}

    ba_frames, link_frames, node_frames, plant_frames = [], [], [], []
    for key, ev in events.items():
        log(f"Event {key}: {ev['start']} → {ev['end']}")
        hours = local_window(ev["start"], ev["end"])
        if key == "peak-2026":
            bal = bal_2026
        else:
            bal = pd.concat([load_balance(y, h) for y, h in ev["halves"]], ignore_index=True)
        b = bal[bal.ts.isin(hours)].copy()
        # Drop BAs with no demand and no generation in the window (retired / not yet active).
        active = b.groupby("ba")[["demand", "netgen"]].apply(lambda d: d.notna().any().any())
        b = b[b.ba.isin(active[active].index)]
        b.insert(0, "event", key)
        ba_frames.append(b)

        links = pd.concat([load_links(y, h, hours) for y, h in ev["halves"]], ignore_index=True)
        links.insert(0, "event", key)
        link_frames.append(links)

        year = int(ev["start"][:4]) - 1  # EIA-860 status as of 31 Dec of the year before
        plants = plants_for(gens, year)
        ev["eia860_year"] = plants.attrs["eia860_year"]
        p = plants.copy()
        p.insert(0, "event", key)
        plant_frames.append(p[["event", "plant_id_eia", "name", "ba", "fuel", "mw", "lon", "lat", "state"]])

        bas = sorted(set(b.ba) | set(links.a) | set(links.b))
        node_frames.append(build_nodes(key, bas, plants, ref))

        ev["hours"] = [t.isoformat() for t in hours]
        n_missing = len(hours) - b.ts.nunique()
        log(f"  {len(hours)} h, {b.ba.nunique()} BAs, {links[['a','b']].drop_duplicates().shape[0]} links, "
            f"{len(plants):,} plants (EIA-860 {ev['eia860_year']}), missing hours: {n_missing}")

    ba_hourly = pd.concat(ba_frames, ignore_index=True)
    num = ["demand", "forecast", "netgen", "interchange", *FUELS]
    ba_hourly[num] = ba_hourly[num].round(0).astype("Int64")
    ba_hourly["ts"] = ba_hourly.ts.dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    ba_hourly.to_csv(DATA / "ba_hourly.csv.gz", index=False)

    links = pd.concat(link_frames, ignore_index=True)
    links["mw"] = links.mw.round(0).astype(int)
    links["ts"] = links.ts.dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    links.to_csv(DATA / "links_hourly.csv.gz", index=False)

    pd.concat(node_frames, ignore_index=True).to_csv(DATA / "nodes.csv", index=False)
    plants = pd.concat(plant_frames, ignore_index=True)
    plants["mw"] = plants.mw.round(1)
    plants.to_csv(DATA / "plants.csv.gz", index=False)

    proj = build_wind_projects()
    proj.to_csv(DATA / "wind_projects.csv", index=False)
    log(f"Wind projects in box: {len(proj):,} ({proj.mw.sum() / 1000:,.1f} GW)")

    (DATA / "outlines.json").write_text(json.dumps(build_outlines(), separators=(",", ":")))

    for ev in events.values():
        ev.pop("halves", None)
    meta = {
        "wind_box": WIND_BOX,
        "retrieved": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d"),
        "eia930_last_hour": bal_2026.ts.max().isoformat(),
        "events": events,
    }
    (DATA / "events.json").write_text(json.dumps(meta, indent=1))
    for f in sorted(DATA.iterdir()):
        log(f"  {f.name:24s} {f.stat().st_size / 1e6:6.2f} MB")


if __name__ == "__main__":
    main()
