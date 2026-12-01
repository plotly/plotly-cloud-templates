import dash_mantine_components as dmc
from dash import (
    ALL,
    MATCH,
    Input,
    Output,
    State,
    callback,
    ctx,
    dash,
    dcc,
    html,
)

from dash_iconify import DashIconify

from constants import UNITS
from utils import chart_utils, data_utils, ui_utils

DEFAULT_FORECAST_VERSION = data_utils.get_forecast_version_values()[0][
    "value"
]


GRAPH_CONFIG = {"displaylogo": False, "responsive": True}
SMALL_GRAPH_CONFIG = {"displayModeBar": False, "responsive": True}


def chart_card(title, subtitle_id, graph_id, height, extra_class="", **graph_kwargs):
    return html.Div(
        [
            html.Div(
                [
                    html.Div(title, className="card-title"),
                    html.Div(id=subtitle_id, className="card-subtitle"),
                ],
                className="card-head",
            ),
            dcc.Graph(
                id=graph_id,
                config=SMALL_GRAPH_CONFIG,
                style={"height": f"{height}px"},
                **graph_kwargs,
            ),
        ],
        className=f"panel chart-card {extra_class}",
    )


def layout():
    return html.Div(
        [
            # The sidebar is absolutely positioned inside this cell, so the
            # grid row is sized by the KPI + Sankey column alone and the
            # sidebar stretches to end exactly where the Sankey card ends.
            html.Div(
                ui_utils.sidebar_controls_supply_sankey(
                    data_utils.get_supply_data(DEFAULT_FORECAST_VERSION),
                    data_utils.supply_filter_values(),
                ),
                className="sidebar-cell",
            ),
            html.Main(
                [
                    ui_utils.kpi_row(),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.Div(
                                        [
                                            html.Div(
                                                "Supply network", className="card-title"
                                            ),
                                            html.Div(
                                                id="sankey-subtitle",
                                                className="card-subtitle",
                                            ),
                                        ],
                                    ),
                                    dmc.Button(
                                        "Add stage",
                                        variant="light",
                                        size="sm",
                                        leftSection=DashIconify(
                                            icon="tabler:plus", width=16
                                        ),
                                        id="add-node-btn",
                                    ),
                                ],
                                className="card-head card-head-row",
                            ),
                            html.Div(
                                ui_utils.get_default_nodes(),
                                id="node-row",
                                className="node-container",
                            ),
                            html.Div(
                                [
                                    html.Span(className="legend-swatch spot"),
                                    "Spot-market pool",
                                    html.Span(className="legend-swatch other"),
                                    "Other / long tail",
                                    html.Span(
                                        "Colors follow each entity, so they stay put as you filter.",
                                        className="legend-hint",
                                    ),
                                ],
                                className="sankey-legend",
                            ),
                            dcc.Loading(
                                dcc.Graph(
                                    id="sankey-diagram-div",
                                    config=GRAPH_CONFIG,
                                    style={"height": "560px"},
                                ),
                                type="dot",
                                color="#257de0",
                                delay_show=300,
                            ),
                        ],
                        className="panel sankey-card",
                    ),
                ],
                className="main-col top-col",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            chart_card(
                                "Supply outlook",
                                "trend-subtitle",
                                "trend-chart",
                                240,
                                extra_class="span-2",
                            ),
                            chart_card(
                                "Product mix",
                                "product-subtitle",
                                "product-chart",
                                240,
                            ),
                            chart_card(
                                "Top source countries",
                                "country-subtitle",
                                "country-chart",
                                240,
                            ),
                        ],
                        className="chart-grid",
                    ),
                    html.Div(
                        [
                            DashIconify(icon="tabler:info-circle", width=14),
                            html.Span(
                                f"Illustrative forecast data ({DEFAULT_FORECAST_VERSION}). "
                                f"Volumes in {UNITS}. Resource-stage nodes include "
                                "spot-market offtake; everything downstream follows "
                                "contracted conversion supply."
                            ),
                        ],
                        className="footnote",
                    ),
                ],
                className="main-col bottom-col",
            ),
        ],
        className="page-grid",
    )


@callback(
    Output("node-row", "children"),
    Output("add-node-btn", "disabled"),
    Input("add-node-btn", "n_clicks"),
    Input({"type": "delete-single-node", "index": ALL}, "n_clicks"),
    State("node-row", "children"),
    prevent_initial_call=True,
)
def add_remove_node_selector_cards(add_node, delete_single_node, node_div):
    if ctx.triggered_id == "add-node-btn":
        node_div.append(
            # get id number of last node in the node_div to make the next node with that id + 1
            ui_utils.get_node_card(
                int(node_div[-1]["props"]["id"]["index"]) + 1, None
            )
        )
        if len(node_div) == 8:
            return node_div, True
        return node_div, False
    if ctx.triggered_id["type"] == "delete-single-node":
        # Adding a node registers a new delete button matching this ALL
        # pattern, which re-fires this callback with that button's n_clicks
        # still None (nobody clicked it) - ignore that phantom trigger
        # instead of treating it as a real delete.
        if not ctx.triggered[0]["value"]:
            return dash.no_update, dash.no_update
        node_to_remove = str(ctx.triggered_id["index"])
        current_nodes = [
            node_div[i]["props"]["id"]["index"]
            for i in range(0, len(node_div))
        ]
        # get index of node to delete and remove it from node_div
        node_div.pop(current_nodes.index(node_to_remove))
        return node_div, False
    return dash.no_update, False


