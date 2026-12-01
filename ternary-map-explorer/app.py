import dash_ag_grid as dag
import pandas as pd
from dash import Dash, Input, Output, State, callback, ctx, dcc, html, no_update

import figures
from data import OPERATORS, YEAR_RANGE, wells
from why_plotly import add_why_plotly, header_buttons

app = Dash(__name__, title="Ternary Map Explorer")
server = app.server

GRAPH_CONFIG = {"displaylogo": False, "responsive": True}
LAYERS = ["Wells", "Rock types"]
FIRST_YEAR, LAST_YEAR = YEAR_RANGE
PLAY_STEP = 2  # years per animation frame
ALL_MEDIAN = wells["cum_mmcf"].median()
ALL_GAS = wells["cum_mmcf"].sum()
MINERALS = [("Quartz", "quartz"), ("Carbonate", "carbonate"), ("Clay", "clay")]

GRID_COLUMNS = [
    {"field": "well_id", "headerName": "Well", "width": 100, "pinned": "left"},
    {"field": "operator", "headerName": "Operator", "flex": 2, "minWidth": 200},
    {"field": "formation", "headerName": "Formation", "flex": 1, "minWidth": 150},
    {"field": "lithofacies", "headerName": "Lithofacies", "flex": 2, "minWidth": 230},
    {"field": "completed", "headerName": "Completed", "width": 120},
    {"field": "Quartz", "headerName": "Quartz %", "width": 110},
    {"field": "Carbonate", "headerName": "Carbonate %", "width": 125},
    {"field": "Clay", "headerName": "Clay %", "width": 100},
    {
        "field": "cum_mmcf",
        "headerName": "Cum. gas (MMcf)",
        "width": 150,
        "sort": "desc",
        "valueFormatter": {"function": "d3.format(',.1f')(params.value)"},
    },
]


def card(title, child, hint=None, class_name=""):
    return html.Div(
        className=f"card chart-card {class_name}",
        children=[
            html.Div(
                [html.Div(title, className="card-title"), html.Span(hint) if hint else None],
                className="card-head",
            ),
            child,
        ],
    )


def graph(graph_id, height=320, **config):
    return dcc.Graph(
        id=graph_id, config={**GRAPH_CONFIG, **config}, style={"height": f"{height}px"}
    )


def toolbar_item(label, control, class_name=""):
    return html.Div([html.Label(label), control], className=f"toolbar-item {class_name}")


def stat(label, value, sub, visual=None):
    return html.Div(
        className="stat",
        children=[
            html.Div(label, className="stat-label"),
            html.Div(value, className="stat-value"),
            visual,
            html.Div(sub, className="stat-sub"),
        ],
    )


def meter(share):
    """Thin progress bar, share in 0..1."""
    return html.Div(
        html.Div(className="meter-fill", style={"width": f"{max(share, 0.01) * 100:.1f}%"}),
        className="meter",
    )


def composition_bar(quartz, carbonate, clay, labels=True):
    parts = zip(MINERALS, (quartz, carbonate, clay))
    return html.Div(
        [
            html.Div(
                f"{value:.0f}" if labels and value >= 12 else "",
                className=f"comp-seg comp-{key}",
                style={"flexGrow": max(value, 0.01)},
                title=f"{name} {value:.0f}%",
            )
            for (name, key), value in parts
        ],
        className="comp-bar",
    )


def comp_legend():
    return html.Span(
        [
            html.Span([html.I(className=f"comp-dot comp-{key}"), name])
            for name, key in MINERALS
        ],
        className="comp-legend",
    )


