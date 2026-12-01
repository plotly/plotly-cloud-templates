"""Load and shape the CDC drug-poisoning mortality data.

Two sources, both from CDC / NCHS:
- data/estimated_rates.csv: modeled age-adjusted death rate per county, 1999-2015, in
  16 ranges. Complete for every county in the contiguous US (drives the map).
- data/age_adjusted_death_rate_no_quotes.csv: CDC WONDER reported deaths and rates,
  1999-2016. Counts under 10 are suppressed and rates from fewer than 20 deaths are
  flagged "Unreliable", so it has gaps.
"""

import pathlib

import pandas as pd

DATA = pathlib.Path(__file__).parent / "data"

BANDS = [
    "0-2", "2.1-4", "4.1-6", "6.1-8", "8.1-10", "10.1-12", "12.1-14", "14.1-16",
    "16.1-18", "18.1-20", "20.1-22", "22.1-24", "24.1-26", "26.1-28", "28.1-30", ">30",
]
BAND_INDEX = {b: i for i, b in enumerate(BANDS)}
HIGH_BAND = BAND_INDEX["20.1-22"]  # "20+ per 100k" threshold used in the KPIs

STATE_NAMES = {
    "AL": "Alabama", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida",
    "GA": "Georgia", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire",
    "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}


def _band_bounds(band):
    if band == ">30":
        return 30.0, 34.0  # open-ended top band, drawn to 34 for display
    lo, hi = band.split("-")
    return float(lo), float(hi)


# --- Modeled rates (map) ----------------------------------------------------
rates = pd.read_csv(DATA / "estimated_rates.csv", dtype={"fips": str})
rates["band"] = rates["rate_range"].map(BAND_INDEX)
rates["state"] = rates["county"].str[-2:]
rates[["low", "high"]] = rates["rate_range"].apply(lambda b: pd.Series(_band_bounds(b)))
rates["mid"] = (rates["low"] + rates["high"]) / 2

YEARS = sorted(rates["year"].unique().tolist())

# --- CDC WONDER reported deaths --------------------------------------------
reported = pd.read_csv(DATA / "age_adjusted_death_rate_no_quotes.csv", dtype={"County Code": str})
reported = pd.DataFrame({
    "fips": reported["County Code"].str.zfill(5),
    "year": reported["Year"],
    "deaths": pd.to_numeric(reported["Deaths"], errors="coerce"),
    "reported_rate": pd.to_numeric(reported["Age Adjusted Rate"], errors="coerce"),
})

rates = rates.merge(reported, on=["fips", "year"], how="left")

COUNTIES = (
    rates.drop_duplicates("fips")[["fips", "county", "state"]].sort_values(["state", "county"])
)
COUNTY_NAME = dict(zip(COUNTIES["fips"], COUNTIES["county"]))
STATES = sorted(s for s in COUNTIES["state"].unique() if s in STATE_NAMES)

# Map view per state, from county centroids
_centroids = pd.read_csv(DATA / "lat_lon_counties.csv", dtype={"FIPS ": str})
_centroids = pd.DataFrame({
    "state": _centroids["State"],
    "lat": _centroids["Latitude "].astype(float),
    "lon": _centroids["Longitude"].astype(float),
})

US_VIEW = dict(center=dict(lat=38.3, lon=-96.3), zoom=3.35)


def state_view(state):
    if not state:
        return US_VIEW
    pts = _centroids[_centroids["state"] == state]
    if pts.empty:
        return US_VIEW
    import math

    lat_span = pts["lat"].max() - pts["lat"].min() + 1
    lon_span = pts["lon"].max() - pts["lon"].min() + 1
    zoom = math.log2(360 / max(lon_span, lat_span * 1.6)) - 0.6
    center = dict(lat=(pts["lat"].max() + pts["lat"].min()) / 2,
                  lon=(pts["lon"].max() + pts["lon"].min()) / 2)
    return dict(center=center, zoom=max(min(zoom, 7), 3))


def year_frame(year, state=None):
    df = rates[rates["year"] == year]
    if state:
        df = df[df["state"] == state]
    return df


def summary(year, state=None):
    """KPI numbers for one year (and optionally one state), compared to the first year."""
    cur, base = year_frame(year, state), year_frame(YEARS[0], state)
    n = len(cur)
    high = int((cur["band"] >= HIGH_BAND).sum())
    high_base = int((base["band"] >= HIGH_BAND).sum())
    weighted = (cur["mid"] * cur["population"]).sum() / cur["population"].sum()
    weighted_base = (base["mid"] * base["population"]).sum() / base["population"].sum()
    deaths = cur["deaths"].sum()
    deaths_base = base["deaths"].sum()
    return dict(
        counties=n,
        high=high,
        high_share=high / n if n else 0,
        high_delta=high - high_base,
        weighted=weighted,
        weighted_delta=weighted - weighted_base,
        deaths=deaths,
        deaths_change=(deaths / deaths_base - 1) if deaths_base else None,
    )


def top_counties(year, state=None, n=8):
    df = year_frame(year, state).sort_values(["band", "population"], ascending=False)
    return df["fips"].head(n).tolist()


def selection(fips_list):
    return rates[rates["fips"].isin(fips_list)].sort_values(["fips", "year"])


def band_shares(state=None):
    """Share of counties in each band, per year (for the national overview chart)."""
    df = rates if not state else rates[rates["state"] == state]
    counts = df.groupby(["year", "band"]).size().unstack(fill_value=0)
    counts = counts.reindex(columns=range(len(BANDS)), fill_value=0)
    return counts.div(counts.sum(axis=1), axis=0)


def table_rows(fips_list, year):
    df = rates[(rates["fips"].isin(fips_list)) & (rates["year"] == year)]
    first = rates[(rates["fips"].isin(fips_list)) & (rates["year"] == YEARS[0])]
    df = df.merge(first[["fips", "rate_range"]].rename(columns={"rate_range": "first_range"}),
                  on="fips", how="left")
    return df.sort_values(["band", "population"], ascending=False)
