"""US Opioid Epidemic: county-level drug-poisoning death rates, 1999-2015."""

import dash_mantine_components as dmc
from dash import (Dash, Input, Output, State, ctx, dcc, html, no_update, Patch)
from dash_iconify import DashIconify

import data
import figures
from theme import BAND_COLORS, CATEGORICAL, FONT
from why_plotly import add_why_plotly, header_buttons

APP_DIR = "opioid-epidemic"
DEFAULT_YEAR = data.YEARS[-1]
DEFAULT_COUNTIES = ["54039", "32003", "25025", "17031", "48201"]
MAX_COUNTIES = 8

app = Dash(
    __name__,
    title="US Opioid Epidemic",
    external_stylesheets=[
        "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap"
    ],
)
server = app.server

GEOJSON_URL = app.get_asset_url("us_counties.geojson")

THEME = {
    "fontFamily": FONT,
    "headings": {"fontFamily": FONT},
    "primaryColor": "teal",
    "defaultRadius": "md",
}

GRAPH_CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"]}
MAP_CONFIG = {"displaylogo": False, "scrollZoom": True}


def icon(name, size=18, **kw):
    return DashIconify(icon=name, width=size, **kw)


def card(children, **kw):
    return dmc.Paper(children, withBorder=True, radius="lg", p="md", className="card", **kw)


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

header = dmc.AppShellHeader(
    dmc.Group(
        [
            dmc.Group(
                [
                    dmc.ThemeIcon(icon("tabler:pill", 20), size=36, radius="md", variant="light"),
                    dmc.Stack(
                        [
                            dmc.Title("US Opioid Epidemic", order=4, className="app-title"),
                            dmc.Text("Drug-poisoning death rates by county, 1999–2015",
                                     size="xs", className="app-subtitle", visibleFrom="sm"),
                        ],
                        gap=0,
                    ),
                ],
                gap="sm",
                wrap="nowrap",
            ),
            dmc.Group(
                [
                    dmc.ActionIcon(icon("tabler:sun", 18), id="scheme-toggle", variant="default",
                                   size=36, radius="md", n_clicks=0, **{"aria-label": "Toggle light / dark"}),
                    *header_buttons(APP_DIR, className="header-btn"),
                ],
                gap="xs",
                wrap="nowrap",
            ),
        ],
        justify="space-between",
        h="100%",
        px="md",
        wrap="nowrap",
    ),
    className="app-header",
)

controls = card(
    dmc.Grid(
        [
            dmc.GridCol(
                dmc.Group(
                    [
                        dmc.ActionIcon(icon("tabler:player-play-filled", 16), id="play", size=36,
                                       radius="xl", variant="filled", n_clicks=0,
                                       **{"aria-label": "Play animation"}),
                        dmc.Stack(
                            [
                                dmc.Group(
                                    [
                                        dmc.Text("Year", size="xs", fw=600, c="dimmed", tt="uppercase"),
                                        dmc.Badge(str(DEFAULT_YEAR), id="year-badge", variant="light",
                                                  size="lg", radius="sm"),
                                    ],
                                    justify="space-between",
                                ),
                                dmc.Slider(
                                    id="year",
                                    min=data.YEARS[0],
                                    max=data.YEARS[-1],
                                    step=1,
                                    value=DEFAULT_YEAR,
                                    marks=[{"value": y, "label": f"’{str(y)[2:]}"} for y in data.YEARS[::2]],
                                    label=None,
                                    updatemode="drag",
                                    size="sm",
                                ),
                            ],
                            gap=6,
                            style={"flex": 1},
                            pb="md",
                        ),
                    ],
                    wrap="nowrap",
                    align="center",
                ),
                span={"base": 12, "md": 8},
            ),
            dmc.GridCol(
                dmc.Select(
                    id="state",
                    label="Focus on a state",
                    placeholder="All states (contiguous US)",
                    data=[{"value": s, "label": data.STATE_NAMES[s]} for s in data.STATES],
                    clearable=True,
                    searchable=True,
                    leftSection=icon("tabler:map-pin", 16),
                ),
                span={"base": 12, "md": 4},
            ),
        ],
        align="center",
        gutter="lg",
    ),
)


