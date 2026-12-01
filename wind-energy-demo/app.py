"""Wind Energy Demo — a two-page Dash app on real U.S. grid and wind data.

    Grid Flows  (/)            animated MapLibre map of hourly interchange (EIA-930)
    Wind Field  (/wind-field)  ERA5 hub-height wind with Plotly.js 4's quiver trace

Run:   .venv/bin/python app.py          ->  http://127.0.0.1:8062
Data:  the snapshot in data/ (rebuild with the scripts in scripts/, see README.md)

Both pages stay mounted and are shown/hidden by URL (pattern from the wildfire app), so
the shared time bar, stores and playback interval always exist and every callback's
components are always in the layout.
"""

import os

from dash import _dash_renderer

_dash_renderer._set_react_version("19.2.4")  # Dash Mantine Components 3 needs React 19 (Dash 4.5 bundles it)

import dash_mantine_components as dmc  # noqa: E402
from dash import ClientsideFunction, Dash, Input, Output, State, callback, clientside_callback, dcc, html  # noqa: E402

import data_store as ds
import theme  # noqa: F401  (registers the "griddesk" Plotly template)
from components import NAV_ITEMS, header, time_bar
from figures.charts import local_x
from pages import grid_flows, wind_field
from theme import MANTINE_THEME
from why_plotly import add_why_plotly

app = Dash(
    __name__,
    title="Wind Energy Demo",
    update_title=None,  # the default "Updating..." flickers the tab on every playback tick
    suppress_callback_exceptions=True,
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
)
server = app.server


def time_meta() -> dict:
    """Static per-event data for the clientside time controller."""
    out = {}
    for ev in ds.EVENT_ORDER:
        hrs = ds.hours(ev)
        loc = hrs.tz_convert(ds.LOCAL_TZ)
        n_days = len({t.date() for t in loc})
        step = 1 if n_days <= 8 else 2
        marks, seen = [], 0
        for k, t in enumerate(loc):
            if t.hour == 0 and t.minute == 0:
                if seen % step == 0:
                    marks.append({"value": k, "label": f"{t:%b %-d}"})
                seen += 1
        out[ev] = {
            "n": len(hrs),
            "x": local_x(ev),
            "labels": [ds.hour_label(ev, k) for k in range(len(hrs))],
            "marks": marks,
            "featured": ds.featured_hour(ev),
            "label": ds.events()[ev]["label"],
        }
    return out


def serve_layout():
    event = ds.EVENT_ORDER[0]
    i = ds.featured_hour(event)
    return dmc.MantineProvider(
        [
            dcc.Location(id="url", refresh=False),
            dcc.Store(id="selection", data={"event": event, "i": i}),
            dcc.Store(id="current-event", data=event),
            dcc.Store(id="time-meta", data=time_meta()),
            dcc.Store(id="ba-select", data=grid_flows.DEFAULT_BA),
            dcc.Store(id="node-curves", data=grid_flows.NODE_CURVES),
            dcc.Store(id="jump"),
            dcc.Store(id="busy-map", data=False),
            dcc.Store(id="busy-wind", data=False),
            dcc.Store(id="flow-map-event", data=event),
            dcc.Store(id="quiver-event", data=event),
            dcc.Interval(id="playback-interval", interval=450, disabled=True),
            dmc.AppShell(
                [
                    header(),
                    dmc.AppShellMain(
                        html.Div(
                            [time_bar(), grid_flows.layout(), wind_field.layout()],
                            className="main-inner",
                            id="main-inner",
                        )
                    ),
                ],
                header={"height": 64},
                padding=0,
                className="app-shell",
            ),
        ],
        theme=MANTINE_THEME,
        forceColorScheme="light",
    )


app.layout = serve_layout
add_why_plotly(app, "wind-energy-demo", floating=False)  # buttons are rendered in the header (components.header)


# ── Routing: show one page, mark its nav link ─────────────────────────────────
@callback(
    Output("page-flows", "style"),
    Output("page-wind", "style"),
    Output("main-inner", "className"),
    *[Output(item["id"], "className") for item in NAV_ITEMS],
    Input("url", "pathname"),
)
def route(pathname):
    wind = pathname == wind_field.PATH
    show, hide = {}, {"display": "none"}
    tab = lambda on: "hdr-tab active" if on else "hdr-tab"  # noqa: E731
    return (hide if wind else show), (show if wind else hide), ("main-inner on-wind" if wind else "main-inner on-flows"), tab(not wind), tab(wind)


# ── Time: clientside single writer + playback ─────────────────────────────────
clientside_callback(
    ClientsideFunction(namespace="time", function_name="setTime"),
    Output("selection", "data"),
    Output("current-event", "data"),
    Output("hour-slider", "value"),
    Output("hour-slider", "max"),
    Output("hour-slider", "marks"),
    Output("hour-label", "children"),
    Output("playback-interval", "disabled", allow_duplicate=True),
    Input("event", "value"),
    Input("hour-slider", "value"),
    Input("prev-btn", "n_clicks"),
    Input("next-btn", "n_clicks"),
    Input("play-btn", "n_clicks"),
    Input("playback-interval", "n_intervals"),
    Input("jump", "data"),
    State("selection", "data"),
    State("busy-map", "data"),
    State("busy-wind", "data"),
    State("time-meta", "data"),
    prevent_initial_call="initial_duplicate",
)


@callback(
    Output("playback-interval", "disabled"),
    Input("play-btn", "n_clicks"),
    State("playback-interval", "disabled"),
    prevent_initial_call=True,
)
def toggle_playback(_n, disabled):
    return not disabled


@callback(Output("playback-interval", "interval"), Input("speed", "value"))
def set_speed(ms):
    return int(ms)


@callback(
    Output("play-btn", "children"),
    Output("play-btn", "color"),
    Input("playback-interval", "disabled"),
)
def play_ui(disabled):
    from dash_iconify import DashIconify

    playing = not disabled
    return DashIconify(icon="tabler:player-pause-filled" if playing else "tabler:player-play-filled", width=16), ("peach.6" if playing else "charcoal")


@callback(Output("hdr-event", "children"), Input("current-event", "data"))
def header_event(event):
    return ds.events()[event or ds.EVENT_ORDER[0]]["label"]


if __name__ == "__main__":
    app.run(debug=os.environ.get("DASH_DEBUG", "1") == "1", port=int(os.environ.get("PORT", 8062)))
