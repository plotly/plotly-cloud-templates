"""
US Vessel Traffic

Where do ships go in a day? Every AIS position report broadcast in US waters on one
day (about 10 million of them, from 23,000 vessels) on one full-screen map. Datashader
draws them on the server, resampled from the raw reports on every pan, zoom, filter
or playback step; once few enough vessels are in view, Plotly draws each one in the
browser as a point to hover and click.

Data: NOAA / BOEM AIS Data Handler, see scripts/build_data.py.
"""

import time

import dash
import dash_mantine_components as dmc
import numpy as np
from dash import ALL, Input, Output, State, ctx, dcc, html
from dash.exceptions import PreventUpdate
from dash_iconify import DashIconify

import data as d
import figures as f
from why_plotly import add_why_plotly, header_buttons

APP_DIR = "us-vessel-traffic"
THEME = {"fontFamily": f.FONT, "headings": {"fontFamily": f.FONT}, "primaryColor": "blue", "defaultRadius": "md"}

def make_view(lon, lat, zoom, rev=0):
    """A view to send the map to. rev changes the figure's uirevision, which is what
    makes the map move: the rest of the time it keeps wherever the user panned to."""
    center = {"lon": lon, "lat": lat}
    return {"center": center, "zoom": zoom, "bounds": f.view_bounds(center, zoom), "rev": rev}


# Opening view: the lower 48
START_VIEW = make_view(-96.0, 38.0, 3.6)
# Busy waters worth zooming into: (label, lon, lat, zoom)
HOTSPOTS = [
    ("Houston", -94.95, 29.5, 8.7),
    ("New Orleans", -90.0, 29.6, 8.0),
    ("New York", -74.03, 40.6, 9.6),
    ("LA / Long Beach", -118.22, 33.68, 9.6),
    ("Puget Sound", -122.55, 47.85, 8.3),
    ("Chesapeake", -76.25, 37.9, 7.6),
]
# Playback: step the time window this many hours every PLAY_MS milliseconds
PLAY_STEP_H = 0.5
PLAY_MS = 450
COMMERCIAL = ("Cargo", "Tanker", "Passenger", "Tug & tow")

app = dash.Dash(
    __name__,
    title="US Vessel Traffic",
    external_stylesheets=["https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap"],
)
server = app.server


def fmt_count(n):
    for div, suffix in [(1e6, "M"), (1e3, "K")]:
        if n >= div * 10 or (suffix == "M" and n >= div):
            return f"{n / div:.1f}".rstrip("0").rstrip(".") + suffix
    return f"{n:,}"


def fmt_bytes(n):
    for div, suffix in [(1e9, "GB"), (1e6, "MB"), (1e3, "KB")]:
        if n >= div:
            return f"{n / div:.0f} {suffix}" if n >= div * 10 else f"{n / div:.1f} {suffix}"
    return f"{n} B"


def fmt_hours(h):
    hh, mm = int(h), int(round((h % 1) * 60))
    return f"{hh:02d}:{mm:02d}"


# ---------- Layout ----------

def type_chip(i, name):
    return dmc.Chip(
        html.Span([html.Span(className="dot", style={"background": f.TYPE_COLORS[name]}), name], className="chip-label"),
        value=str(i), size="xs", variant="outline", color="gray", className="type-chip",
    )


def layer_badge(name, color):
    return html.Span([html.Span(className="dot", style={"background": color}), name], className="layer-badge",
                     style={"--layer": color})


def section(title, *children, hint=None):
    head = [dmc.Text(title, className="side-title")]
    if hint:
        head.append(dmc.Text(hint, className="side-hint"))
    return html.Div([html.Div(head, className="side-head"), *children], className="side-section")


