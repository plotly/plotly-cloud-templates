"""Page 2 — Wind Field: hourly ERA5 100 m wind across the central-U.S. wind belt drawn
with the `go.Quiver` trace (new in plotly.js 4.0), next to what the wind fleet produced
(EIA-930). The time-series card uses `clickanywhere` so a click anywhere jumps the map."""

from __future__ import annotations

import dash_mantine_components as dmc
import numpy as np
from dash import ClientsideFunction, Input, Output, Patch, State, callback, clientside_callback, ctx, html, no_update

import data_store as ds
from components import card, card_title, graph, kpi
from figures.charts import PROJECTS_IDX, QUIVER_IDX, compass, quiver_figure, quiver_state, wind_ts_figure

PATH = "/wind-field"


def layout() -> html.Div:
    event = ds.EVENT_ORDER[0]
    i = ds.featured_hour(event)
    box = ds.meta()["wind_box"]
    quiver_card = card(
        [
            card_title(
                "Hub-height wind across the wind belt",
                f"ERA5 wind 100 m above the ground on a 1° grid, {abs(box['lon'][1]):.0f}–{abs(box['lon'][0]):.0f}°W and {box['lat'][0]:.0f}–{box['lat'][1]:.0f}°N. Arrows point the way the wind blew, and darker arrows mean stronger wind.",
                html.Div(
                    [
                        dmc.Switch(id="show-projects", label="Wind projects", checked=True, size="sm", color="peach.5"),
                        dmc.SegmentedControl(
                            id="arrow-mode",
                            data=[{"value": "speed", "label": "Length shows speed"}, {"value": "direction", "label": "Direction only"}],
                            value="speed",
                            size="xs",
                            radius="xl",
                        ),
                    ],
                    className="card-tools",
                ),
            ),
            html.Div(html.Span(id="quiver-stamp", className="quiver-stamp"), className="stamp-row"),
            graph("quiver", quiver_figure(event, i), className="quiver-graph", config={"scrollZoom": True, "displayModeBar": "hover"}),
            html.Div(
                [
                    "Weather data: ERA5 (Copernicus Climate Change Service, ECMWF) via ",
                    html.A("Open-Meteo", href="https://open-meteo.com/", target="_blank"),
                    ", CC BY 4.0. Wind projects: U.S. Wind Turbine Database (USGS).",
                ],
                className="attribution",
            ),
        ],
        className="quiver-card",
    )
    side = html.Div(
        [
            html.Div(
                [
                    kpi("Wind output in ERCOT, SPP, and MISO", "w-out", "w-out-sub", accent=True),
                    kpi("100 m wind at projects", "w-speed", "w-speed-sub"),
                    kpi("Fleet in operating range", "w-band", "w-band-sub"),
                    kpi("Strongest grid cell", "w-max", "w-max-sub"),
                ],
                className="kpi-grid",
            ),
            card(
                [
                    card_title("Wind output and wind speed", "Click anywhere on the chart to move the map to that hour"),
                    graph("wind-ts", wind_ts_figure(event, i), className="wind-ts", config={"displayModeBar": False}),
                ]
            ),
            html.Div(
                [
                    html.Span(
                        "Wind output is the total for the three grid operators in the wind belt: the Electric Reliability Council "
                        "of Texas (ERCOT), Southwest Power Pool (SPP), and Midcontinent Independent System Operator (MISO). A typical "
                        "turbine starts producing at about 3 m/s and reaches full output near 12 m/s, so when output drops while the "
                        "wind stays in that range, something other than wind speed is limiting the fleet, such as icing, curtailment, "
                        "or outages."
                    ),
                ],
                className="tip-paper",
            ),
        ],
        className="wind-side",
    )
    return html.Div(
        [
            html.Div(
                [
                    html.Div("Wind Field", className="page-kicker"),
                    html.H1("Wind at turbine height across the central U.S.", className="page-title"),
                    html.Div(
                        "Wind farm output depends on the wind about 100 m above the ground, where the rotors turn. Each arrow is one "
                        "cell of ERA5, the European Centre for Medium-Range Weather Forecasts (ECMWF) reanalysis of past weather, "
                        "and the map follows the event and hour in the time bar.",
                        className="page-lede",
                    ),
                ],
                className="page-heading",
            ),
            html.Div([quiver_card, side], className="wind-grid"),
        ],
        id="page-wind",
        className="page page-wind",
        style={"display": "none"},
    )


