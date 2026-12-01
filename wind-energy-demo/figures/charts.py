"""Cartesian figures: the BA fuel-mix chart (hoversort), the wind-belt time series
(clickanywhere) and the Wind Field quiver map (go.Quiver, plotly.js 4)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

import data_store as ds
from theme import (
    CHARCOAL,
    FONT,
    FUEL_COLORS,
    FUEL_SHORT,
    FUELS,
    PAPAYA,
    PEACH,
    PRUSSIAN,
    SLATE,
    SPEED_COLORSCALE,
    SPEED_MAX,
    TEXT_2,
)

CURSOR = dict(type="line", xref="x", yref="paper", y0=0, y1=1, line=dict(color=PEACH[5], width=2))


def local_x(event: str) -> list[str]:
    return [t.strftime("%Y-%m-%d %H:%M") for t in ds.hours(event).tz_convert(ds.LOCAL_TZ)]


# ── Fuel mix for one grid operator (hoversort) ────────────────────────────────
def mix_figure(event: str, ba: str, hoversort: str = "value descending", i: int = 0) -> go.Figure:
    x = local_x(event)
    n = len(x)
    try:
        df = ds.ba_event(event).xs(ba, level="ba").reindex(range(n))
    except KeyError:
        df = pd.DataFrame(index=range(n), columns=[*FUELS, "demand", "forecast"], dtype=float)
    peak = float(np.nanmax(df[FUELS].clip(lower=0).sum(axis=1))) if df[FUELS].notna().any().any() else 0.0
    fig = go.Figure()
    for f in FUELS:
        y = df[f].astype(float)
        if f == "storage":
            y = y.clip(lower=0)
        if y.isna().all() or np.nanmax(np.abs(y.to_numpy())) < max(5.0, 0.004 * peak):
            continue
        fig.add_scatter(
            x=x,
            y=(y / 1000).round(2),
            name=FUEL_SHORT[f],
            mode="lines",
            stackgroup="gen",
            line=dict(width=0.6, color="#ffffff"),
            fillcolor=FUEL_COLORS[f],
            hovertemplate="%{y:,.1f} GW",
        )
    charge = df["storage"].astype(float).clip(upper=0) if "storage" in df else pd.Series(dtype=float)
    if not charge.empty and charge.min() < -5:
        fig.add_scatter(
            x=x,
            y=(charge / 1000).round(2),
            name="Battery (charging)",
            mode="lines",
            stackgroup="charge",
            line=dict(width=0.6, color="#ffffff"),
            fillcolor="rgba(176, 79, 184, 0.45)",
            hovertemplate="%{y:,.1f} GW",
        )
    fig.add_scatter(x=x, y=(df.forecast.astype(float) / 1000).round(2), name="Forecast", mode="lines", line=dict(color=TEXT_2, width=1.5, dash="dot"), hoverinfo="skip")
    fig.add_scatter(x=x, y=(df.demand.astype(float) / 1000).round(2), name="Served", mode="lines", line=dict(color=PRUSSIAN, width=2), hoverinfo="skip")
    fig.update_layout(
        template="griddesk",
        height=330,
        margin=dict(l=38, r=8, t=8, b=8),
        hovermode="x unified",
        hoversort=hoversort,
        hoverlabel=dict(bgcolor="rgba(255,255,255,0.96)", bordercolor=CHARCOAL[6], font=dict(size=11, family=FONT)),
        # plotly.js 4.1.1: with stacked areas the unified label is built in *legend* order,
        # and when showlegend=False that falls back to the stack's reversed order, which
        # flips hoversort (ranked comes out smallest-first). A visible legend pinned to
        # traceorder="normal" keeps hoversort correct.
        showlegend=True,
        legend=dict(
            traceorder="normal", orientation="h", x=0, xanchor="left", y=-0.09, yanchor="top",
            font=dict(size=10.5), itemwidth=30, entrywidth=0.33, entrywidthmode="fraction", tracegroupgap=0,
        ),
        xaxis=dict(type="date", tickformat="%b %-d", hoverformat="%a %-d %b, %H:%M CT", showspikes=False, nticks=6),
        yaxis=dict(title=dict(text="GW", standoff=4, font=dict(size=11)), rangemode="tozero" if charge.empty or charge.min() >= -5 else "normal", nticks=5),
        shapes=[{**CURSOR, "x0": x[i], "x1": x[i]}],
        uirevision=f"mix-{event}-{ba}",
    )
    return fig


# ── Wind belt: output vs hub-height speed (clickanywhere) ─────────────────────
def wind_ts_figure(event: str, i: int = 0) -> go.Figure:
    x = local_x(event)
    w = ds.wind_series(event)
    fig = go.Figure()
    fig.add_scatter(
        x=x, y=(w.wind_mw / 1000).round(2), name="Wind output", mode="lines", line=dict(color=FUEL_COLORS["wind"], width=2),
        fill="tozeroy", fillcolor="rgba(232, 116, 58, 0.14)", yaxis="y", hovertemplate="%{y:,.1f} GW",
    )
    fig.add_scatter(
        x=x, y=w.speed.round(2), name="Wind speed at projects", mode="lines", line=dict(color=CHARCOAL[6], width=2), yaxis="y2",
        hovertemplate="%{y:.1f} m/s",
    )
    fig.update_layout(
        template="griddesk",
        height=330,
        margin=dict(l=44, r=10, t=26, b=30),
        hovermode="x unified",
        hoversubplots="axis",
        clickanywhere=True,
        showlegend=False,
        xaxis=dict(type="date", tickformat="%b %-d", hoverformat="%a %-d %b, %H:%M CT", nticks=6, anchor="y2"),
        yaxis=dict(domain=[0.56, 1.0], title=dict(text="GW", standoff=4, font=dict(size=11)), rangemode="tozero", nticks=4),
        yaxis2=dict(domain=[0.0, 0.42], title=dict(text="m/s", standoff=4, font=dict(size=11)), range=[0, max(14, float(w.speed.max()) + 1)], nticks=4),
        shapes=[
            {**CURSOR, "x0": x[i], "x1": x[i]},
            dict(type="line", xref="paper", x0=0, x1=1, yref="y2", y0=3, y1=3, line=dict(color=SLATE[4], width=1, dash="dot")),
        ],
        annotations=[
            dict(text="<b>Wind output</b> in ERCOT, SPP, and MISO (EIA-930)", xref="paper", yref="paper", x=0, y=1.0, yanchor="bottom", showarrow=False, font=dict(size=11, color=PRUSSIAN), xanchor="left"),
            dict(text="<b>Wind speed at 100 m</b>, averaged over projects by capacity (ERA5)", xref="paper", yref="paper", x=0, y=0.44, yanchor="bottom", showarrow=False, font=dict(size=11, color=PRUSSIAN), xanchor="left"),
            dict(text="cut-in 3 m/s", xref="paper", x=1, yref="y2", y=3, xanchor="right", yanchor="bottom", showarrow=False, font=dict(size=10, color=TEXT_2)),
        ],
        uirevision=f"windts-{event}",
    )
    return fig


# ── Wind Field quiver ─────────────────────────────────────────────────────────
COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
REF_LAT = 37.0
GRID_DEG = 1.0
QUIVER_IDX = 1
PROJECTS_IDX = 0


def compass(deg: np.ndarray) -> np.ndarray:
    return np.array(COMPASS)[(np.round(np.nan_to_num(deg) / 22.5).astype(int)) % 16]


def quiver_state(event: str, i: int, mode: str = "speed") -> dict:
    g = ds.era5(event)
    s = g["speed"][i].astype(float)
    d = g["direction"][i].astype(float)
    th = np.radians(d)
    ue, vn = -np.sin(th), -np.cos(th)  # unit vector the wind blows TOWARD (ERA5 direction = FROM)
    # One fixed physical scale for every hour (lengthmode="raw"): 25 m/s draws 1.7 grid cells long.
    length = np.clip(s / SPEED_MAX, 0, 1) * 1.7 * GRID_DEG if mode == "speed" else np.full_like(s, 0.75 * GRID_DEG)
    u = ue * length / np.cos(np.radians(g["lat"]))  # east component in degrees of longitude
    v = vn * length
    loc = [f"{abs(la):.0f}°N {abs(lo):.0f}°W" for lo, la in zip(g["lon"], g["lat"])]
    return {
        "u": np.round(u, 4).tolist(),
        "v": np.round(v, 4).tolist(),
        "marker": {"color": np.round(s, 2).tolist()},
        "customdata": np.column_stack([np.round(s, 1), compass(d), np.round(d, 0), loc]).tolist(),
    }


def _ring_shapes(rings: list[list[list[float]]], fill: str, line: str, width: float) -> list[dict]:
    """Land polygons as layout shapes drawn *below* every trace, so the quiver arrows sit
    on top (scatter fill traces would be drawn over the quiver layer)."""
    out = []
    for r in rings:
        path = "M" + "L".join(f"{x},{y}" for x, y in r) + "Z"
        out.append(dict(type="path", path=path, xref="x", yref="y", layer="below", fillcolor=fill, line=dict(color=line, width=width)))
    return out


def quiver_figure(event: str, i: int, mode: str = "speed", show_projects: bool = True) -> go.Figure:
    o = ds.outlines()
    states = [s["ring"] for s in o["states"] if s["name"] != "Texas"]
    texas = [s["ring"] for s in o["states"] if s["name"] == "Texas"]
    box = ds.meta()["wind_box"]
    p = ds.wind_projects(event)
    st = quiver_state(event, i, mode)
    g = ds.era5(event)
    fig = go.Figure(
        [
            go.Scatter(
                x=p.lon,
                y=p.lat,
                mode="markers",
                name="Wind projects",
                visible=show_projects,
                marker=dict(symbol="circle-open", size=np.clip(2.5 + np.sqrt(p.mw) / 2.8, 3.5, 12).round(1), color=PEACH[5], line=dict(width=0.8), opacity=0.45),
                customdata=np.column_stack([p["name"], p.state, p.mw.round(0), p.year.replace(0, np.nan).astype("Int64").astype(str).replace("<NA>", "—"), p.turbines, p.model.fillna("—")]),
                hovertemplate="<b>%{customdata[0]}</b>, %{customdata[1]}<br>%{customdata[2]:,.0f} MW from %{customdata[4]} turbines (%{customdata[5]})<br>Online since %{customdata[3]}<extra>USWTDB project</extra>",
            ),
            go.Quiver(
                x=g["lon"],
                y=g["lat"],
                u=st["u"],
                v=st["v"],
                anchor="center",
                arrowref="data",
                lengthmode="raw",
                name="ERA5 100 m wind",
                marker=dict(
                    color=st["marker"]["color"],
                    colorscale=SPEED_COLORSCALE,
                    cmin=0,
                    cmax=SPEED_MAX,
                    arrowsize=0.8,
                    line=dict(width=2.1),
                    showscale=True,
                    colorbar=dict(
                        title=dict(text="m/s at 100 m", side="right", font=dict(size=11, color=PRUSSIAN)),
                        tickvals=[0, 3, 12, 25],
                        ticktext=["0", "3 (cut-in)", "12 (rated)", "25 (cut-out)"],
                        thickness=10,
                        len=0.62,
                        y=0.5,
                        outlinewidth=0,
                        tickfont=dict(size=10, color=TEXT_2),
                    ),
                ),
                customdata=st["customdata"],
                hovertemplate="<b>%{customdata[0]} m/s</b> from %{customdata[1]} (%{customdata[2]}°)<br>%{customdata[3]}<extra>ERA5, 100 m</extra>",
            ),
        ]
    )
    fig.update_layout(
        template="griddesk",
        plot_bgcolor=CHARCOAL[0],
        margin=dict(l=8, r=8, t=8, b=8),
        showlegend=False,
        hovermode="closest",
        dragmode="pan",
        xaxis=dict(range=[box["lon"][0] - 0.7, box["lon"][1] + 0.7], showgrid=False, zeroline=False, showticklabels=False, constrain="domain"),
        yaxis=dict(range=[box["lat"][0] - 0.7, box["lat"][1] + 0.7], showgrid=False, zeroline=False, showticklabels=False, scaleanchor="x", scaleratio=1 / np.cos(np.radians(REF_LAT)), constrain="domain"),
        shapes=_ring_shapes(o["mexico"], SLATE[0], SLATE[4], 0.8)
        + _ring_shapes(states, "#ffffff", SLATE[4], 0.8)
        + _ring_shapes(texas, PAPAYA[1], SLATE[5], 1.1),
        uirevision="quiver",
    )
    return fig