navbar = dmc.AppShellNavbar(
    dmc.ScrollArea(
        dmc.Stack(
            [
                section(
                    "Jump to",
                    html.Div([dmc.Button(label, id={"type": "jump", "index": i}, variant="default", size="compact-xs",
                                         className="jump-btn")
                              for i, (label, *_ ) in enumerate(HOTSPOTS)], className="jumps"),
                    dmc.Button("All US waters", id="jump-all", variant="subtle", color="gray", size="compact-xs",
                               leftSection=DashIconify(icon="tabler:world", width=14), className="jump-all"),
                ),
                section(
                    "Vessel types",
                    html.Div(dmc.ChipGroup([type_chip(i, n) for i, n in enumerate(d.GROUPS)], id="types",
                                           multiple=True, value=[str(i) for i in d.ALL_GROUPS]), className="chips"),
                    dmc.Group([
                        dmc.Button("All", id="types-all", variant="subtle", color="gray", size="compact-xs"),
                        dmc.Button("Commercial only", id="types-commercial", variant="subtle", color="gray",
                                   size="compact-xs"),
                    ], gap=4),
                ),
                section(
                    "Time of day (UTC)",
                    dmc.Group([
                        dmc.ActionIcon(DashIconify(icon="tabler:player-play-filled", width=16), id="play",
                                       variant="filled", color="blue", size="lg", radius="xl", n_clicks=0,
                                       **{"aria-label": "Play the day"}),
                        dmc.Text(id="hours-label", className="value-label"),
                    ], gap="sm", wrap="nowrap"),
                    dmc.RangeSlider(id="hours", min=0, max=24, step=0.5, minRange=0.5, value=[0, 24],
                                    label=None, size="sm", className="slider",
                                    marks=[{"value": v, "label": f"{v:02d}h"} for v in (0, 6, 12, 18, 24)]),
                    hint="Play steps a one-hour window through the day",
                ),
                section(
                    "Speed over ground",
                    dmc.Text(id="speed-label", className="value-label"),
                    dmc.RangeSlider(id="speed", min=0, max=50, step=1, value=[0, 50], label=None, size="sm",
                                    className="slider",
                                    marks=[{"value": v, "label": f"{v}"} for v in (0, 10, 20, 30, 40, 50)]),
                    hint="Knots. Below 1 kn a vessel is moored or at anchor",
                ),
                section(
                    "Colour by",
                    dmc.SegmentedControl(id="color-by", value="traffic", fullWidth=True, size="sm",
                                         data=[{"value": "traffic", "label": "Traffic"},
                                               {"value": "type", "label": "Type"},
                                               {"value": "speed", "label": "Speed"}]),
                ),
                html.Div(
                    [
                        dmc.Text("Datashader or Plotly", className="side-title"),
                        html.Div([
                            layer_badge("Zoomed out: Datashader", f.DATASHADER_COLOR),
                            dmc.Text("Too many reports for a browser, so the server draws every one into a "
                                     "single image on each pan, zoom and filter.", className="side-note"),
                        ], className="layer-explain"),
                        html.Div([
                            layer_badge("Zoomed in: Plotly", f.PLOTLY_COLOR),
                            dmc.Text(f"At {f.MAX_MARKERS:,} vessels or fewer, the whole map becomes a Plotly chart: "
                                     "tracks and vessels you can hover, and click for a vessel's whole day.",
                                     className="side-note"),
                        ], className="layer-explain"),
                    ],
                    className="side-about",
                ),
                dmc.Text([
                    "Data: ", html.A("NOAA / BOEM AIS Data Handler",
                                     href="https://hub.marinecadastre.gov/pages/vesseltraffic", target="_blank"),
                    ", US Coast Guard AIS reports thinned to about one per vessel per minute. Receivers are on "
                    "shore, so tracks fade out about 40–50 nautical miles offshore.",
                ], className="side-foot"),
            ],
            gap="lg", p="md",
        ),
        type="auto", h="100%",
    ),
    className="navbar",
)

header = dmc.AppShellHeader(
    dmc.Group(
        [
            dmc.Burger(id="burger", size="sm", hiddenFrom="sm", opened=False, color=f.INK_2),
            html.Div(DashIconify(icon="tabler:ship", width=20), className="brand-mark"),
            dmc.Stack([
                dmc.Text("US Vessel Traffic", className="brand-name"),
                dmc.Text(f"Every AIS position report in US waters on {d.DAY:%-d %B %Y} · "
                         f"{d.N_PINGS / 1e6:.1f}M reports from {d.N_VESSELS:,} vessels", className="brand-sub"),
            ], gap=0, className="brand-text"),
            html.Div([
                html.A([DashIconify(icon="tabler:server-2", width=15),
                        html.Span(["Rendered with ", html.B("Datashader")], className="ds-link-label")],
                       href="https://datashader.org", target="_blank", rel="noopener", className="header-btn ds-link",
                       style={"--layer": f.DATASHADER_COLOR}, title="Datashader: render huge datasets as images"),
                *header_buttons(APP_DIR, className="header-btn"),
            ], className="header-actions"),
        ],
        gap="sm", h="100%", px="lg", wrap="nowrap",
    ),
    className="header",
)