# ── Callbacks ──────────────────────────────────────────────────────────────────
@callback(
    Output("quiver", "figure"),
    Output("quiver-event", "data"),
    Input("selection", "data"),
    Input("url", "pathname"),
    Input("arrow-mode", "value"),
    Input("show-projects", "checked"),
    State("quiver-event", "data"),
    running=[(Output("busy-wind", "data"), True, False)],
    prevent_initial_call=True,
)
def update_quiver(sel, pathname, mode, show_projects, shown_event):
    if pathname != PATH or not sel:
        return no_update, no_update
    event, i = sel["event"], int(sel["i"])
    if event != shown_event:
        return quiver_figure(event, i, mode, bool(show_projects)), event
    patch = Patch()
    if ctx.triggered_id == "show-projects":
        patch["data"][PROJECTS_IDX]["visible"] = bool(show_projects)
        return patch, no_update
    st = quiver_state(event, i, mode)
    patch["data"][QUIVER_IDX]["u"] = st["u"]
    patch["data"][QUIVER_IDX]["v"] = st["v"]
    patch["data"][QUIVER_IDX]["marker"]["color"] = st["marker"]["color"]
    patch["data"][QUIVER_IDX]["customdata"] = st["customdata"]
    return patch, no_update


@callback(
    Output("w-out", "children"),
    Output("w-out-sub", "children"),
    Output("w-speed", "children"),
    Output("w-speed-sub", "children"),
    Output("w-band", "children"),
    Output("w-band-sub", "children"),
    Output("w-max", "children"),
    Output("w-max-sub", "children"),
    Output("quiver-stamp", "children"),
    Input("selection", "data"),
    Input("url", "pathname"),
)
def update_wind_kpis(sel, pathname):
    if pathname != PATH or not sel:
        return (no_update,) * 9
    event, i = sel["event"], int(sel["i"])
    w = ds.wind_series(event)
    row = w.iloc[i]
    peak = w.wind_mw.max()
    out = ds.fmt_gw(row.wind_mw)
    out_sub = f"{row.wind_mw / peak:.0%} of the event's peak hour" if peak and not np.isnan(row.wind_mw) else ""
    g = ds.era5(event)
    s = g["speed"][i]
    j = int(np.nanargmax(s))
    p = ds.wind_projects(event)
    return (
        out,
        out_sub,
        f"{row.speed:.1f} m/s",
        f"Averaged by capacity over {len(p):,} projects ({p.mw.sum() / 1000:,.0f} GW)",
        f"{row.in_band:.0%}",
        "of project capacity sees 3–25 m/s at hub height",
        f"{s[j]:.1f} m/s",
        f"from {compass(np.array([g['direction'][i][j]]))[0]} at {abs(g['lat'][j]):.0f}°N {abs(g['lon'][j]):.0f}°W",
        ds.hour_label(event, i),
    )


@callback(
    Output("wind-ts", "figure"),
    Input("current-event", "data"),
    State("selection", "data"),
    prevent_initial_call=True,
)
def update_wind_ts(event, sel):
    i = int(sel["i"]) if sel and sel.get("event") == event else ds.featured_hour(event)
    return wind_ts_figure(event, i)


clientside_callback(
    ClientsideFunction(namespace="time", function_name="cursor"),
    Output("wind-ts", "figure", allow_duplicate=True),
    Input("selection", "data"),
    State("time-meta", "data"),
    prevent_initial_call=True,
)

clientside_callback(
    ClientsideFunction(namespace="time", function_name="jumpFromClick"),
    Output("jump", "data"),
    Input("wind-ts", "clickData"),
    State("selection", "data"),
    State("time-meta", "data"),
    prevent_initial_call=True,
)