@callback(
    Output("sankey-diagram-div", "figure"),
    Input({"type": "node-selector", "index": ALL}, "value"),
    Input({"type": "global-filters", "index": ALL}, "value"),
    Input("year-filter-selection", "value"),
    Input("view-top-data", "value"),
)
def update_sankey_diagram(nodes, filters, year, view_top):
    df = data_utils.get_supply_data(DEFAULT_FORECAST_VERSION)
    spot_df = data_utils.get_spot_data(DEFAULT_FORECAST_VERSION)
    # case: same node selected twice
    if len(set(nodes)) != len(nodes):
        return dash.no_update
    # case: a node has been added, but no selection has been made yet
    if not all(nodes):
        nodes = [node for node in nodes if node]
    df = data_utils.apply_filters(df, filters)
    df = df[[str(year)] + nodes]
    if view_top != "view_all":
        view_top = int(view_top)
    return chart_utils.generate_sankey(nodes, df, year, spot_df, view_top)


@callback(
    Output({"type": "node-selector", "index": MATCH}, "error"),
    Input({"type": "node-selector", "index": MATCH}, "value"),
    State({"type": "node-selector", "index": ALL}, "value"),
)
def select_value(new_node, nodes):
    node_already_selected = new_node is not None and nodes.count(new_node) >= 2
    return (
        "This node has already been selected!" if node_already_selected else ""
    )


def _pct(value, signed=False):
    if value is None:
        return "–"
    return f"{value:+.1%}" if signed else f"{value:.0%}"


@callback(
    Output("kpi-total-value", "children"),
    Output("kpi-total-note", "children"),
    Output("kpi-cagr-value", "children"),
    Output("kpi-cagr-note", "children"),
    Output("kpi-country-value", "children"),
    Output("kpi-country-note", "children"),
    Output("kpi-spot-value", "children"),
    Output("kpi-spot-note", "children"),
    Output("kpi-network-value", "children"),
    Output("kpi-network-note", "children"),
    Output("sankey-subtitle", "children"),
    Output("trend-chart", "figure"),
    Output("trend-subtitle", "children"),
    Output("product-chart", "figure"),
    Output("product-subtitle", "children"),
    Output("country-chart", "figure"),
    Output("country-subtitle", "children"),
    Input({"type": "global-filters", "index": ALL}, "value"),
    Input("year-filter-selection", "value"),
)
def update_summary(filters, year):
    df = data_utils.apply_filters(
        data_utils.get_supply_data(DEFAULT_FORECAST_VERSION), filters
    )
    k = data_utils.compute_kpis(df, year)
    n_filters = sum(1 for f in filters if f)
    scope = (
        f"{n_filters} filter{'s' if n_filters != 1 else ''} applied"
        if n_filters
        else "All suppliers"
    )

    yoy = (
        html.Span(
            [
                html.Span(
                    _pct(k["yoy"], signed=True),
                    className="delta up" if k["yoy"] >= 0 else "delta down",
                ),
                f" vs {k['prev_year']}",
            ]
        )
        if k["yoy"] is not None
        else "First forecast year"
    )
    non_spot = df[~df["Resource Company"].isin(data_utils.SPOT_MARKET_NODES)]
    return (
        f"{k['total']:,.1f}",
        [html.Span(UNITS, className="unit"), " · ", yoy],
        _pct(k["cagr"], signed=True) + " / yr" if k["cagr"] is not None else "–",
        f"CAGR {k['cagr_span']}",
        k["top_country"] or "–",
        f"{_pct(k['top_country_share'])} of mine-sourced supply"
        if k["top_country"]
        else "No mine-level supply",
        _pct(k["spot_share"]),
        "bought on the spot market",
        f"{k['mines']} mines",
        f"→ {k['converters']} converters",
        f"How {k['total']:,.1f} {UNITS} moves from source to product in {year} · {scope}",
        chart_utils.generate_trend(df, year),
        f"Total forecast supply, {UNITS} · {year} highlighted",
        chart_utils.generate_breakdown(df, year, "Product"),
        f"Share of {year} supply by product",
        chart_utils.generate_breakdown(non_spot, year, "Resource Country", top=5),
        f"Mine-sourced supply in {year} (excludes spot)",
    )