def stat(id_, label):
    return html.Div([html.Div(id=id_, className="stat-value"), html.Div(label, className="stat-label")],
                    className="stat")


vessel_panel = html.Div(
    [
        dmc.Group([
            html.Div([html.Div(id="vessel-name", className="vessel-name"), html.Div(id="vessel-type", className="vessel-type")]),
            dmc.ActionIcon(DashIconify(icon="tabler:x", width=16), id="vessel-close", variant="subtle", color="gray",
                           size="sm", n_clicks=0, **{"aria-label": "Close"}),
        ], justify="space-between", align="flex-start", wrap="nowrap"),
        html.Div(id="vessel-facts", className="vessel-facts"),
    ],
    id="vessel-panel", className="glass vessel-panel", style={"display": "none"},
)

# Under the stats: which library is drawing the map right now
mode_card = html.Div(
    [
        html.Span(className="mode-dot"),
        html.Span(id="mode-name", className="mode-name"),
        html.Span(id="mode-what", className="mode-what"),
        html.Span(id="mode-hint", className="mode-hint"),
    ],
    id="mode-card", className="glass mode-card",
)

main = dmc.AppShellMain(
    html.Div(
        [
            dcc.Store(id="view", data=START_VIEW),
            dcc.Store(id="selected"),
            dcc.Interval(id="tick", interval=PLAY_MS, disabled=True),
            # The Loading wrapper also matters for the map itself: it mounts the graph
            # with its first map figure instead of an empty plot that later turns into a map
            dcc.Loading(
                dcc.Graph(id="map", config={"displayModeBar": False, "scrollZoom": True, "responsive": True},
                          className="map-graph", style={"height": "100%"}),
                id="map-loading", parent_className="map-loading", delay_show=500, type="circle", color=f.ACCENT,
                overlay_style={"visibility": "visible", "opacity": 0.9},
            ),
            html.Div([
                html.Div([
                    stat("stat-window", "UTC"),
                    stat("stat-reports", "reports"),
                    stat("stat-vessels", "vessels"),
                    stat("stat-underway", "underway"),
                    stat("stat-speed", "avg. speed moving"),
                ], className="glass stats"),
                mode_card,
                html.Div(id="legend", className="glass map-legend"),
            ], className="top-left"),
            vessel_panel,
        ],
        className="map-stage",
    ),
)

app.layout = dmc.MantineProvider(
    dmc.AppShell(
        [header, navbar, main],
        id="shell", header={"height": 60}, padding=0,
        navbar={"width": 290, "breakpoint": "sm", "collapsed": {"mobile": True}},
    ),
    theme=THEME, forceColorScheme="dark",
)
add_why_plotly(app, APP_DIR, floating=False)


# ---------- Callbacks ----------

@app.callback(Output("shell", "navbar"), Input("burger", "opened"), State("shell", "navbar"))
def toggle_nav(opened, navbar):
    navbar["collapsed"] = {"mobile": not opened}
    return navbar


@app.callback(Output("view", "data"), Input("map", "relayoutData"), State("view", "data"),
              prevent_initial_call=True)
def sync_view(relayout, view):
    """Remember the area on screen, wherever the user panned or zoomed to."""
    corners = (relayout or {}).get("map._derived", {}).get("coordinates")
    if not corners:
        raise PreventUpdate  # e.g. a resize, the view did not move
    lons, lats = zip(*corners)
    bounds = [[max(min(lons), -180), max(min(lats), -80)], [min(max(lons), 180), min(max(lats), 80)]]
    return {"bounds": bounds, "center": relayout.get("map.center"), "zoom": relayout.get("map.zoom"),
            "rev": view.get("rev", 0)}