def kpi(id_, label, tooltip):
    return card(
        dmc.Stack(
            [
                dmc.Group(
                    [
                        dmc.Text(label, size="xs", fw=600, c="dimmed", tt="uppercase"),
                        dmc.Tooltip(icon("tabler:info-circle", 14, color="gray"), label=tooltip,
                                    multiline=True, w=260, withArrow=True),
                    ],
                    justify="space-between",
                    wrap="nowrap",
                ),
                html.Div(id=f"{id_}-value", className="kpi-value"),
                html.Div(id=f"{id_}-delta"),
            ],
            gap=4,
        )
    )


kpis = dmc.SimpleGrid(
    [
        kpi("kpi-deaths", "Reported deaths",
            "Sum of CDC WONDER drug-poisoning deaths. Counties with fewer than 10 deaths are "
            "suppressed, so this undercounts rural areas."),
        kpi("kpi-rate", "Avg. death rate",
            "Population-weighted average of the modeled county rate ranges (midpoints), "
            "age-adjusted, per 100,000 people."),
        kpi("kpi-high", "Counties over 20 / 100k",
            "Counties whose modeled age-adjusted rate is above 20 deaths per 100,000."),
        kpi("kpi-share", "Share of counties over 20",
            "Share of counties in view above 20 deaths per 100,000."),
    ],
    cols={"base": 2, "lg": 4},
    spacing={"base": "sm", "sm": "md"},
)

map_card = card(
    [
        dmc.Group(
            [
                dmc.Stack(
                    [
                        dmc.Text(id="map-title", fw=600),
                        dmc.Text("Draw around counties to compare them, or click one to add or remove it. "
                                 "Scroll to zoom; switch to pan in the toolbar.", size="xs", c="dimmed"),
                    ],
                    gap=0,
                ),
            ],
            justify="space-between",
            mb="xs",
        ),
        dcc.Graph(id="map", config=MAP_CONFIG, className="map-graph",
                  figure=figures.map_figure(DEFAULT_YEAR, None, "dark", DEFAULT_COUNTIES, GEOJSON_URL)),
    ],
    h="100%",
)

detail_card = card(
    [
        dmc.Group(
            [
                dmc.Text("Compare counties", fw=600),
                dmc.Group(
                    [
                        dmc.Button("Top in view", id="top-btn", size="compact-sm", variant="light",
                                   leftSection=icon("tabler:flame", 14)),
                        dmc.Button("Clear", id="clear-btn", size="compact-sm", variant="subtle", color="gray"),
                    ],
                    gap=6,
                ),
            ],
            justify="space-between",
            mb="xs",
        ),
        dmc.MultiSelect(
            id="counties",
            data=[{"value": f, "label": n} for f, n in data.COUNTY_NAME.items()],
            value=DEFAULT_COUNTIES,
            searchable=True,
            clearable=True,
            maxValues=MAX_COUNTIES,
            limit=40,
            placeholder="Search counties…",
            leftSection=icon("tabler:search", 16),
            hidePickedOptions=True,
            mb="sm",
        ),
        dmc.Tabs(
            [
                dmc.TabsList(
                    [
                        dmc.TabsTab("Trend", value="trend", leftSection=icon("tabler:chart-line", 15)),
                        dmc.TabsTab("Compare", value="compare", leftSection=icon("tabler:chart-bar", 15)),
                        dmc.TabsTab("Overview", value="overview", leftSection=icon("tabler:chart-area", 15)),
                        dmc.TabsTab("Table", value="table", leftSection=icon("tabler:table", 15)),
                    ],
                    grow=True,
                ),
                dmc.TabsPanel(
                    [
                        dmc.SegmentedControl(
                            id="metric",
                            data=[{"value": "rate", "label": "Modeled rate"},
                                  {"value": "deaths", "label": "Reported deaths"}],
                            value="rate",
                            size="xs",
                            mt="sm",
                        ),
                        dcc.Graph(id="trend", config=GRAPH_CONFIG, className="side-graph"),
                    ],
                    value="trend",
                ),
                dmc.TabsPanel(dcc.Graph(id="compare", config=GRAPH_CONFIG, className="side-graph tall"),
                              value="compare"),
                dmc.TabsPanel(
                    [
                        dmc.Text(id="overview-title", size="sm", c="dimmed", mt="sm"),
                        dcc.Graph(id="overview", config=GRAPH_CONFIG, className="side-graph"),
                    ],
                    value="overview",
                ),
                dmc.TabsPanel(
                    [
                        dmc.Group(
                            [
                                dmc.Text(id="table-caption", size="sm", c="dimmed"),
                                dmc.Button("Download CSV", id="download-btn", size="compact-sm",
                                           variant="light", leftSection=icon("tabler:download", 14)),
                            ],
                            justify="space-between",
                            mt="sm",
                            mb="xs",
                        ),
                        dmc.ScrollArea(html.Div(id="table"), h=330, type="auto"),
                    ],
                    value="table",
                ),
            ],
            value="trend",
            id="tabs",
        ),
    ],
    h="100%",
)

