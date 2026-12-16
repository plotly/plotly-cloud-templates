"""
Load one day of AIS position reports and answer the app's questions about them.

Every report is kept in memory as plain numpy columns sorted by time, so a time
window is a contiguous slice found by binary search. The map is drawn by Datashader:
it bins the reports in view into an image on the server, so all ~10 million can be
shown at once whatever the zoom.
"""

import time
from dataclasses import dataclass
from pathlib import Path

import datashader as ds
import datashader.transfer_functions as tf
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

DATA = Path(__file__).resolve().parent / "data"
EARTH_RADIUS = 6378137.0
DAY_SECONDS = 24 * 3600
MOVING_KN = 1.0  # slower than this counts as moored or at anchor


def to_mercator(lon, lat):
    x = np.radians(lon) * EARTH_RADIUS
    y = EARTH_RADIUS * np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))
    return x, y


def to_lonlat(x, y):
    lon = np.degrees(x / EARTH_RADIUS)
    lat = np.degrees(2 * np.arctan(np.exp(y / EARTH_RADIUS)) - np.pi / 2)
    return lon, lat


# ---------- Load ----------

_vessels = pq.read_table(DATA / "vessels.parquet")
GROUPS = _vessels.schema.metadata[b"groups"].decode().split(",")
DAY = pd.Timestamp(_vessels.schema.metadata[b"day"].decode())
VESSELS = _vessels.to_pandas().set_index("vid")
VGROUP = VESSELS["group"].to_numpy().astype("uint8")
N_VESSELS = len(VESSELS)
ALL_GROUPS = tuple(range(len(GROUPS)))

def _load_pings(chunk=1_000_000):
    """Read the reports into float32/int32 columns sorted by time.

    Columns are read and reordered one at a time, and converted to Web Mercator in
    chunks, so loading peaks at a few hundred MB above the final ~210 MB."""
    # Arrow's own allocator keeps freed buffers for reuse; the system one hands them
    # back, so the temporary columns don't stay in the app's memory footprint
    pa.set_memory_pool(pa.system_memory_pool())
    pf = pq.ParquetFile(DATA / "pings.parquet")

    def column(name):
        return pf.read(columns=[name]).column(0).to_numpy()

    t = column("t")
    order = np.argsort(t, kind="stable")
    t = t[order]
    vid = column("vid")[order]
    sog = column("sog")[order].astype("float32")
    sog /= 10
    lon = column("lon")[order]
    lat = column("lat")[order]
    del order
    x = np.empty(len(t), dtype="float32")
    y = np.empty(len(t), dtype="float32")
    for i in range(0, len(t), chunk):
        s = slice(i, i + chunk)
        x[s], y[s] = to_mercator(lon[s] / 1e5, lat[s] / 1e5)
    return t, vid, sog, x, y


# Join a vessel's consecutive reports into a track only across gaps a ship could
# plausibly cover: at most MAX_GAP_S apart and no faster than MAX_JUMP_KN
MAX_GAP_S = 30 * 60
MAX_JUMP_KN = 60


def _next_report(t, vid, x, y):
    """For each report, the index of the same vessel's next report, or -1 when the
    track should break there (end of day, long gap, or an impossible jump). Also
    returns the reports' order by vessel, then time."""
    by_vessel = np.argsort(vid, kind="stable").astype("int32")  # t is already sorted, so this is (vid, t)
    a, b = by_vessel[:-1], by_vessel[1:]
    dt = (t[b] - t[a]).astype("float32")
    # Mercator metres shrink by cos(latitude) on the ground
    scale = np.cos(2 * np.arctan(np.exp(y[a] / EARTH_RADIUS)) - np.pi / 2)
    metres = np.hypot(x[b] - x[a], y[b] - y[a]) * scale
    ok = (vid[a] == vid[b]) & (dt <= MAX_GAP_S) & (metres <= MAX_JUMP_KN * 0.5144 * dt + 500)
    nxt = np.full(len(t), -1, dtype="int32")
    nxt[a[ok]] = b[ok]
    return nxt, by_vessel


T, VID, _sog, _x, _y = _load_pings()
NEXT, BY_VESSEL = _next_report(T, VID, _x, _y)
# Datashader aggregates a DataFrame. copy=False keeps one copy of each column, which
# the other modules read back as plain arrays.
DF = pd.DataFrame(
    {"x": _x, "y": _y, "sog": _sog, "group": pd.Categorical.from_codes(VGROUP[VID], categories=GROUPS)},
    copy=False,
)
del _x, _y, _sog
X = DF["x"].to_numpy()
Y = DF["y"].to_numpy()
SOG = DF["sog"].to_numpy()
G = DF["group"].cat.codes.to_numpy()
N_PINGS = len(DF)


