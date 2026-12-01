"""Page 1 — Grid Flows: an animated MapLibre map of hourly interchange between U.S.
grid operators (EIA-930), with a drill-down panel whose fuel-mix chart uses
`layout.hoversort` to rank fuels by output in the unified tooltip."""

from __future__ import annotations

import dash_mantine_components as dmc
import numpy as np
import pandas as pd
from dash import ClientsideFunction, Input, Output, Patch, State, callback, clientside_callback, ctx, html, no_update

import data_store as ds
from components import card_title, graph, kpi
from figures.charts import mix_figure
from figures.flow_map import IDX, LINK_BINS, LINK_LABELS, apply_map_state, build_flow_map, map_state, node_table
from theme import FUEL_COLORS, FUEL_SHORT, FUELS, NET_CLASSES

PATH = "/"
DEFAULT_BA = "ERCO"
NODE_CURVES = [IDX["node-foreign"]] + [IDX[f"node-{k}"] for k in range(len(NET_CLASSES))]


def _legend() -> html.Div:
    fuels = [html.Div([html.Span(className="sw dot", style={"background": FUEL_COLORS[f]}), FUEL_SHORT[f]], className="lg-item") for f in FUELS]
    net = [html.Div([html.Span(className="sw dot", style={"background": c}), label], className="lg-item") for label, _, c in NET_CLASSES]
    widths = [
        html.Div([html.Span(className="sw line", style={"height": f"{max(w, 1.5)}px", "opacity": min(1, o + 0.25)}), lab], className="lg-item")
        for (_, _, w, o), lab in zip(LINK_BINS, LINK_LABELS)
    ]
    return html.Div(
        [
            html.Div(
                [
                    html.Div("Grid operators", className="lg-sub"),
                    html.Div([html.Span(className="gauge"), html.Span("Dot is demand this hour, ring is the event peak")], className="lg-item lg-gauge"),
                    html.Div(net, className="lg-two"),
                    html.Div([html.Span(className="sw ring"), "Serving more than 5% below forecast"], className="lg-item"),
                ],
                className="lg-col",
            ),
            html.Div(
                [
                    html.Div("Power flows (EIA-930)", className="lg-sub"),
                    html.Div([html.Span(className="sw particle"), "Moving dots show which way power flowed"], className="lg-item"),
                    *widths,
                ],
                className="lg-col",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Span("Power plants (EIA-860)", className="lg-sub"),
                            dmc.Switch(id="show-plants", checked=True, size="xs", color="charcoal"),
                        ],
                        className="lg-sub-row",
                    ),
                    html.Div(fuels, className="lg-two"),
                ],
                className="lg-col",
            ),
        ],
        className="map-legend glass",
        id="map-legend",
    )


def _panel() -> html.Div:
    return html.Div(
        [
            html.Div(
                [
                    html.Div(
                        [
                            html.Span(DEFAULT_BA, id="ba-code", className="ba-code"),
                            html.Span("", id="ba-region", className="ba-region"),
                        ],
                        className="ba-tags",
                    ),
                    html.Div("", id="ba-name", className="ba-name"),
                    html.Div("Click any grid operator on the map to inspect it.", className="ba-hint"),
                ],
                className="panel-head",
            ),
            html.Div(
                [
                    kpi("Demand served", "k-served", "k-served-sub", accent=True),
                    kpi("Net interchange", "k-net", "k-net-sub"),
                    kpi("Top fuel this hour", "k-top", "k-top-sub"),
                    kpi("Largest single flow", "k-flow", "k-flow-sub"),
                ],
                className="kpi-grid",
            ),
            html.Div(
                [
                    card_title("Generation by fuel", "Hover over the chart to see every fuel at that hour, largest first"),
                    html.Div(
                        [
                            html.Span("Tooltip order", className="ctl-label"),
                            dmc.SegmentedControl(
                                id="mix-sort",
                                data=[{"value": "value descending", "label": "Ranked"}, {"value": "trace", "label": "Fixed order"}],
                                value="value descending",
                                size="xs",
                                radius="xl",
                            ),
                        ],
                        className="mix-controls",
                    ),
                    graph("mix-chart", className="mix-chart", config={"displayModeBar": False}),
                    html.Div(id="mix-legend", className="mix-legend"),
                ],
                className="panel-section",
            ),
            html.Div(
                [
                    html.Span(
                        "EIA-930 has no field for rolling outages, so they show up as demand served below the day-ahead "
                        "forecast. That gap also includes ordinary forecast error, which is why the map only rings grid "
                        "operators serving more than 5% below forecast."
                    ),
                ],
                className="tip-paper",
            ),
        ],
        className="ba-panel glass",
        id="ba-panel",
    )


def layout() -> html.Div:
    event = ds.EVENT_ORDER[0]
    i = ds.featured_hour(event)
    return html.Div(
        [
            html.Div(graph("flow-map", build_flow_map(event, i, DEFAULT_BA), className="flow-map", config={"scrollZoom": True, "displayModeBar": False}), className="map-container"),
            _legend(),
            _panel(),
        ],
        id="page-flows",
        className="page page-flows",
    )