footer = dmc.Text(
    [
        "Source: CDC / NCHS. Map shows modeled age-adjusted drug-poisoning death rates (ICD-10 X40–X44, "
        "X60–X64, X85, Y10–Y14) for the contiguous US. Reported deaths come from ",
        dmc.Anchor("CDC WONDER", href="https://wonder.cdc.gov/", target="_blank", size="xs"),
        ", where counts under 10 are suppressed. Inspired by the CDC's ",
        dmc.Anchor("drug poisoning mortality dashboard",
                   href="https://www.cdc.gov/nchs/data-visualization/drug-poisoning-mortality/",
                   target="_blank", size="xs"),
        ".",
    ],
    size="xs",
    c="dimmed",
    mt="md",
)

app.layout = dmc.MantineProvider(
    [
        dcc.Store(id="scheme", data="dark"),
        dcc.Interval(id="ticker", interval=900, disabled=True),
        dcc.Download(id="download"),
        dmc.AppShell(
            [
                header,
                dmc.AppShellMain(
                    dmc.Container(
                        dmc.Stack(
                            [
                                controls,
                                kpis,
                                dmc.Grid(
                                    [
                                        dmc.GridCol(map_card, span={"base": 12, "lg": 7}),
                                        dmc.GridCol(detail_card, span={"base": 12, "lg": 5}),
                                    ],
                                    gutter="md",
                                ),
                                footer,
                            ],
                            gap="md",
                        ),
                        size="xl",
                        py="md",
                        px={"base": "sm", "sm": "md"},
                    )
                ),
            ],
            header={"height": 60},
            padding=0,
        ),
    ],
    id="provider",
    theme=THEME,
    forceColorScheme="dark",
)
add_why_plotly(app, APP_DIR, floating=False)


# ---------------------------------------------------------------------------
# Callbacks
# ---------------------------------------------------------------------------

@app.callback(
    Output("scheme", "data"),
    Output("provider", "forceColorScheme"),
    Output("scheme-toggle", "children"),
    Input("scheme-toggle", "n_clicks"),
    State("scheme", "data"),
    prevent_initial_call=True,
)
def toggle_scheme(_, scheme):
    new = "dark" if scheme == "light" else "light"
    return new, new, icon("tabler:sun" if new == "dark" else "tabler:moon", 18)


@app.callback(
    Output("ticker", "disabled"),
    Output("play", "children"),
    Output("year", "value", allow_duplicate=True),
    Input("play", "n_clicks"),
    State("ticker", "disabled"),
    State("year", "value"),
    prevent_initial_call=True,
)
def toggle_play(_, disabled, year):
    if disabled:  # start playing; rewind if already at the end
        start = data.YEARS[0] if year >= data.YEARS[-1] else no_update
        return False, icon("tabler:player-pause-filled", 16), start
    return True, icon("tabler:player-play-filled", 16), no_update


@app.callback(
    Output("year", "value"),
    Output("ticker", "disabled", allow_duplicate=True),
    Output("play", "children", allow_duplicate=True),
    Input("ticker", "n_intervals"),
    State("year", "value"),
    prevent_initial_call=True,
)
def tick(_, year):
    nxt = year + 1
    if nxt >= data.YEARS[-1]:
        return data.YEARS[-1], True, icon("tabler:player-play-filled", 16)
    return nxt, no_update, no_update


