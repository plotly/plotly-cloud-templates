import dash_mantine_components as dmc
from dash import ALL, Input, Output, State, callback, ctx, html
from dash_iconify import DashIconify

from constants import DEFAULT_SANKEY_NODES
from utils import data_utils


def section_label(text):
    return html.Div(text, className="section-label")


def panel_header(title, subtitle=None, icon=None):
    return html.Div(
        [
            html.Div(
                [
                    DashIconify(icon=icon, width=18, className="panel-icon")
                    if icon
                    else None,
                    html.Span(title, className="panel-title"),
                ],
                className="panel-title-row",
            ),
            html.Div(subtitle, className="panel-subtitle") if subtitle else None,
        ],
        className="panel-header",
    )


def kpi_card(id_, label, icon):
    return html.Div(
        [
            html.Div(
                [
                    DashIconify(icon=icon, width=16),
                    html.Span(label),
                ],
                className="kpi-label",
            ),
            html.Div("–", id=f"kpi-{id_}-value", className="kpi-value"),
            html.Div("", id=f"kpi-{id_}-note", className="kpi-note"),
        ],
        className="kpi-card",
    )


def kpi_row():
    return html.Div(
        [
            kpi_card("total", "Total supply", "tabler:bolt"),
            kpi_card("cagr", "Growth outlook", "tabler:trending-up"),
            kpi_card("country", "Top source country", "tabler:world"),
            kpi_card("spot", "Spot-market reliance", "tabler:arrows-shuffle"),
            kpi_card("network", "Active network", "tabler:building-factory-2"),
        ],
        className="kpi-row",
    )


def sidebar_controls_supply_sankey(df, filter_values):
    years = data_utils.get_year_dropdown_vals(df)
    return html.Div(
        [
            panel_header(
                "Controls",
                "Scope the network before you trace it",
                icon="tabler:adjustments-horizontal",
            ),
            html.Div(
                [
                    section_label("View"),
                    dmc.Select(
                        label="Forecast year",
                        value=years[0],
                        data=[{"value": year, "label": year} for year in years],
                        leftSection=DashIconify(icon="tabler:calendar", width=16),
                        id="year-filter-selection",
                    ),
                    dmc.Select(
                        label="Nodes per stage",
                        description="Smaller flows roll up into “Other”",
                        placeholder="Select...",
                        value=data_utils.get_top_x_values()[0]["value"],
                        data=data_utils.get_top_x_values(),
                        leftSection=DashIconify(icon="tabler:list-numbers", width=16),
                        id="view-top-data",
                    ),
                    section_label("Filters"),
                    *generate_filter_controls(df, filter_values),
                    dmc.Button(
                        "Clear filters",
                        variant="light",
                        color="gray",
                        fullWidth=True,
                        leftSection=DashIconify(icon="tabler:filter-off", width=16),
                        id="clear-node-filters-btn",
                    ),
                ],
                className="sidebar-body",
            ),
        ],
        className="sidebar panel",
    )


def generate_filter_controls(df, filter_values):
    return [
        dmc.MultiSelect(
            label=label,
            placeholder="All",
            data=data_utils.get_filter_dropdown_vals(df, column),
            searchable=True,
            clearable=True,
            hidePickedOptions=True,
            maxDropdownHeight=220,
            id={"type": "global-filters", "index": column},
        )
        for label, column in filter_values.items()
    ]


def get_node_card(node_nb, value):
    # Cant delete first 2 nodes, only add "X" on third node and up.
    delete_icon = (
        []
        if node_nb == 1 or node_nb == 2
        else [
            dmc.ActionIcon(
                DashIconify(icon="tabler:x", width=14),
                variant="subtle",
                color="gray",
                size="sm",
                **{"aria-label": "Remove this stage"},
                id={
                    "type": "delete-single-node",
                    "index": f"{node_nb}",
                },
            )
        ]
    )
    # Wrapped in a plain html.Div (rather than putting id/className directly
    # on a dmc component) because a stable `key` is needed here, and html.Div
    # accepts one. Without it, React reconciles this list by position instead
    # of identity: deleting a middle card then recycles a DOM node (and any
    # stuck focus/CSS state) onto the wrong card instead of removing it.
    return html.Div(
        [
            html.Div(
                [
                    html.Span(
                        "Source" if node_nb == 1 else "Stage",
                        className="node-step",
                    ),
                    *delete_icon,
                ],
                className="node-card-head",
            ),
            dmc.Select(
                placeholder="Select a dimension...",
                data=data_utils.get_node_dropdown_vals(node_nb == 1),
                value=value,
                comboboxProps={"position": "bottom", "zIndex": 1000},
                maxDropdownHeight=200,
                size="sm",
                id={
                    "type": "node-selector",
                    "index": f"{node_nb}",
                },
            ),
        ],
        className="node-card",
        key=f"node-card-{node_nb}",
        id={
            "type": "node-card",
            "index": f"{node_nb}",
        },
    )


def get_default_nodes():
    return [
        get_node_card(i + 1, value)
        for i, value in enumerate(DEFAULT_SANKEY_NODES)
    ]


@callback(
    Output({"type": "global-filters", "index": ALL}, "value"),
    Input("clear-node-filters-btn", "n_clicks"),
    State({"type": "global-filters", "index": ALL}, "value"),
    prevent_initial_call=True,
)
def clear_node_and_filter_selections(n_clicks_filter, filters):
    return [[]] * len(ctx.args_grouping[1])