# ── Callbacks ──────────────────────────────────────────────────────────────────
@callback(
    Output("flow-map", "figure"),
    Output("flow-map-event", "data"),
    Input("selection", "data"),
    Input("ba-select", "data"),
    Input("url", "pathname"),
    State("flow-map-event", "data"),
    State("show-plants", "checked"),
    running=[(Output("busy-map", "data"), True, False)],
    prevent_initial_call=True,
)
def update_flow_map(sel, ba, pathname, shown_event, show_plants):
    if pathname != PATH or not sel:
        return no_update, no_update
    event, i = sel["event"], int(sel["i"])
    if event != shown_event:
        fig = build_flow_map(event, i, ba)
        if show_plants is False:
            fig.update_traces(visible=False, selector=lambda t: (t.uid or "").startswith("plants-"))
        return fig, event
    patch = Patch()
    apply_map_state(patch, map_state(event, i, ba))
    return patch, no_update


@callback(
    Output("ba-code", "children"),
    Output("ba-region", "children"),
    Output("ba-name", "children"),
    Output("k-served", "children"),
    Output("k-served-sub", "children"),
    Output("k-served-sub", "className"),
    Output("k-net", "children"),
    Output("k-net-sub", "children"),
    Output("k-top", "children"),
    Output("k-top-sub", "children"),
    Output("k-flow", "children"),
    Output("k-flow-sub", "children"),
    Input("selection", "data"),
    Input("ba-select", "data"),
    Input("url", "pathname"),
)
def update_panel(sel, ba, pathname):
    if pathname != PATH or not sel:
        return (no_update,) * 12
    event, i = sel["event"], int(sel["i"])
    n = node_table(event, i)
    if ba not in n.index:
        ba = DEFAULT_BA
    r = n.loc[ba]
    region = r.region if isinstance(r.region, str) else ""
    if r.kind == "foreign":
        return ba, region, r["name"], "—", "Outside EIA-930", "kpi-sub", "—", "", "—", "", *_largest_flow(event, i, ba)
    served = ds.fmt_mw(r.demand)
    if pd.notna(r.short_pct) and r.forecast and abs(r.short_pct) >= 0.005:
        sub = f"{abs(r.short_pct):.0%} {'below' if r.short_pct > 0 else 'above'} forecast of {r.forecast:,.0f} MW"
    elif pd.notna(r.forecast):
        sub = f"On forecast ({r.forecast:,.0f} MW)"
    else:
        sub = "No forecast reported"
    sub_cls = "kpi-sub kpi-alert" if bool(r.stressed) else "kpi-sub"
    ic = r.interchange
    if pd.isna(ic):
        net, net_sub = "—", ""
    else:
        net = f"{abs(ic):,.0f} MW"
        share = abs(ic) / r.demand if r.demand and r.demand > 0 else np.nan
        net_sub = ("Importing" if ic < 0 else "Exporting") + (f", {share:.0%} of demand" if pd.notna(share) else "")
    vals = r[FUELS].astype(float)
    if vals.isna().all() or vals.max() <= 0:
        top, top_sub = "—", ""
    else:
        f = vals.idxmax()
        tot = vals.clip(lower=0).sum()
        top, top_sub = FUEL_SHORT[f], f"{vals[f]:,.0f} MW, {vals[f] / tot:.0%} of generation"
    return ba, region, r["name"], served, sub, sub_cls, net, net_sub, top, top_sub, *_largest_flow(event, i, ba)


def _largest_flow(event: str, i: int, ba: str) -> tuple[str, str]:
    pairs, mw = ds.link_matrix(event)
    best, best_mw = None, 0.0
    for (a, b), f in zip(pairs, mw[i]):
        if np.isnan(f) or ba not in (a, b):
            continue
        if abs(f) > abs(best_mw):
            best, best_mw = (a, b), f
    if best is None:
        return "—", "No interchange reported"
    a, b = best
    src, dst = (a, b) if best_mw >= 0 else (b, a)
    other = dst if src == ba else src
    direction = "to" if src == ba else "from"
    return f"{abs(best_mw):,.0f} MW", f"{direction} {ds.nodes(event).loc[other, 'name']}"


@callback(
    Output("mix-chart", "figure"),
    Output("mix-legend", "children"),
    Input("current-event", "data"),
    Input("ba-select", "data"),
    Input("mix-sort", "value"),
    State("selection", "data"),
)
def update_mix(event, ba, sort, sel):
    if ctx.triggered_id == "mix-sort":
        patch = Patch()
        patch["layout"]["hoversort"] = sort
        return patch, no_update
    event = event or ds.EVENT_ORDER[0]
    ba = ba or DEFAULT_BA
    i = int(sel["i"]) if sel and sel.get("event") == event else ds.featured_hour(event)
    return mix_figure(event, ba, sort, i), None


clientside_callback(
    ClientsideFunction(namespace="time", function_name="cursor"),
    Output("mix-chart", "figure", allow_duplicate=True),
    Input("selection", "data"),
    State("time-meta", "data"),
    prevent_initial_call=True,
)

@callback(Output("flow-map", "figure", allow_duplicate=True), Input("show-plants", "checked"), prevent_initial_call=True)
def toggle_plants(show):
    patch = Patch()
    for f in FUELS:
        patch["data"][IDX[f"plants-{f}"]]["visible"] = bool(show)
    return patch


clientside_callback(
    ClientsideFunction(namespace="time", function_name="pickBa"),
    Output("ba-select", "data"),
    Input("flow-map", "clickData"),
    State("ba-select", "data"),
    State("node-curves", "data"),
    prevent_initial_call=True,
)
