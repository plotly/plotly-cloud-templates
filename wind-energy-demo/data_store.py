"""Read-only access to the snapshot in data/ (built by scripts/). Everything is cached:
the files are small and never change while the app runs.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from theme import FUELS

DATA = Path(__file__).parent / "data"
LOCAL_TZ = "America/Chicago"
OTHER_FUELS_IN_930 = ["other"]  # EIA-930 'other' + geothermal + unknown (oil is folded in below)


@lru_cache(maxsize=1)
def meta() -> dict:
    return json.loads((DATA / "events.json").read_text())


def events() -> dict[str, dict]:
    return meta()["events"]


EVENT_ORDER = ["uri-2021", "elliott-2022", "peak-2026"]


@lru_cache(maxsize=8)
def hours(event: str) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(pd.to_datetime(events()[event]["hours"], utc=True))


def local(ts: pd.Timestamp) -> pd.Timestamp:
    return ts.tz_convert(LOCAL_TZ)


def hour_label(event: str, i: int) -> str:
    t = local(hours(event)[i])
    return f"{t:%a %-d %b %Y}, {t:%H:%M} CT"


# ── EIA-930 per BA ──────────────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def ba_hourly() -> pd.DataFrame:
    df = pd.read_csv(DATA / "ba_hourly.csv.gz")
    df["ts"] = pd.to_datetime(df.ts, utc=True)
    df["other"] = df[["other", "oil"]].sum(axis=1, min_count=1)  # 8-fuel palette: oil folds into Other
    df = df.drop(columns=["oil"])
    return df


@lru_cache(maxsize=8)
def ba_event(event: str) -> pd.DataFrame:
    """Hourly frame for one event, indexed (ba, hour index)."""
    df = ba_hourly()
    df = df[df.event == event].copy()
    idx = {t: i for i, t in enumerate(hours(event))}
    df["i"] = df.ts.map(idx)
    return df.set_index(["ba", "i"]).sort_index()


@lru_cache(maxsize=8)
def ba_peaks(event: str) -> pd.Series:
    return ba_event(event).groupby(level="ba").demand.max().fillna(0)


def ba_hour(event: str, i: int) -> pd.DataFrame:
    df = ba_event(event)
    return df.xs(i, level="i")


# ── Interchange links ──────────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def links_hourly() -> pd.DataFrame:
    df = pd.read_csv(DATA / "links_hourly.csv.gz")
    df["ts"] = pd.to_datetime(df.ts, utc=True)
    return df


@lru_cache(maxsize=8)
def link_matrix(event: str) -> tuple[list[tuple[str, str]], np.ndarray]:
    """(pairs, mw[hour, pair]) for links whose two ends are both drawn on the map."""
    df = links_hourly()
    df = df[df.event == event]
    drawn = set(nodes(event).ba)
    df = df[df.a.isin(drawn) & df.b.isin(drawn)]
    wide = df.pivot_table(index="ts", columns=["a", "b"], values="mw", aggfunc="mean").reindex(hours(event))
    # keep links that carry something during the event
    wide = wide.loc[:, wide.abs().max() >= 5]
    pairs = [tuple(c) for c in wide.columns]
    return pairs, wide.to_numpy(dtype=float)


# ── Nodes, arcs, plants ────────────────────────────────────────────────────────
@lru_cache(maxsize=8)
def nodes(event: str) -> pd.DataFrame:
    df = pd.read_csv(DATA / "nodes.csv")
    return df[df.event == event].set_index("ba", drop=False)


@lru_cache(maxsize=8)
def arcs(event: str) -> list[dict]:
    """A gently curved polyline for each link, from node a to node b (18 points)."""
    n = nodes(event)
    pairs, _ = link_matrix(event)
    k = np.cos(np.radians(38))
    t = np.linspace(0, 1, 18)
    out = []
    for a, b in pairs:
        x0, y0 = n.loc[a, "lon"], n.loc[a, "lat"]
        x1, y1 = n.loc[b, "lon"], n.loc[b, "lat"]
        dx, dy = (x1 - x0) * k, y1 - y0
        d = float(np.hypot(dx, dy)) or 1e-6
        bend = 0.18 * d  # control point offset, perpendicular to the chord (always to the same side)
        cx = (x0 + x1) / 2 + (-dy / d) * bend / k
        cy = (y0 + y1) / 2 + (dx / d) * bend
        lon = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t**2 * x1
        lat = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t**2 * y1
        seg = np.hypot(np.diff(lon) * k, np.diff(lat))
        cum = np.concatenate([[0], np.cumsum(seg)])
        out.append(
            {
                "a": a,
                "b": b,
                "lon": lon.round(3).tolist(),
                "lat": lat.round(3).tolist(),
                "cum": (cum / cum[-1]).round(4).tolist(),
                "mid": (float(lon[9]), float(lat[9])),
                "length": float(cum[-1]),
            }
        )
    return out


@lru_cache(maxsize=8)
def plants(event: str) -> pd.DataFrame:
    df = pd.read_csv(DATA / "plants.csv.gz")
    df = df[df.event == event].copy()
    df["fuel"] = df.fuel.replace({"oil": "other"})
    return df


# ── Wind ───────────────────────────────────────────────────────────────────────
@lru_cache(maxsize=8)
def era5(event: str) -> dict[str, np.ndarray]:
    d = np.load(DATA / f"era5_{event}.npz")
    return {k: d[k] for k in ("lon", "lat", "speed", "direction")}


@lru_cache(maxsize=1)
def wind_projects_all() -> pd.DataFrame:
    return pd.read_csv(DATA / "wind_projects.csv")


@lru_cache(maxsize=8)
def wind_projects(event: str) -> pd.DataFrame:
    """Projects online by the event year (USWTDB project year; unknown years kept)."""
    year = int(events()[event]["start"][:4])
    p = wind_projects_all()
    p = p[(p.year <= year) | (p.year == 0)].copy()
    # nearest ERA5 grid cell (1° grid)
    g = era5(event)
    lon0, lat0 = g["lon"].min(), g["lat"].min()
    nlon = len(np.unique(g["lon"]))
    ci = np.clip(np.rint(p.lon - lon0).astype(int), 0, nlon - 1)
    cj = np.clip(np.rint(p.lat - lat0).astype(int), 0, len(np.unique(g["lat"])) - 1)
    p["cell"] = cj * nlon + ci
    return p


WIND_BELT_BAS = ["ERCO", "SWPP", "MISO"]


@lru_cache(maxsize=8)
def wind_series(event: str) -> pd.DataFrame:
    """Per hour: belt wind output (EIA-930) and capacity-weighted ERA5 100 m speed at projects."""
    df = ba_event(event).reset_index()
    belt = df[df.ba.isin(WIND_BELT_BAS)].groupby("i").wind.sum(min_count=1)
    p = wind_projects(event)
    sp = era5(event)["speed"][:, p.cell.to_numpy()]
    w = p.mw.to_numpy()
    cw = (sp * w).sum(axis=1) / w.sum()
    in_band = ((sp >= 3) & (sp <= 25)) @ w / w.sum()
    out = pd.DataFrame({"ts": hours(event), "wind_mw": belt.reindex(range(len(hours(event)))).to_numpy(), "speed": cw, "in_band": in_band})
    return out


@lru_cache(maxsize=1)
def outlines() -> dict:
    return json.loads((DATA / "outlines.json").read_text())


# ── Featured hour (where each event opens) ────────────────────────────────────
@lru_cache(maxsize=8)
def featured_hour(event: str) -> int:
    """Uri opens on the hour with the largest Lower-48 demand shortfall versus the
    day-ahead forecast (ERCOT's rolling outages). Elliott and the 2026 week open on
    their Lower-48 peak-demand hour (a summed shortfall would pick Christmas-day
    over-forecasting for Elliott, which isn't the story)."""
    df = ba_event(event).reset_index()
    if event == "uri-2021":
        gap = (df.forecast - df.demand).clip(lower=0)
        return int(gap.groupby(df.i).sum().idxmax())
    return int(df.groupby("i").demand.sum().idxmax())


def fmt_mw(v: float | None) -> str:
    if v is None or pd.isna(v):
        return "—"
    return f"{v:,.0f} MW"


def fmt_gw(v: float | None) -> str:
    if v is None or pd.isna(v):
        return "—"
    return f"{v / 1000:,.1f} GW"


__all__ = ["FUELS"]
