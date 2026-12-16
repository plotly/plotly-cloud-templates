"""The map: a Datashader image layer, plus Plotly points once few vessels are in view."""

import base64
import io

import colorcet as cc

import numpy as np
import pandas as pd
import plotly.graph_objects as go

import data as d

# ---------- Theme: keep in sync with assets/style.css ----------

FONT = "Inter, system-ui, sans-serif"
SURFACE = "#111826"
INK = "#e6edf3"
INK_2 = "#b3bfcc"
MUTED = "#7d8a99"
AXIS = "rgba(255,255,255,0.14)"
ACCENT = "#338ced"
HIGHLIGHT = "#ffffff"

# Fixed hue per vessel type (dark-mode categorical slots), in d.GROUPS order.
# "Other" is a deliberate neutral gray.
# Muted (about two thirds of full saturation) so the points sit calmly on the glow
TYPE_COLORS = dict(zip(d.GROUPS, ["#518dcf", "#c87043", "#1b8d77", "#b18326", "#ca658f", "#a398de", "#7d8590"]))
TYPE_ICONS = dict(zip(d.GROUPS, ["tabler:package", "tabler:droplet", "tabler:users", "tabler:fish",
                                 "tabler:anchor", "tabler:sailboat", "tabler:dots"]))
# Sequential, one hue: slow reports stay dim, fast ones glow
SPEED_CMAP = ["#0b2a4a", "#1757ac", "#338ced", "#7cc0ff", "#e6f3ff"]
SPEED_MAX = 25
# Traffic density: the middle of Datashader's "fire", skipping its near-black start
# so even a single report shows on the dark map, and its yellow-white top so the
# busiest lanes glow amber rather than glare
TRAFFIC_CMAP = list(cc.fire[30:200])
TRAFFIC_LEGEND = TRAFFIC_CMAP[::24] + TRAFFIC_CMAP[-1:]

# The two layers of the map, named and coloured the same everywhere they appear
DATASHADER_COLOR = "#ff8700"
PLOTLY_COLOR = "#338ced"

MAP_STYLE = "carto-darkmatter-nolabels"
MAP_PX = (1300, 880)  # typical map size, to turn a center + zoom into bounds
MAX_MARKERS = 2500  # vessels in view at or below which Plotly draws the map instead of Datashader
MAX_TRACK_POINTS = 40_000  # track points sent to the browser in Plotly mode, after thinning
RENDER_WIDTH = 1600  # Datashader image width in pixels
# Rough size of one report sent to the browser as a Plotly point (lon, lat, colour
# and hover text as JSON), to compare with the size of the image
BYTES_PER_POINT = 60


def base_layout(**kw):
    return dict(
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
        font={"family": FONT, "color": INK_2, "size": 12},
        hoverlabel={"bgcolor": "#1b2536", "bordercolor": AXIS, "font": {"color": INK, "size": 12, "family": FONT}},
        **kw,
    )


# ---------- Map ----------

def view_bounds(center, zoom, pad=1.3):
    """Approximate [[lon0, lat0], [lon1, lat1]] seen at center/zoom, padded."""
    cx, cy = d.to_mercator(center["lon"], center["lat"])
    metres_per_px = 2 * np.pi * d.EARTH_RADIUS / (512 * 2 ** zoom)
    half_w, half_h = MAP_PX[0] / 2 * metres_per_px * pad, MAP_PX[1] / 2 * metres_per_px * pad
    lon0, lat0 = d.to_lonlat(cx - half_w, cy - half_h)
    lon1, lat1 = d.to_lonlat(cx + half_w, cy + half_h)
    return [[max(float(lon0), -180), max(float(lat0), -80)], [min(float(lon1), 180), min(float(lat1), 80)]]


def mercator_bounds(bounds):
    (lon0, lat0), (lon1, lat1) = bounds
    x0, y0 = d.to_mercator(lon0, lat0)
    x1, y1 = d.to_mercator(lon1, lat1)
    return (float(x0), float(y0), float(x1), float(y1))