app.layout = html.Div(
    className="app-shell",
    children=[
        html.Header(
            className="hero",
            children=[
                html.Div(
                    className="hero-top",
                    children=[
                        html.Div(
                            [
                                html.Div("Devonian shale · eastern Kentucky", className="eyebrow"),
                                html.H1("Ternary Map Explorer", className="app-title"),
                                html.Div(
                                    "Where do the best gas wells sit, on the map and in "
                                    "mineral space? Filter, select and replay "
                                    f"{len(wells)} wells drilled {FIRST_YEAR}–{LAST_YEAR}.",
                                    className="subtitle",
                                ),
                            ],
                            className="header-titles",
                        ),
                        html.Div(
                            header_buttons("ternary-map-explorer", className="header-btn"),
                            className="header-actions",
                        ),
                    ],
                ),
                html.Div(id="stats", className="stat-row"),
            ],
        ),
        html.Div(
            className="toolbar-wrap",
            children=html.Div(
                className="toolbar",
                children=[
                    toolbar_item(
                        "Operators",
                        dcc.Dropdown(
                            id="operator-select",
                            options=OPERATORS,
                            multi=True,
                            placeholder="All operators",
                        ),
                        "operators",
                    ),
                    toolbar_item(
                        "Color wells by",
                        dcc.RadioItems(
                            id="color-by",
                            options=[
                                {"label": label, "value": value}
                                for value, label in figures.COLOR_MODES.items()
                            ],
                            value="formation",
                            inline=True,
                            className="segmented",
                        ),
                    ),
                    toolbar_item(
                        "Ternary layers",
                        dcc.Checklist(
                            id="layer-select",
                            options=LAYERS,
                            value=LAYERS,
                            inline=True,
                            className="pill-checklist",
                        ),
                    ),
                    html.Div(
                        className="toolbar-item timeline",
                        children=[
                            html.Label(
                                ["Drilled through ", html.B(id="year-label", children=LAST_YEAR)]
                            ),
                            html.Div(
                                className="timeline-row",
                                children=[
                                    html.Button(
                                        "▶", id="play", className="play-button", title="Replay drilling history"
                                    ),
                                    html.Div(
                                        dcc.Slider(
                                            id="year-slider",
                                            min=FIRST_YEAR,
                                            max=LAST_YEAR,
                                            step=1,
                                            value=LAST_YEAR,
                                            marks={
                                                y: str(y)
                                                for y in range(1930, LAST_YEAR + 1, 20)
                                            },
                                            updatemode="drag",
                                        ),
                                        className="timeline-slider",
                                    ),
                                ],
                            ),
                        ],
                    ),
                    html.Div(
                        className="toolbar-end",
                        children=[
                            html.Div(id="selection-status", className="selection-status"),
                            html.Button(
                                "Clear selection",
                                id="clear-selection",
                                className="clear-button",
                            ),
                        ],
                    ),
                ],
            ),
        ),
        html.Main(
            className="explorer-page",
            children=[
                html.Div(
                    className="chart-grid",
                    children=[
                        card(
                            "Well locations",
                            graph("well-map", height=440),
                            "Size = lifetime gas · lasso a group or click one well",
                            "accent-map",
                        ),
                        card(
                            "Shale mineralogy",
                            graph("ternary-map", height=440),
                            "Each dot is a well; shaded regions are lithofacies",
                            "accent-ternary",
                        ),
                        card(
                            "Lifetime gas by lithofacies",
                            graph("litho-gas", height=340, displayModeBar=False),
                            "Tick = median, band = middle 50% of wells · click a row to select it",
                        ),
                        card(
                            "Wells by formation",
                            graph("form-by-bar", height=340, displayModeBar=False),
                            "Click a bar to select its wells",
                        ),
                        card(
                            "Annual gas production",
                            graph("production-fig", height=320, displayModeBar=False),
                            "Thin lines are individual wells; bold lines are the "
                            "median by formation",
                            "wide",
                        ),
                    ],
                ),
                card(
                    "Wells",
                    dag.AgGrid(
                        id="well-table",
                        columnDefs=GRID_COLUMNS,
                        defaultColDef={"sortable": True, "resizable": True},
                        getRowId="params.data.well_id",
                        dashGridOptions={
                            "animateRows": True,
                            "rowHeight": 34,
                            "headerHeight": 36,
                        },
                        style={"height": "320px"},
                    ),
                    "Click a row to open the well spotlight",
                    "table-card",
                ),
                html.Footer(
                    [
                        "Data: ",
                        html.A(
                            "Kentucky Geological Survey",
                            href="http://www.uky.edu/KGS/emsweb/kyogfaq/kyogfaq10.html",
                            target="_blank",
                        ),
                        " — historical production of selected Devonian Ohio Shale wells.",
                    ],
                    className="footer",
                ),
            ],
        ),
        html.Aside(
            id="spotlight",
            className="spotlight",
            children=[
                html.Button("×", id="spotlight-close", className="spotlight-close", title="Close"),
                html.Div(id="spotlight-body"),
            ],
        ),
        dcc.Interval(id="play-timer", interval=450, disabled=True),
        dcc.Store(id="selected-wells"),
    ],
)
add_why_plotly(app, "ternary-map-explorer", floating=False)