@app.callback(Output("year-badge", "children"), Input("year", "value"))
def year_badge(year):
    return str(year)


@app.callback(
    Output("counties", "value"),
    Output("map", "clickData"),
    Input("map", "clickData"),
    Input("map", "selectedData"),
    Input("top-btn", "n_clicks"),
    Input("clear-btn", "n_clicks"),
    State("counties", "value"),
    State("year", "value"),
    State("state", "value"),
    prevent_initial_call=True,
)
def update_selection(click, selected, _top, _clear, current, year, state):
    current = list(current or [])
    trigger = ctx.triggered_id
    prop = ctx.triggered[0]["prop_id"] if ctx.triggered else ""
    if trigger == "clear-btn":
        return [], None
    if trigger == "top-btn":
        return data.top_counties(year, state, MAX_COUNTIES), None
    if prop == "map.clickData" and click:
        fips = click["points"][0]["location"]
        if fips in current:
            current.remove(fips)
        elif len(current) < MAX_COUNTIES:
            current.append(fips)
        else:
            current = current[1:] + [fips]
        return current, None
    if prop == "map.selectedData" and selected and selected.get("points"):
        picked = {p["location"] for p in selected["points"]}
        df = data.year_frame(year)
        df = df[df["fips"].isin(picked)].sort_values(["band", "population"], ascending=False)
        return df["fips"].head(MAX_COUNTIES).tolist(), None
    return no_update, no_update


# Full map redraw only when the state or the color scheme changes ...
@app.callback(
    Output("map", "figure"),
    Input("state", "value"),
    Input("scheme", "data"),
    State("year", "value"),
    State("counties", "value"),
    prevent_initial_call=True,
)
def redraw_map(state, scheme, year, selected):
    return figures.map_figure(year, state, scheme, selected, GEOJSON_URL)


# ... year and selection changes patch the existing trace in place (smooth animation).
@app.callback(
    Output("map", "figure", allow_duplicate=True),
    Input("year", "value"),
    Input("counties", "value"),
    State("state", "value"),
    State("scheme", "data"),
    prevent_initial_call=True,
)
def patch_map(year, selected, state, scheme):
    fig = Patch()
    if ctx.triggered_id == "year":
        z, customdata = figures.map_arrays(year, state)
        fig["data"][0]["z"] = z
        fig["data"][0]["customdata"] = customdata
    order = figures.map_fips(state)
    fig["data"][0]["selectedpoints"] = figures.selected_points(order, selected)
    fig["data"][0]["marker"]["line"] = figures.outline(order, selected, scheme)
    return fig


def _delta(text, worse):
    color = "red" if worse else "teal"
    arrow = "tabler:trending-up" if worse else "tabler:trending-down"
    return dmc.Group(
        [icon(arrow, 16, color=f"var(--mantine-color-{color}-6)"),
         dmc.Text(text, size="xs", c="dimmed")],
        gap=4,
    )


@app.callback(
    Output("kpi-deaths-value", "children"),
    Output("kpi-deaths-delta", "children"),
    Output("kpi-rate-value", "children"),
    Output("kpi-rate-delta", "children"),
    Output("kpi-high-value", "children"),
    Output("kpi-high-delta", "children"),
    Output("kpi-share-value", "children"),
    Output("kpi-share-delta", "children"),
    Output("map-title", "children"),
    Input("year", "value"),
    Input("state", "value"),
)
def update_kpis(year, state):
    s = data.summary(year, state)
    first = data.YEARS[0]
    where = data.STATE_NAMES.get(state, "the contiguous US")
    change = s["deaths_change"]
    return (
        f"{s['deaths']:,.0f}",
        _delta(f"{change:+.0%} since {first}", change > 0) if change is not None
        else dmc.Text(f"No {first} baseline (counts suppressed)", size="xs", c="dimmed"),
        f"{s['weighted']:.1f}",
        _delta(f"{s['weighted_delta']:+.1f} per 100k since {first}", s["weighted_delta"] > 0),
        f"{s['high']:,}",
        _delta(f"{s['high_delta']:+,} counties since {first}", s["high_delta"] > 0),
        f"{s['high_share']:.0%}",
        dmc.Progress(value=s["high_share"] * 100, size="sm", radius="xl", mt=6, color="teal"),
        f"Modeled death rate by county, {where}, {year}",
    )


