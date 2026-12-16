"""
Bridge Structural Health Monitoring

A day of structural health monitoring on a cable-stayed bridge: six sensors and
31.2 million samples in one zoomable chart. plotly-resampler keeps every raw sample on
the server and sends the browser only the points that change what you see. Zoom in and
the detail comes back from the raw data.

The bridge and its sensor data are synthetic, see bridge.py.
"""

import re
import time
from functools import lru_cache

import dash
import dash_mantine_components as dmc
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import ALL, Input, Output, Patch, State, ctx, dcc, html
from dash.exceptions import PreventUpdate
from dash_iconify import DashIconify
from plotly.subplots import make_subplots
from plotly_resampler import FigureResampler
from plotly_resampler.aggregation import LTTB, EveryNthPoint, MinMaxAggregator, MinMaxLTTB, NoGapHandler

import bridge
from why_plotly import add_why_plotly, header_buttons

APP_DIR = "bridge-sensor-explorer"

# Chart colours, kept in sync with assets/style.css
SURFACE = "#ffffff"
INK = "#14202e"
INK_2 = "#4a5768"
MUTED = "#7b8794"
GRID = "#eef1f5"
AXIS = "#d5dbe3"
COLORS = {  # trace colour, and the Mantine colour of its sensor chip
    "acc_mid": ("#1f5fbf", "blue"),
    "acc_qtr": ("#0b8a8a", "teal"),
    "acc_cable": ("#7048e8", "violet"),
    "strain": ("#c2410c", "orange"),
    "wind": ("#2f9e44", "green"),
    "temp": ("#d6336c", "pink"),
}

FONT = "Inter, system-ui, sans-serif"
MONO = "JetBrains Mono, ui-monospace, monospace"

AGGREGATORS = {
    "minmaxlttb": ("MinMaxLTTB", MinMaxLTTB),
    "minmax": ("MinMax", MinMaxAggregator),
    "lttb": ("LTTB", LTTB),
    "everynth": ("Every n-th", EveryNthPoint),
}
POINT_OPTIONS = ["500", "1000", "2000", "4000"]
JUMPS = (("Day", 86400), ("1 h", 3600), ("10 min", 600), ("1 min", 60))
DEFAULT_KEYS = [c.key for c in bridge.CHANNELS]
DAY_START = bridge.T0_MS
DAY_END = bridge.T0_MS + bridge.SECONDS * 1000
MIN_SPAN_MS = 2_000
PANEL_H = 150

DATA = bridge.build()  # built once at start-up, ~3 s

app = dash.Dash(
    __name__,
    title="Bridge Structural Health Monitoring",
    external_stylesheets=[
        "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800"
        "&family=JetBrains+Mono:wght@400;500;600&display=swap"
    ],
)
server = app.server


# ---------- formatting ----------

def compact(n):
    if n >= 1e6:
        return f"{n / 1e6:.1f}M"
    if n >= 1e4:
        return f"{n / 1e3:.0f}k"
    if n >= 1e3:
        return f"{n / 1e3:.1f}k"
    return f"{n:,.0f}"


def clock(ms):
    if ms >= DAY_END:
        return "24:00:00"
    return pd.Timestamp(int(ms), unit="ms").strftime("%H:%M:%S")


def span_label(ms):
    s = ms / 1000
    if s >= 3600:
        h, m = divmod(round(s / 60), 60)
        return f"{h} h {m} min" if m else f"{h} h"
    if s >= 60:
        m, sec = divmod(round(s), 60)
        return f"{m} min {sec} s" if sec else f"{m} min"
    return f"{s:.1f} s"


def iso(ms):
    """Epoch ms as a timezone-naive timestamp for the browser.

    Plotly draws plain numbers on a date axis in the viewer's local time zone, which would
    shift the whole day. Naive ISO timestamps are drawn as written. The server keeps
    working in epoch ms.
    """
    arr = np.asarray(ms).astype("int64").astype("datetime64[ms]")
    return pd.Timestamp(arr[()]) if arr.ndim == 0 else arr


def to_ms(v):
    """A plotly date-axis value (ISO string or epoch ms) as epoch ms."""
    if isinstance(v, (int, float)):
        return float(v)
    return pd.Timestamp(v).value / 1e6


def clamp_view(start, end):
    start, end = float(start), float(end)
    if end - start < MIN_SPAN_MS:
        mid = (start + end) / 2
        start, end = mid - MIN_SPAN_MS / 2, mid + MIN_SPAN_MS / 2
    width = min(end - start, DAY_END - DAY_START)
    start = min(max(start, DAY_START), DAY_END - width)
    return start, start + width