def wells_in_view(operators, year=LAST_YEAR):
    dff = wells
    if operators:
        dff = dff[dff["operator"].isin(operators)]
    if year < LAST_YEAR:
        # Wells with no completion date only appear once the timeline is complete
        dff = dff[dff["completed"].fillna(LAST_YEAR + 1) <= year]
    return dff


def well_ids_from_points(selection):
    """Well IDs from a map or ternary selectedData payload. Rock-type traces
    carry no customdata, so they drop out."""
    ids = []
    for point in (selection or {}).get("points", []):
        customdata = point.get("customdata")
        if customdata is None:
            continue
        well_id = customdata[0] if isinstance(customdata, list) else customdata
        ids.append(int(well_id))
    return sorted(set(ids)) or None


@callback(
    Output("year-slider", "value"),
    Output("play-timer", "disabled"),
    Output("play", "children"),
    Input("play", "n_clicks"),
    Input("play-timer", "n_intervals"),
    State("year-slider", "value"),
    State("play-timer", "disabled"),
    prevent_initial_call=True,
)
def play_timeline(_, __, year, paused):
    if ctx.triggered_id == "play":
        if not paused:
            return no_update, True, "▶"
        # Start from the beginning if the timeline has already finished
        start = FIRST_YEAR if year >= LAST_YEAR else year
        return start, False, "❚❚"
    year = min(year + PLAY_STEP, LAST_YEAR)
    if year >= LAST_YEAR:
        return year, True, "▶"
    return year, no_update, no_update


@callback(
    Output("selected-wells", "data"),
    Input("well-map", "selectedData"),
    Input("ternary-map", "selectedData"),
    Input("form-by-bar", "clickData"),
    Input("litho-gas", "clickData"),
    Input("well-table", "cellClicked"),
    Input("clear-selection", "n_clicks"),
    Input("spotlight-close", "n_clicks"),
    Input("operator-select", "value"),
    State("year-slider", "value"),
    State("selected-wells", "data"),
    prevent_initial_call=True,
)
def update_selection(
    map_selection, ternary_selection, bar_click, litho_click, cell, _, __, operators, year, current
):
    source = ctx.triggered_id
    if source == "well-map":
        return well_ids_from_points(map_selection)
    if source == "ternary-map":
        return well_ids_from_points(ternary_selection)
    if source == "well-table" and cell:
        ids = [int(cell["rowId"])]
        return None if ids == current else ids
    clicks = {"form-by-bar": (bar_click, "formation"), "litho-gas": (litho_click, "lithofacies")}
    if source in clicks and clicks[source][0]:
        click, column = clicks[source]
        dff = wells_in_view(operators, year)
        value = click["points"][0]["y"]
        ids = sorted(dff.loc[dff[column] == value, "well_id"].tolist())
        # Clicking the row that is already selected clears it
        return None if ids == current else ids
    return None


def build_stats(dff, focus, selected):
    if focus.empty:
        return [stat("Wells", "0", "nothing matches the filters", meter(0))]

    median = focus["cum_mmcf"].median()
    delta = median / ALL_MEDIAN - 1
    gas = focus["cum_mmcf"].sum()
    composition = focus[["Quartz", "Carbonate", "Clay"]].mean()
    return [
        stat(
            "Wells",
            [f"{len(focus):,}", html.Small(f" / {len(wells)}")],
            "selected" if selected is not None else "in view",
            meter(len(focus) / len(wells)),
        ),
        stat(
            "Median well",
            [f"{median:,.0f}", html.Small(" MMcf")],
            [html.Span("●", className="delta flat"), " the all-wells median"]
            if abs(delta) < 0.005
            else [
                html.Span(
                    f"{'▲' if delta > 0 else '▼'} {abs(delta):.0%}",
                    className="delta up" if delta > 0 else "delta down",
                ),
                f" vs all-wells median of {ALL_MEDIAN:,.0f}",
            ],
        ),
        stat(
            "Mean composition",
            composition_bar(*composition),
            comp_legend(),
        ),
        stat(
            "Lifetime gas",
            [f"{gas / 1_000:,.1f}", html.Small(" Bcf")],
            f"{gas / ALL_GAS:.0%} of all production in the dataset",
            meter(gas / ALL_GAS),
        ),
    ]