@app.callback(
    Output("view", "data", allow_duplicate=True),
    Input({"type": "jump", "index": ALL}, "n_clicks"),
    Input("jump-all", "n_clicks"),
    State("view", "data"),
    prevent_initial_call=True,
)
def jump(_clicks, _all, view):
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    rev = view.get("rev", 0) + 1
    if ctx.triggered_id == "jump-all":
        return make_view(START_VIEW["center"]["lon"], START_VIEW["center"]["lat"], START_VIEW["zoom"], rev)
    _, lon, lat, zoom = HOTSPOTS[ctx.triggered_id["index"]]
    return make_view(lon, lat, zoom, rev)


@app.callback(
    Output("types", "value"),
    Input("types-all", "n_clicks"),
    Input("types-commercial", "n_clicks"),
    prevent_initial_call=True,
)
def set_types(_all, _commercial):
    if ctx.triggered_id == "types-commercial":
        return [str(d.GROUPS.index(n)) for n in COMMERCIAL]
    return [str(i) for i in d.ALL_GROUPS]


@app.callback(
    Output("selected", "data"),
    Input("map", "clickData"),
    Input("vessel-close", "n_clicks"),
    prevent_initial_call=True,
)
def select_vessel(click, _close):
    if ctx.triggered_id == "vessel-close":
        return None
    custom = ((click or {}).get("points") or [{}])[0].get("customdata")
    if not custom:
        raise PreventUpdate
    return int(custom[0])


@app.callback(
    Output("tick", "disabled"),
    Output("play", "children"),
    Output("map-loading", "display"),
    Output("hours", "value", allow_duplicate=True),
    Input("play", "n_clicks"),
    State("tick", "disabled"),
    State("hours", "value"),
    prevent_initial_call=True,
)
def toggle_play(_, stopped, hours):
    if stopped:
        # Start playing a one-hour window from where the current window begins
        start = hours[0] if hours[1] - hours[0] <= 3 else 0
        start = min(start, 23)
        # No spinner over the map while playing: frames replace each other quickly
        return False, DashIconify(icon="tabler:player-pause-filled", width=16), "hide", [start, start + 1]
    return True, DashIconify(icon="tabler:player-play-filled", width=16), "auto", dash.no_update


@app.callback(Output("hours", "value"), Input("tick", "n_intervals"), State("hours", "value"),
              prevent_initial_call=True)
def step_hours(_, hours):
    width = hours[1] - hours[0]
    start = hours[0] + PLAY_STEP_H
    if start + width > 24:
        start = 0
    return [start, start + width]


@app.callback(Output("hours-label", "children"), Output("speed-label", "children"),
              Input("hours", "value"), Input("speed", "value"))
def labels(hours, speed):
    h = "The whole day" if hours == [0, 24] else f"{fmt_hours(hours[0])} to {fmt_hours(hours[1])} UTC"
    s = "Any speed" if speed == [0, 50] else f"{speed[0]} to {speed[1]} kn"
    return h, s


def ramp(colors, low, high):
    return [
        html.Div(className="legend-ramp", style={"background": f"linear-gradient(90deg, {', '.join(colors)})"}),
        html.Div([html.Span(low), html.Span(high)], className="legend-ends"),
    ]


def legend(color_by, groups):
    if color_by == "speed":
        return ramp(f.SPEED_CMAP, "0 kn", f"{f.SPEED_MAX}+ kn")
    if color_by == "traffic":
        return ramp(f.TRAFFIC_LEGEND, "Fewer reports", "Busiest lanes")
    return [html.Div([html.Span(className="dot", style={"background": f.TYPE_COLORS[n]}), n], className="legend-item")
            for i, n in enumerate(d.GROUPS) if i in groups]