# ---------- the resampled figure ----------

def axis_name(i):
    return "xaxis" if i == 0 else f"xaxis{i + 1}"


@lru_cache(maxsize=24)
def resampled_figure(keys, algo, n_points):
    """A FigureResampler holding all raw samples of the chosen channels.

    The raw arrays are shared, not copied, so a cached figure costs little memory. No x
    array is stored either: each trace's x is its sample number (a lazy RangeIndex), so
    the resampler finds the visible window by arithmetic instead of a search. render()
    turns sample numbers into timestamps for only the points it sends.
    """
    rows = len(keys)
    fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.14 / max(rows, 1))
    fr = FigureResampler(
        fig,
        default_n_shown_samples=n_points,
        default_downsampler=AGGREGATORS[algo][1](),
        default_gap_handler=NoGapHandler(),
        resampled_trace_prefix_suffix=("", ""),
        show_mean_aggregation_size=False,
    )
    annotations = []
    for i, key in enumerate(keys):
        ch = bridge.BY_KEY[key]
        fr.add_trace(
            go.Scatter(
                name=ch.short, mode="lines", line={"color": COLORS[key][0], "width": 1.1},
                hovertemplate=f"%{{x|%H:%M:%S.%L}}<br><b>%{{y:.3f}} {ch.unit}</b><extra>{ch.short}</extra>",
            ),
            hf_y=DATA[key],
            row=i + 1, col=1,
        )
        xd, yd = f"x{'' if i == 0 else i + 1} domain", f"y{'' if i == 0 else i + 1} domain"
        annotations += [
            {"x": 0, "y": 1, "xref": xd, "yref": yd, "xanchor": "left", "yanchor": "bottom", "showarrow": False,
             "text": f"<b>{ch.label}</b>  <span style='color:{MUTED}'>{ch.unit}</span>",
             "font": {"size": 12, "color": INK}},
            {"x": 1, "y": 1, "xref": xd, "yref": yd, "xanchor": "right", "yanchor": "bottom", "showarrow": False,
             "text": "", "font": {"size": 11, "color": MUTED, "family": MONO}},
        ]
    fr.update_layout(
        height=30 + PANEL_H * rows, margin={"l": 52, "r": 12, "t": 22, "b": 26},
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, showlegend=False, annotations=annotations,
        font={"family": FONT, "color": INK_2, "size": 12}, hovermode="x", dragmode="zoom",
        hoverlabel={"bgcolor": "#ffffff", "bordercolor": AXIS, "font": {"family": FONT, "color": INK, "size": 12}},
        uirevision="keep",
    )
    fr.update_xaxes(type="date", showgrid=True, gridcolor=GRID, linecolor=AXIS, tickfont={"color": MUTED},
                    showspikes=True, spikemode="across", spikethickness=1, spikecolor=MUTED, spikedash="solid",
                    tickformatstops=[
                        {"dtickrange": [None, 1000], "value": "%H:%M:%S.%L"},
                        {"dtickrange": [1000, 60000], "value": "%H:%M:%S"},
                        {"dtickrange": [60000, None], "value": "%H:%M"},
                    ])
    fr.update_yaxes(fixedrange=True, gridcolor=GRID, zeroline=False, tickfont={"color": MUTED, "size": 11},
                    nticks=4)
    return fr


def render(target, keys, algo, n_points, start, end, set_range):
    """Resample every channel for [start, end] and write the result into `target`.

    `target` is a dash Patch (after a zoom) or a figure dict (after a control change);
    both take the same item assignments. Returns the numbers for the status line.
    """
    fr = resampled_figure(tuple(keys), algo, n_points)
    # One trace per subplot, so each x axis gets the window in its own channel's samples
    windows = [bridge.window_slice(bridge.BY_KEY[k], start, end) for k in keys]
    relayout = {}
    for i, (i0, i1) in enumerate(windows):
        relayout[f"{axis_name(i)}.range[0]"] = i0
        relayout[f"{axis_name(i)}.range[1]"] = i1  # exclusive end
    t0 = time.perf_counter()
    update = fr._construct_update_data(relayout)
    elapsed = (time.perf_counter() - t0) * 1000
    traces = update[1:] if isinstance(update, list) else []

    drawn = in_view = 0
    for tr in traces:
        idx = tr["index"]
        ch = bridge.BY_KEY[keys[idx]]
        i0, i1 = windows[idx]
        n_view, n_drawn = i1 - i0, len(tr["y"])
        drawn += n_drawn
        in_view += n_view
        target["data"][idx]["x"] = iso(bridge.T0_MS + np.asarray(tr["x"], dtype=np.int64) * ch.step_ms)
        target["data"][idx]["y"] = tr["y"]
        target["layout"]["annotations"][2 * idx + 1]["text"] = f"{compact(n_drawn)} of {compact(n_view)} samples"
    if set_range:
        for i in range(len(keys)):
            target["layout"][axis_name(i)]["range"] = [str(iso(start)), str(iso(end))]
            target["layout"][axis_name(i)]["autorange"] = False
    return {"start": start, "end": end, "in_view": in_view, "drawn": drawn, "ms": elapsed}