def build_spotlight(well_id):
    well = wells.set_index("well_id").loc[well_id]
    rank = (wells["cum_mmcf"] > well["cum_mmcf"]).sum() + 1
    beats = (wells["cum_mmcf"] < well["cum_mmcf"]).mean()
    strong = beats >= 0.5
    tag = (
        f"Top {max(1 - beats, 0.01):.0%} producer"
        if strong
        else f"Bottom {max(beats, 0.01):.0%} producer"
    )
    facts = [
        ("Operator", well["operator"]),
        ("Formation", well["formation"]),
        ("Completed", "—" if pd.isna(well["completed"]) else int(well["completed"])),
        ("Location", f"{well['lat']:.3f}°N, {abs(well['lon']):.3f}°W"),
    ]
    return [
        html.Div("Well spotlight", className="eyebrow"),
        html.H2(f"Well {well_id}", className="spotlight-title"),
        html.Span(well["lithofacies"], className="chip"),
        html.Div(
            className="spotlight-kpi",
            children=[
                html.Div(
                    [f"{well['cum_mmcf']:,.1f}", html.Small(" MMcf")], className="stat-value"
                ),
                html.Div(
                    [html.Span(tag, className="delta up" if strong else "delta down"),
                     f" · #{rank} of {len(wells)}"],
                    className="stat-sub",
                ),
            ],
        ),
        html.Div("Composition", className="spotlight-label"),
        composition_bar(well["Quartz"], well["Carbonate"], well["Clay"]),
        comp_legend(),
        html.Div("Annual production", className="spotlight-label"),
        dcc.Graph(
            figure=figures.well_sparkline(well_id),
            config={"displayModeBar": False},
            style={"height": "150px"},
        ),
        html.Dl(
            [item for label, value in facts for item in (html.Dt(label), html.Dd(value))],
            className="facts",
        ),
    ]


@callback(
    Output("well-map", "figure"),
    Output("ternary-map", "figure"),
    Output("form-by-bar", "figure"),
    Output("production-fig", "figure"),
    Output("litho-gas", "figure"),
    Output("stats", "children"),
    Output("well-table", "rowData"),
    Output("selection-status", "children"),
    Output("clear-selection", "disabled"),
    Output("year-label", "children"),
    Output("spotlight", "className"),
    Output("spotlight-body", "children"),
    Input("operator-select", "value"),
    Input("layer-select", "value"),
    Input("selected-wells", "data"),
    Input("color-by", "value"),
    Input("year-slider", "value"),
)
def render(operators, layers, selected_ids, color_by, year):
    dff = wells_in_view(operators, year)
    selected = None
    if selected_ids is not None:
        selected = set(selected_ids) & set(dff["well_id"])
    focus = dff if selected is None else dff[dff["well_id"].isin(selected)]

    if selected is None:
        status = [html.B(len(dff)), " wells in view"]
    else:
        status = [html.B(len(focus)), f" of {len(dff)} selected"]

    spotlight_open = selected is not None and len(selected) == 1
    return (
        figures.well_map(dff, selected, color_by),
        figures.ternary(
            dff,
            selected,
            show_wells="Wells" in layers,
            show_rock_types="Rock types" in layers,
            color_by=color_by,
        ),
        figures.formation_bar(dff, selected),
        figures.production_lines(dff, selected, year if year < LAST_YEAR else None),
        figures.lithofacies_gas(dff, selected),
        build_stats(dff, focus, selected),
        focus.to_dict("records"),
        status,
        selected is None,
        year,
        "spotlight is-open" if spotlight_open else "spotlight",
        build_spotlight(next(iter(selected))) if spotlight_open else no_update,
    )


if __name__ == "__main__":
    app.run(debug=True)
