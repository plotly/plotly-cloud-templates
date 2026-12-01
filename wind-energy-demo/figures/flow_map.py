"""Grid Flows map — Plotly MapLibre traces (go.Scattermap), one pure `map_state()`
that feeds both the first figure and every hourly Patch (pattern from the wildfire app).

Trace order is fixed so callbacks can Patch by index (see IDX). Moving flow particles
and the pulsing stress rings are drawn by assets/js/flow-particles.js on their own
MapLibre layer, from `layout.meta` (arc geometry + this hour's MW per link), so the
60 fps motion never round-trips through Dash.

MapLibre gotcha (from the wildfire app): a Scattermap with per-point sizes *and*
per-point colours doesn't render, so colour classes are separate traces with a
scalar colour and per-point sizes.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

import data_store as ds
from theme import CHARCOAL, FONT, FUEL_COLORS, FUEL_SHORT, FUELS, MAP_STYLE, NET_CLASSES, PEACH, PRUSSIAN, SLATE

LINK_BINS = [(0, 300, 1.2, 0.35), (300, 1000, 2.0, 0.45), (1000, 3000, 3.2, 0.55), (3000, float("inf"), 5.0, 0.65)]  # |MW| lo, hi, width, opacity
LINK_LABELS = ["< 300 MW", "300–1,000 MW", "1–3 GW", "> 3 GW"]

_names = (
    [f"plants-{f}" for f in FUELS]
    + [f"links-{k}" for k in range(len(LINK_BINS))]
    + ["link-hover", "node-ghost", "node-foreign", "node-selected"]
    + [f"node-{k}" for k in range(len(NET_CLASSES))]
    + ["node-labels"]
)
IDX = {name: i for i, name in enumerate(_names)}
NODE_SIZE_MIN, NODE_SIZE_MAX = 7.0, 44.0


def _size(mw: np.ndarray | float, ref: float) -> np.ndarray:
    frac = np.sqrt(np.clip(np.nan_to_num(np.asarray(mw, dtype=float)), 0, None) / ref)
    return np.round(NODE_SIZE_MIN + (NODE_SIZE_MAX - NODE_SIZE_MIN) * np.clip(frac, 0, 1), 1)


def _size_ref(event: str) -> float:
    return float(ds.ba_peaks(event).max())


def _net_class(share: float) -> int:
    for k, (_, hi, _) in enumerate(NET_CLASSES):
        if share < hi:
            return k
    return len(NET_CLASSES) - 1


def _top_fuel(row: pd.Series) -> str:
    vals = row[FUELS].astype(float)
    if vals.isna().all() or vals.max() <= 0:
        return "—"
    f = vals.idxmax()
    tot = vals.clip(lower=0).sum()
    return f"{FUEL_SHORT[f]} {vals[f] / tot:.0%}" if tot > 0 else FUEL_SHORT[f]


def node_table(event: str, i: int) -> pd.DataFrame:
    """Everything the map and panel need about each drawn node at hour i."""
    n = ds.nodes(event).copy()
    hour = ds.ba_hour(event, i)
    n = n.join(hour[["demand", "forecast", "interchange", "netgen", *FUELS]], how="left")
    n["peak"] = ds.ba_peaks(event).reindex(n.index).fillna(0)
    dem = n.demand.astype(float)
    ic = n.interchange.astype(float)
    share = np.where(dem > 0, -ic / dem, np.where(ic > 0, -1.0, 0.0))  # + = importing
    n["share"] = np.nan_to_num(share)
    n["net_class"] = [_net_class(s) for s in n.share]
    fc = n.forecast.astype(float)
    n["short_pct"] = np.where((fc > 0) & dem.notna(), (fc - dem) / fc, np.nan)
    n["stressed"] = (n.short_pct >= 0.05) & (n.kind == "us") & (fc >= 1000)
    return n


def _node_custom(n: pd.DataFrame) -> list[list]:
    out = []
    for _, r in n.iterrows():
        if r.kind == "foreign":
            out.append([r.ba, r["name"], "Neighboring system outside EIA-930", "", "", ""])
            continue
        dem = ds.fmt_mw(r.demand)
        fc = ds.fmt_mw(r.forecast)
        if pd.notna(r.short_pct) and abs(r.short_pct) >= 0.005:
            vs = f"{abs(r.short_pct):.0%} {'below' if r.short_pct > 0 else 'above'} forecast"
        else:
            vs = "on forecast"
        ic = r.interchange
        net = "—" if pd.isna(ic) else (f"Importing {abs(ic):,.0f} MW" if ic < 0 else f"Exporting {ic:,.0f} MW")
        out.append([r.ba, r["name"], f"Served {dem} against a forecast of {fc}", vs, net, _top_fuel(r)])
    return out


NODE_HOVER = (
    "<b>%{customdata[1]}</b> (%{customdata[0]})<br>"
    "%{customdata[2]}<br>%{customdata[3]}<br>%{customdata[4]}<br>"
    "Top fuel: %{customdata[5]}<extra></extra>"
)


def map_state(event: str, i: int, ba: str | None) -> dict:
    """Per-hour, data-dependent parts of the map keyed by trace index (+ 'meta')."""
    n = node_table(event, i)
    ref = _size_ref(event)
    pairs, mw = ds.link_matrix(event)
    flows = mw[i]
    arcs = ds.arcs(event)
    state: dict = {}

    # Links, binned by |MW|
    for k, (lo, hi, _, _) in enumerate(LINK_BINS):
        lon, lat = [], []
        for arc, f in zip(arcs, flows):
            if np.isnan(f) or not (lo <= abs(f) < hi):
                continue
            lon += arc["lon"] + [None]
            lat += arc["lat"] + [None]
        state[IDX[f"links-{k}"]] = {"lon": lon, "lat": lat}

    names = ds.nodes(event)["name"]
    hover_lon, hover_lat, hover_txt = [], [], []
    for arc, f in zip(arcs, flows):
        if np.isnan(f):
            continue
        src, dst = (arc["a"], arc["b"]) if f >= 0 else (arc["b"], arc["a"])
        hover_lon.append(arc["mid"][0])
        hover_lat.append(arc["mid"][1])
        hover_txt.append(f"<b>{abs(f):,.0f} MW</b><br>from {names[src]} ({src})<br>to {names[dst]} ({dst})")
    state[IDX["link-hover"]] = {"lon": hover_lon, "lat": hover_lat, "text": hover_txt}

    us = n[n.kind != "foreign"]
    state[IDX["node-ghost"]] = {"lon": us.lon.tolist(), "lat": us.lat.tolist(), "marker": {"size": (_size(us.peak, ref) + 3).tolist()}}
    for k in range(len(NET_CLASSES)):
        s = us[us.net_class == k]
        state[IDX[f"node-{k}"]] = {
            "lon": s.lon.tolist(),
            "lat": s.lat.tolist(),
            "marker": {"size": _size(s.demand.fillna(0), ref).tolist()},
            "customdata": _node_custom(s),
        }
    sel = n.loc[[ba]] if ba in n.index else n.iloc[:0]
    sel_size = _size(sel.peak if not sel.empty and sel.kind.iat[0] != "foreign" else [0], ref) + 14
    state[IDX["node-selected"]] = {"lon": sel.lon.tolist(), "lat": sel.lat.tolist(), "marker": {"size": sel_size.tolist()[: len(sel)]}}

    stressed = us[us.stressed]
    state["meta"] = {
        "event": event,
        "hour": int(i),
        "flows": [None if np.isnan(f) else round(float(f)) for f in flows],
        "stress": [[round(r.lon, 3), round(r.lat, 3), float(_size(r.demand, ref))] for _, r in stressed.iterrows()],
    }
    return state


def _arc_meta(event: str) -> list[list[list[float]]]:
    return [[a["lon"], a["lat"], a["cum"]] for a in ds.arcs(event)]


def build_flow_map(event: str, i: int, ba: str | None) -> go.Figure:
    st = map_state(event, i, ba)
    ref = _size_ref(event)
    traces: list = []

    plants = ds.plants(event)
    for f in FUELS:
        p = plants[plants.fuel == f]
        traces.append(
            go.Scattermap(
                name=FUEL_SHORT[f],
                uid=f"plants-{f}",
                lon=p.lon,
                lat=p.lat,
                mode="markers",
                marker=dict(size=np.clip(1.8 + np.sqrt(p.mw) / 6.5, 1.8, 8).round(1), color=FUEL_COLORS[f], opacity=0.38),
                customdata=np.column_stack([p["name"], p.mw.round(0), p.ba.fillna("—"), p.state.fillna("")]),
                hovertemplate="<b>%{customdata[0]}</b>, %{customdata[3]}<br>" + FUEL_SHORT[f] + ", %{customdata[1]:,.0f} MW<br>Grid operator: %{customdata[2]}<extra>EIA-860 plant</extra>",
            )
        )
    for k, (_, _, width, opacity) in enumerate(LINK_BINS):
        traces.append(
            go.Scattermap(
                uid=f"links-{k}",
                mode="lines",
                line=dict(width=width, color=CHARCOAL[6]),
                opacity=opacity,
                hoverinfo="skip",
                **st[IDX[f"links-{k}"]],
            )
        )
    traces.append(
        go.Scattermap(
            uid="link-hover",
            mode="markers",
            marker=dict(size=14, color=CHARCOAL[6], opacity=0.01),
            hovertemplate="%{text}<extra>Interchange</extra>",
            **st[IDX["link-hover"]],
        )
    )
    traces.append(
        go.Scattermap(uid="node-ghost", mode="markers", marker=dict(color=SLATE[4], opacity=0.28, **st[IDX["node-ghost"]]["marker"]), hoverinfo="skip",
                      lon=st[IDX["node-ghost"]]["lon"], lat=st[IDX["node-ghost"]]["lat"])
    )
    foreign = ds.nodes(event)
    foreign = foreign[foreign.kind == "foreign"]
    traces.append(
        go.Scattermap(
            uid="node-foreign",
            mode="markers",
            lon=foreign.lon,
            lat=foreign.lat,
            marker=dict(size=9, color=SLATE[3], opacity=0.9),
            customdata=np.column_stack([foreign.ba, foreign["name"]]),
            hovertemplate="<b>%{customdata[1]}</b><br>Neighboring system outside EIA-930, so only its flows are shown<extra></extra>",
        )
    )
    s = st[IDX["node-selected"]]
    traces.append(go.Scattermap(uid="node-selected", mode="markers", lon=s["lon"], lat=s["lat"], marker=dict(size=s["marker"]["size"], color=PEACH[3], opacity=0.85), hoverinfo="skip"))
    for k, (label, _, color) in enumerate(NET_CLASSES):
        s = st[IDX[f"node-{k}"]]
        traces.append(
            go.Scattermap(
                uid=f"node-{k}",
                name=label,
                mode="markers",
                lon=s["lon"],
                lat=s["lat"],
                marker=dict(size=s["marker"]["size"], color=color, opacity=0.95),
                customdata=s["customdata"],
                hovertemplate=NODE_HOVER,
            )
        )
    n = ds.nodes(event)
    big = n[(ds.ba_peaks(event).reindex(n.index).fillna(0) >= 9000)]
    traces.append(
        go.Scattermap(
            uid="node-labels",
            mode="text",
            lon=big.lon,
            lat=big.lat,
            text=big.ba,
            textfont=dict(size=11, color=PRUSSIAN, family="Open Sans Bold"),
            textposition="middle center",
            hoverinfo="skip",
        )
    )

    fig = go.Figure(traces)
    fig.update_layout(
        template="griddesk",
        map=dict(style=MAP_STYLE, center=dict(lat=36.8, lon=-84.2), zoom=3.72, pitch=26, bearing=-3),
        margin=dict(l=0, r=0, t=0, b=0),
        showlegend=False,
        hovermode="closest",
        uirevision="flow-map",
        hoverlabel=dict(bgcolor="#ffffff", bordercolor=CHARCOAL[6], font=dict(family=FONT, size=12, color=PRUSSIAN)),
        meta={**st["meta"], "arcs": _arc_meta(event), "accent": PEACH[5], "ref": ref},
    )
    return fig


def apply_map_state(patch, state: dict) -> None:
    """Write a map_state() result into a dash.Patch (plants and arcs are never resent)."""
    for key, value in state.items():
        if key == "meta":
            for mk, mv in value.items():
                patch["layout"]["meta"][mk] = mv
            continue
        for prop, v in value.items():
            if prop == "marker":
                for mk, mv in v.items():
                    patch["data"][key]["marker"][mk] = mv
            else:
                patch["data"][key][prop] = v