def parse_relayout(rd):
    """The new x window from a relayoutData dict, or None if the x axis didn't change."""
    if not rd:
        return None
    for k, v in rd.items():
        if re.fullmatch(r"xaxis\d*\.range\[0\]", k):
            stop = rd.get(k.replace("[0]", "[1]"))
            if stop is not None:
                return clamp_view(to_ms(v), to_ms(stop))
        if re.fullmatch(r"xaxis\d*\.range", k) and isinstance(v, list):
            return clamp_view(to_ms(v[0]), to_ms(v[1]))
    for k, v in rd.items():
        if re.fullmatch(r"xaxis\d*\.autorange", k) and v:
            return DAY_START, DAY_END
    return None


# ---------- layout ----------

header = dmc.AppShellHeader(
    dmc.Group(
        [
            html.Div(DashIconify(icon="tabler:building-bridge-2", width=20), className="brand-mark"),
            dmc.Stack([dmc.Text("Bridge Structural Health Monitoring", className="brand-name"),
                       dmc.Text(f"Science & Engineering · Kestrel Strait Bridge · {bridge.DAY:%-d %B %Y}", className="brand-sub")],
                      gap=0, className="brand-text"),
            html.A([DashIconify(icon="tabler:bolt", width=14), "Powered by plotly-resampler"],
                   href="https://github.com/predict-idlab/plotly-resampler", target="_blank", rel="noopener",
                   className="resampler-badge"),
            html.Div(header_buttons(APP_DIR, className="header-btn"), className="header-actions"),
        ],
        gap="sm", h="100%", px="lg", wrap="nowrap",
    ),
    className="header",
)

def kpi(label, id_, hint=""):
    return html.Div([
        html.Div(label, className="stat-label"),
        html.Div(id=id_, className="stat-value"),
        html.Div(hint, id=f"{id_}-hint", className="stat-hint"),
    ], className="stat")


intro = dmc.Paper(
    [
        html.Div(DashIconify(icon="tabler:bolt", width=20), className="intro-mark"),
        dmc.Text(
            [
                html.B("plotly-resampler"),
                " is an open-source add-on for Plotly that downsamples big time series on the fly. Here it "
                f"keeps all {bridge.TOTAL_SAMPLES / 1e6:.1f} million raw samples on the server and, on every "
                "zoom or pan, sends the browser only the few thousand points needed to draw the window you're "
                "looking at.",
            ],
            className="intro-text",
        ),
    ],
    className="intro",
)

kpis = html.Div(
    [
        kpi("Raw samples on the server", "k-total", f"{len(bridge.CHANNELS)} sensors · 24 hours"),
        kpi("Raw samples in view", "k-view"),
        kpi("Points sent to the browser", "k-sent"),
        kpi("Stayed on the server", "k-kept"),
        kpi("Reduction", "k-ratio"),
    ],
    className="stats",
)

toolbar = html.Div(
    [
        html.Div([html.Div(id="window-label"), html.Div("Drag to zoom · double-click to reset", className="hint")]),
        dmc.Group(
            [
                dmc.Select(id="algo", value="minmaxlttb", allowDeselect=False, size="xs", w=150,
                           data=[{"value": k, "label": v[0]} for k, v in AGGREGATORS.items()],
                           leftSection=DashIconify(icon="tabler:chart-dots-3", width=14)),
                dmc.SegmentedControl(id="n-points", value="2000", size="xs",
                                     data=[{"value": v, "label": compact(int(v))} for v in POINT_OPTIONS]),
                dmc.ButtonGroup([dmc.Button(label, id={"type": "jump", "span": s}, variant="default", size="xs")
                                 for label, s in JUMPS]),
            ],
            gap="xs",
        ),
    ],
    className="toolbar",
)