# ---------- Queries ----------

@dataclass(frozen=True)
class Query:
    """What is on screen: map bounds in Web Mercator metres, a time window in seconds
    after midnight UTC, the vessel types (indexes into GROUPS) and a speed range in knots."""
    bounds: tuple  # (x0, y0, x1, y1)
    t0: int = 0
    t1: int = DAY_SECONDS
    groups: tuple = ALL_GROUPS
    smin: float = 0.0
    smax: float = 50.0

    @property
    def filtered(self):
        return self.groups != ALL_GROUPS or self.smin > 0 or self.smax < 50

    def time_slice(self):
        return slice(int(np.searchsorted(T, self.t0)), int(np.searchsorted(T, self.t1)))


def _filter_mask(q, s):
    """Boolean mask over T[s] for the type and speed filters, or None if there are none."""
    mask = None
    if q.groups != ALL_GROUPS:
        mask = np.isin(G[s], q.groups)
    if q.smin > 0 or q.smax < 50:
        speed = (SOG[s] >= q.smin) & (SOG[s] <= q.smax)
        mask = speed if mask is None else mask & speed
    return mask


def selected_rows(q):
    """Indexes of every report in view that passes the filters."""
    s = q.time_slice()
    x0, y0, x1, y1 = q.bounds
    xs, ys = X[s], Y[s]
    mask = (xs >= x0) & (xs <= x1) & (ys >= y0) & (ys <= y1)
    extra = _filter_mask(q, s)
    if extra is not None:
        mask &= extra
    return np.flatnonzero(mask) + s.start


def stats(rows):
    present = np.bincount(VID[rows], minlength=N_VESSELS) > 0
    moving = rows[SOG[rows] >= MOVING_KN]
    underway = np.bincount(VID[moving], minlength=N_VESSELS) > 0
    n_vessels = int(present.sum())
    return {
        "pings": len(rows),
        "vessels": n_vessels,
        "underway": int(underway.sum()),
        "mean_speed": float(SOG[moving].mean()) if len(moving) else None,
        "by_group": np.bincount(VGROUP[present], minlength=len(GROUPS)),
    }


def latest_positions(rows):
    """The last report of each vessel among rows (rows are sorted by time)."""
    rev = rows[::-1]
    _, first = np.unique(VID[rev], return_index=True)
    return rev[first]


def track_lines(rows, max_points):
    """Every vessel's track through rows (report indexes), for Plotly to draw.

    Returns {group index: (lon, lat)}, each a single array with NaN between tracks,
    which Plotly draws as gaps. Tracks are thinned to keep every k-th report (plus
    each track's last) so the total stays near max_points: that is what the browser
    has to receive and draw."""
    keep = np.zeros(N_PINGS, dtype=bool)
    keep[rows] = True
    sel = BY_VESSEL[keep[BY_VESSEL]]
    n = len(sel)
    if n == 0:
        return {}
    brk = NEXT[sel[:-1]] != sel[1:]
    starts = np.concatenate([[True], brk])
    ends = np.concatenate([brk, [True]])
    step = max(1, int(np.ceil(n / max_points)))
    run = np.cumsum(starts) - 1
    pos = np.arange(n) - np.flatnonzero(starts)[run]
    thin = (pos % step == 0) | ends
    sel, starts = sel[thin], starts[thin]
    lon, lat = to_lonlat(X[sel].astype("float64"), Y[sel].astype("float64"))
    groups = G[sel]
    out = {}
    for g in np.unique(groups):
        m = groups == g
        glon, glat, gstart = lon[m], lat[m], starts[m]
        # A NaN before every track but the first
        at = np.flatnonzero(gstart)[1:]
        out[int(g)] = (np.insert(glon, at, np.nan).round(5), np.insert(glat, at, np.nan).round(5))
    return out


def vessel_track(vid):
    rows = np.flatnonzero(VID == vid)
    lon, lat = to_lonlat(X[rows].astype("float64"), Y[rows].astype("float64"))
    return rows, lon, lat


def track_km(lon, lat):
    if len(lon) < 2:
        return 0.0
    la, lo = np.radians(lat), np.radians(lon)
    a = np.sin(np.diff(la) / 2) ** 2 + np.cos(la[:-1]) * np.cos(la[1:]) * np.sin(np.diff(lo) / 2) ** 2
    return float(6371.0 * 2 * np.arcsin(np.sqrt(a)).sum())