@app.callback(
    Output("trend", "figure"),
    Input("counties", "value"),
    Input("metric", "value"),
    Input("year", "value"),
    Input("scheme", "data"),
)
def update_trend(selected, metric, year, scheme):
    return figures.trend_figure(selected or [], metric, year, scheme)


@app.callback(
    Output("compare", "figure"),
    Input("counties", "value"),
    Input("year", "value"),
    Input("state", "value"),
    Input("scheme", "data"),
)
def update_compare(selected, year, state, scheme):
    return figures.compare_figure(selected or [], year, state, scheme)


@app.callback(
    Output("overview", "figure"),
    Output("overview-title", "children"),
    Input("state", "value"),
    Input("year", "value"),
    Input("scheme", "data"),
)
def update_overview(state, year, scheme):
    shares = data.band_shares(state)
    over20 = shares.loc[:, data.HIGH_BAND:].sum(axis=1)
    where = data.STATE_NAMES.get(state, "US")
    text = (f"Share of {where} counties above 20 deaths per 100k rose from "
            f"{over20.iloc[0]:.0%} in {data.YEARS[0]} to {over20.iloc[-1]:.0%} in {data.YEARS[-1]}.")
    return figures.bands_figure(state, year, scheme), text


@app.callback(
    Output("table", "children"),
    Output("table-caption", "children"),
    Input("counties", "value"),
    Input("year", "value"),
    Input("scheme", "data"),
)
def update_table(selected, year, scheme):
    selected = selected or []
    if not selected:
        return dmc.Text("No counties selected.", size="sm", c="dimmed", ta="center", py="xl"), ""
    df = data.table_rows(selected, year)
    slot = {f: CATEGORICAL[scheme][i] for i, f in enumerate(selected)}
    band_color = BAND_COLORS[scheme]

    def swatch(color):
        return html.Span(className="swatch", style={"background": color})

    rows = [
        dmc.TableTr(
            [
                dmc.TableTd(dmc.Group([swatch(slot[r.fips]), r.county], gap=8, wrap="nowrap")),
                dmc.TableTd(dmc.Group([swatch(band_color[int(r.band)]), r.rate_range], gap=6, wrap="nowrap")),
                dmc.TableTd(r.first_range if isinstance(r.first_range, str) else "–"),
                dmc.TableTd("<10" if r.deaths != r.deaths else f"{r.deaths:,.0f}", ta="right"),
                dmc.TableTd(f"{r.population:,.0f}", ta="right"),
            ]
        )
        for r in df.itertuples()
    ]
    table = dmc.Table(
        [
            dmc.TableThead(dmc.TableTr([
                dmc.TableTh("County"), dmc.TableTh(f"Rate {year}"), dmc.TableTh(f"Rate {data.YEARS[0]}"),
                dmc.TableTh("Deaths", ta="right"), dmc.TableTh("Population", ta="right"),
            ])),
            dmc.TableTbody(rows),
        ],
        striped=True,
        highlightOnHover=True,
        verticalSpacing="xs",
        fz="sm",
    )
    return table, f"{len(rows)} counties · {year} · rates per 100k, age-adjusted"


@app.callback(
    Output("download", "data"),
    Input("download-btn", "n_clicks"),
    State("counties", "value"),
    prevent_initial_call=True,
)
def download(_, selected):
    df = data.selection(selected or [])[
        ["fips", "county", "year", "rate_range", "population", "deaths", "reported_rate"]
    ].rename(columns={"rate_range": "modeled_rate_range", "reported_rate": "reported_age_adjusted_rate"})
    return dcc.send_data_frame(df.to_csv, "opioid_counties.csv", index=False)


if __name__ == "__main__":
    app.run(debug=True)