main = dmc.AppShellMain(
    html.Div(
        [
            dcc.Store(id="view", data={"start": DAY_START, "end": DAY_END}),
            dcc.Store(id="stats"),
            intro,
            kpis,
            dmc.Paper(
                [
                    toolbar,
                    dcc.Graph(id="traces", config={"displaylogo": False, "scrollZoom": False,
                                                   "modeBarButtonsToRemove": ["select2d", "lasso2d", "toImage"]}),
                ],
                className="card",
            ),
            dmc.Text("The Kestrel Strait Bridge and its six sensors are made up; the data is synthetic.",
                     className="foot"),
        ],
        className="main",
    ),
)

app.layout = dmc.MantineProvider(
    dmc.AppShell([header, main], header={"height": 60}, padding=0),
    theme={"fontFamily": FONT, "primaryColor": "blue", "defaultRadius": "md"},
)
add_why_plotly(app, APP_DIR, floating=False)


# ---------- callbacks ----------

KEYS = DEFAULT_KEYS  # every sensor is always shown


@app.callback(
    Output("traces", "figure"),
    Output("stats", "data"),
    Input("algo", "value"),
    Input("n-points", "value"),
    State("view", "data"),
)
def build_traces(algo, n_points, view):
    n_points = int(n_points)
    fig = resampled_figure(tuple(KEYS), algo, n_points).to_dict()
    start, end = view["start"], view["end"]
    stats = render(fig, KEYS, algo, n_points, start, end, set_range=(start, end) != (DAY_START, DAY_END))
    return fig, stats


@app.callback(
    Output("traces", "figure", allow_duplicate=True),
    Output("view", "data", allow_duplicate=True),
    Output("stats", "data", allow_duplicate=True),
    Input("traces", "relayoutData"),
    State("algo", "value"),
    State("n-points", "value"),
    prevent_initial_call=True,
)
def on_zoom(relayout, algo, n_points):
    """The heart of plotly-resampler: re-aggregate the raw data for the new x window."""
    window = parse_relayout(relayout)
    if window is None:
        raise PreventUpdate
    patch = Patch()
    stats = render(patch, KEYS, algo, int(n_points), *window, set_range=False)
    return patch, {"start": window[0], "end": window[1]}, stats


@app.callback(
    Output("traces", "figure", allow_duplicate=True),
    Output("view", "data", allow_duplicate=True),
    Output("stats", "data", allow_duplicate=True),
    Input({"type": "jump", "span": ALL}, "n_clicks"),
    State("view", "data"),
    State("algo", "value"),
    State("n-points", "value"),
    prevent_initial_call=True,
)
def jump(_clicks, view, algo, n_points):
    """Quick windows, centred on what's in view now."""
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    half = ctx.triggered_id["span"] * 500
    mid = (view["start"] + view["end"]) / 2
    window = clamp_view(mid - half, mid + half)
    patch = Patch()
    stats = render(patch, KEYS, algo, int(n_points), *window, set_range=True)
    return patch, {"start": window[0], "end": window[1]}, stats


@app.callback(
    Output("window-label", "children"),
    Output("k-total", "children"),
    Output("k-view", "children"),
    Output("k-view-hint", "children"),
    Output("k-sent", "children"),
    Output("k-sent-hint", "children"),
    Output("k-kept", "children"),
    Output("k-kept-hint", "children"),
    Output("k-ratio", "children"),
    Output("k-ratio-hint", "children"),
    Input("stats", "data"),
)
def show_stats(s):
    total = bridge.TOTAL_SAMPLES
    kept = total - s["drawn"]
    ratio = s["in_view"] / max(s["drawn"], 1)
    return (
        f"{clock(s['start'])} – {clock(s['end'])}  ·  {span_label(s['end'] - s['start'])}",
        compact(total),
        compact(s["in_view"]), f"{s['in_view'] / total:.1%} of the day's data",
        compact(s["drawn"]), "resampled in under 1 ms" if s["ms"] < 1 else f"resampled in {s['ms']:.0f} ms",
        compact(kept), f"{kept / total:.2%} never leaves the server",
        "1 : 1" if ratio < 1.05 else f"{ratio:,.0f}×", "fewer points than raw samples in view",
    )


if __name__ == "__main__":
    app.run(debug=True, port=8061)