def image_uri(img):
    """The image as a data URI, and its size in bytes as a PNG."""
    buf = io.BytesIO()
    img.save(buf, format="png")
    png = buf.getvalue()
    return "data:image/png;base64," + base64.b64encode(png).decode(), len(png)


def vessel_markers(rows):
    """One hoverable marker per vessel, at its last report in the time window."""
    vids = d.VID[rows]
    v = d.VESSELS.loc[vids]
    lon, lat = d.to_lonlat(d.X[rows].astype("float64"), d.Y[rows].astype("float64"))
    when = (d.DAY + pd.to_timedelta(d.T[rows], unit="s")).strftime("%H:%M UTC")
    names = v["name"].where(v["name"] != "", "Unnamed vessel").to_numpy()
    length = v["length"].astype("float64").to_numpy()
    length_txt = np.where(np.isnan(length), "length unknown", np.char.add(np.nan_to_num(length).astype(int).astype(str), " m"))
    groups = d.VGROUP[vids]
    # A light ring under every point, so the vessels stand out from the tracks below
    traces = [go.Scattermap(lon=lon, lat=lat, mode="markers", hoverinfo="skip", showlegend=False, uid="halo",
                            marker={"size": 8.5, "color": "#d9dee5", "opacity": 0.7})]
    for g, name in enumerate(d.GROUPS):
        m = groups == g
        if not m.any():
            continue
        traces.append(go.Scattermap(
            uid=f"vessels-{g}",
            lon=lon[m], lat=lat[m], mode="markers", name=name, showlegend=False,
            marker={"size": 5.5, "color": TYPE_COLORS[name], "opacity": 1},
            customdata=np.column_stack([vids[m], names[m], np.full(m.sum(), name), d.SOG[rows][m].round(1),
                                        length_txt[m], when[m], v["mmsi"].to_numpy()[m]]),
            hovertemplate="<b>%{customdata[1]}</b><br>%{customdata[2]} · %{customdata[4]}<br>"
                          "%{customdata[3]} kn at %{customdata[5]}<br>MMSI %{customdata[6]}"
                          "<br><i>Click for its whole day</i><extra></extra>",
        ))
    return traces


def track_line_traces(lines):
    """Plotly lines for every track in view, one trace per vessel type."""
    return [
        go.Scattermap(lon=lon, lat=lat, mode="lines", hoverinfo="skip", showlegend=False, uid=f"lines-{g}",
                      line={"width": 1.4, "color": TYPE_COLORS[d.GROUPS[g]]}, opacity=0.8)
        for g, (lon, lat) in lines.items()
    ]


def track_traces(vid, lon, lat):
    name = d.GROUPS[d.VGROUP[vid]]
    return [
        go.Scattermap(lon=lon, lat=lat, mode="lines", hoverinfo="skip", showlegend=False, uid="track",
                      line={"width": 2.5, "color": HIGHLIGHT}),
        go.Scattermap(lon=lon[-1:], lat=lat[-1:], mode="markers", hoverinfo="skip", showlegend=False, uid="track-end",
                      marker={"size": 13, "color": TYPE_COLORS[name]}),
    ]


def map_figure(image, bounds, view, revision, markers=(), track=()):
    (lon0, lat0), (lon1, lat1) = bounds
    layers = []
    if image is not None:
        layers.append({"sourcetype": "image", "source": image, "below": "traces",
                       "coordinates": [[lon0, lat1], [lon1, lat1], [lon1, lat0], [lon0, lat0]]})
    # The map needs at least one trace even when everything is in the image layer.
    # A fixed uid keeps plotly.js from re-adding the image layer, which sits below
    # it, on every update.
    traces = [go.Scattermap(lon=[], lat=[], hoverinfo="skip", showlegend=False, uid="base"), *markers, *track]
    fig = go.Figure(traces)
    fig.update_layout(
        **base_layout(margin={"l": 0, "r": 0, "t": 0, "b": 0}, showlegend=False,
                      uirevision=revision, clickmode="event"),
        map={"style": MAP_STYLE, "layers": layers, "center": view["center"], "zoom": view["zoom"]},
    )
    return fig