def vessel_details(vid):
    r, lon, lat = d.vessel_track(vid)
    v = d.VESSELS.loc[vid]
    group = d.GROUPS[d.VGROUP[vid]]
    facts = [
        ("MMSI", str(v["mmsi"])),
        ("Length", "Unknown" if v["length"] is None or np.isnan(v["length"]) else f"{v['length']:.0f} m"),
        ("Travelled today", f"{d.track_km(lon, lat):,.0f} km"),
        ("Top speed", f"{d.SOG[r].max():.1f} kn"),
        ("Time underway", f"{(d.SOG[r] >= d.MOVING_KN).mean() * 100:.0f}% of reports"),
        ("Reports", f"{len(r):,}"),
    ]
    panel = (
        {"display": "block"},
        v["name"] or "Unnamed vessel",
        [html.Span(className="dot", style={"background": f.TYPE_COLORS[group]}), group,
         html.Span(f" · callsign {v['callsign']}" if v["callsign"] else "")],
        [html.Div([html.Span(k, className="fact-k"), html.Span(val, className="fact-v")], className="fact")
         for k, val in facts],
    )
    return f.track_traces(vid, lon, lat), panel


@app.callback(
    Output("map", "figure"),
    Output("legend", "children"),
    Output("mode-card", "style"),
    Output("mode-name", "children"),
    Output("mode-what", "children"),
    Output("mode-hint", "children"),
    Output("stat-window", "children"),
    Output("stat-reports", "children"),
    Output("stat-vessels", "children"),
    Output("stat-underway", "children"),
    Output("stat-speed", "children"),
    Output("vessel-panel", "style"),
    Output("vessel-name", "children"),
    Output("vessel-type", "children"),
    Output("vessel-facts", "children"),
    Input("view", "data"),
    Input("types", "value"),
    Input("hours", "value"),
    Input("speed", "value"),
    Input("color-by", "value"),
    Input("selected", "data"),
)
def update(view, types, hours, speed, color_by, selected):
    q = d.Query(
        bounds=f.mercator_bounds(view["bounds"]),
        t0=int(hours[0] * 3600), t1=int(hours[1] * 3600),
        groups=tuple(sorted(int(t) for t in types or [])),
        smin=float(speed[0]), smax=float(speed[1]),
    )
    rows = d.selected_rows(q)
    s = d.stats(rows)

    track, panel = [], ({"display": "none"}, None, None, None)
    if selected is not None:
        track, panel = vessel_details(selected)

    if 0 < s["vessels"] <= f.MAX_MARKERS:
        # Few enough vessels for the browser: the whole map is a Plotly chart
        started = time.perf_counter()
        lines = d.track_lines(rows, f.MAX_TRACK_POINTS)
        traces = [*f.track_line_traces(lines), *f.vessel_markers(d.latest_positions(rows))]
        n_points = sum(len(lon) for lon, _ in lines.values())
        seconds = time.perf_counter() - started
        fig = f.map_figure(None, view["bounds"], view, f"map-{view.get('rev', 0)}", traces, track)
        color, name = f.PLOTLY_COLOR, "Plotly"
        what = f"{s['vessels']:,} vessels, {fmt_count(n_points)} track points in your browser"
        hint = "Hover or click a vessel"
        legend_by = "type"
    else:
        # Too many for the browser: Datashader draws every report into one image
        palettes = {"type": f.TYPE_COLORS, "speed": f.SPEED_CMAP, "traffic": f.TRAFFIC_CMAP}
        img, _, seconds = d.render(q, color_by, palettes, width=f.RENDER_WIDTH)
        image, png_bytes = f.image_uri(img)
        fig = f.map_figure(image, view["bounds"], view, f"map-{view.get('rev', 0)}", [], track)
        color, name = f.DATASHADER_COLOR, "Datashader"
        what = (f"{fmt_count(s['pings'])} reports drawn into one {fmt_bytes(png_bytes)} image on the server "
                f"in {seconds * 1000:,.0f} ms")
        hint = f"Zoom in to {f.MAX_MARKERS:,} vessels for Plotly"
        legend_by = color_by

    window = "All day" if hours == [0, 24] else f"{fmt_hours(hours[0])}–{fmt_hours(hours[1])}"
    underway = f"{s['underway'] / s['vessels'] * 100:.0f}%" if s["vessels"] else "–"
    avg = "–" if s["mean_speed"] is None else f"{s['mean_speed']:.1f} kn"
    return (fig, legend(legend_by, q.groups), {"--layer": color}, name, what, hint,
            window, fmt_count(s["pings"]), f"{s['vessels']:,}", underway, avg, *panel)


if __name__ == "__main__":
    app.run(debug=True, port=8072)