# ---------- Datashader ----------

def _tracks(q, s, mask):
    """Every vessel's track through the reports in the time slice that pass the
    filters and sit in (or just outside) the view, as one long polyline: the
    reports in vessel-then-time order, with a NaN row wherever a track breaks.

    Drawing it as one line, rather than as separate report-to-report segments,
    draws each report's pixel once. Separate segments both draw the pixel where
    they meet, which counts every report twice and shows as dots along the tracks.

    Returns (DataFrame with x, y, sog, group; number of reports)."""
    x0, y0, x1, y1 = q.bounds
    pad_x, pad_y = (x1 - x0) * 0.25, (y1 - y0) * 0.25
    xs, ys = X[s], Y[s]
    local = (xs >= x0 - pad_x) & (xs <= x1 + pad_x) & (ys >= y0 - pad_y) & (ys <= y1 + pad_y)
    if mask is not None:
        local &= mask
    keep = np.zeros(N_PINGS, dtype=bool)
    keep[s] = local
    sel = BY_VESSEL[keep[BY_VESSEL]]
    n = len(sel)
    if n == 0:
        return pd.DataFrame({"x": [], "y": [], "sog": [], "group": pd.Categorical([], categories=GROUPS)}), 0
    # A break wherever the next selected report isn't the one the track joins to
    breaks = NEXT[sel[:-1]] != sel[1:]
    pos = np.arange(n) + np.concatenate([[0], np.cumsum(breaks)])
    size = n + int(breaks.sum())
    x = np.full(size, np.nan, dtype="float32")
    y = np.full(size, np.nan, dtype="float32")
    sog = np.zeros(size, dtype="float32")
    group = np.zeros(size, dtype="int8")  # break rows have no position, so any group will do
    x[pos], y[pos], sog[pos], group[pos] = X[sel], Y[sel], SOG[sel], G[sel]
    return pd.DataFrame({"x": x, "y": y, "sog": sog,
                         "group": pd.Categorical.from_codes(group, categories=GROUPS)}), n


def render(q, color_by, palettes, width=1200):
    """Bin every report in q.bounds into an image, as tracks: each vessel's reports
    joined into a line, at every zoom.

    color_by is "traffic" (how many reports fell in each pixel), "type" or "speed";
    palettes holds the colours for each: {"type": {group: colour}, "speed": [...],
    "traffic": [...]}.

    Returns (PIL image, reports drawn, seconds taken)."""
    started = time.perf_counter()
    x0, y0, x1, y1 = q.bounds
    height = int(np.clip(width * (y1 - y0) / (x1 - x0), 150, 1600))
    s = q.time_slice()
    mask = _filter_mask(q, s)
    canvas = ds.Canvas(plot_width=width, plot_height=height, x_range=(x0, x1), y_range=(y0, y1))
    agg_fn = {"type": ds.count_cat("group"), "speed": ds.mean("sog")}.get(color_by, ds.count())
    tracks, n = _tracks(q, s, mask)
    agg = canvas.line(tracks, "x", "y", agg=agg_fn)
    if color_by == "type":
        img = tf.shade(agg, color_key=palettes["type"], how="eq_hist", min_alpha=90)
    elif color_by == "speed":
        img = tf.shade(agg, cmap=palettes["speed"], how="linear", span=[0, 25])
    else:
        # Histogram equalisation spreads the colours over the whole range of counts,
        # so quiet waterways glow dim red and the busiest lanes amber
        # alpha < 255 lets a little of the basemap through even the busiest lanes
        img = tf.shade(agg, cmap=palettes["traffic"], how="eq_hist", min_alpha=40, alpha=200)
    # Thicken lone pixels so a single vessel's track stays visible when zoomed out
    img = tf.dynspread(img, threshold=0.5, max_px=1)
    return img.to_pil(), n, time.perf_counter() - started


# Compile Datashader's numba kernels now, not on the first visitor's request
_warm = {"type": dict(zip(GROUPS, ["#ffffff"] * len(GROUPS))), "speed": ["#000000", "#ffffff"],
         "traffic": ["#000000", "#ffffff"]}
for _bounds in [(*to_mercator(-130, 20), *to_mercator(-60, 50)), (*to_mercator(-74.2, 40.4), *to_mercator(-73.8, 40.8))]:
    for _color_by in _warm:
        render(Query(bounds=_bounds), _color_by, _warm, width=200)
