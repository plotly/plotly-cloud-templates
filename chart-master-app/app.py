"""Plotly Chart Master — a Dash + Dash Mantine Components gallery that
renders one richly-configured figure for every available Plotly trace type,
plus the common chart variants built on top of them (line, area, Gantt,
dendrogram, …), all from synthetic data.

Layout: a single sticky sidebar lists every chart; clicking one swaps the
main pane to show that chart alone, filling the full viewport with no page
scroll.
"""

import dash
import dash_mantine_components as dmc
import plotly.graph_objects as go
from dash import ALL, Dash, Input, Output, State, ctx, dcc, html
from dash.exceptions import PreventUpdate
from dash_iconify import DashIconify

from src.logging_setup import LOG_FILE, get_logger
from src.registry import build_registry
from why_plotly import add_why_plotly

logger = get_logger()
logger.info("Starting Plotly Chart Master app build...")

REGISTRY = build_registry()
TOTAL = REGISTRY.ok_count + REGISTRY.error_count
CHARTS_BY_ID = {chart.id: chart for chart in REGISTRY.charts}
DEFAULT_CHART_ID = REGISTRY.charts[0].id

HEADER_HEIGHT = 66

dash._dash_renderer._set_react_version("18.2.0")

app = Dash(__name__, title="Plotly Chart Master", update_title=None)
server = app.server


def search_text_for(chart) -> str:
    return f"{chart.title} {chart.trace_type} {chart.category} {chart.description}".lower()


def to_fullpage_figure(fig: go.Figure) -> go.Figure:
    """Strip any fixed height so the figure autosizes to fill its container."""
    fig = go.Figure(fig)
    fig.update_layout(height=None, autosize=True)
    return fig


# --------------------------------------------------------------------------- #
# Header
# --------------------------------------------------------------------------- #

def build_header():
    return dmc.AppShellHeader(
        px="md",
        children=dmc.Group(
            h="100%",
            justify="space-between",
            wrap="nowrap",
            children=[
                dmc.Group(
                    gap="sm",
                    wrap="nowrap",
                    children=[
                        dmc.Burger(id="navbar-burger", size="sm", hiddenFrom="sm", opened=False),
                        dmc.ThemeIcon(
                            DashIconify(icon="tabler:chart-donut-3", width=22),
                            size=36, radius="md", variant="gradient",
                            gradient={"from": "violet", "to": "cyan", "deg": 135},
                        ),
                        dmc.Stack(
                            gap=0,
                            children=[
                                dmc.Text("Plotly Chart Master", fw=700, size="lg", lh=1.1),
                                dmc.Text(
                                    "Every Plotly trace type + common variants, one gallery",
                                    size="xs", c="dimmed", lh=1.1,
                                ),
                            ],
                        ),
                        dmc.Badge(
                            f"{REGISTRY.ok_count}/{TOTAL} charts rendered",
                            color="teal" if REGISTRY.error_count == 0 else "orange",
                            variant="light", size="lg", visibleFrom="sm",
                        ),
                    ],
                ),
                dmc.Group(
                    gap="sm",
                    wrap="nowrap",
                    children=[
                        dmc.TextInput(
                            id="search-input",
                            placeholder="Search charts, e.g. 'polar' or 'waterfall'…",
                            leftSection=DashIconify(icon="tabler:search", width=16),
                            radius="xl",
                            w={"base": 160, "sm": 280},
                        ),
                        dmc.Button(
                            "Build log",
                            id="open-log-btn",
                            variant="light",
                            color="gray",
                            radius="xl",
                            size="sm",
                            leftSection=DashIconify(icon="tabler:file-text", width=16),
                            visibleFrom="xs",
                        ),
                        dmc.Switch(
                            id="theme-switch",
                            size="md",
                            color="violet",
                            onLabel=DashIconify(icon="tabler:moon", width=14),
                            offLabel=DashIconify(icon="tabler:sun", width=14),
                        ),
                    ],
                ),
            ],
        ),
    )


# --------------------------------------------------------------------------- #
# Sidebar (sticky, one link per chart)
# --------------------------------------------------------------------------- #

def build_navbar():
    by_category = {}
    for chart in REGISTRY.charts:
        by_category.setdefault(chart.category, []).append(chart)

    accordion_items = []
    for category in REGISTRY.categories:
        charts = by_category[category]
        n_err = sum(1 for c in charts if c.error)
        accordion_items.append(
            dmc.AccordionItem(
                value=category,
                children=[
                    dmc.AccordionControl(
                        dmc.Group(
                            justify="space-between", wrap="nowrap", pr="xs",
                            children=[
                                dmc.Text(category, size="sm", fw=600),
                                dmc.Badge(
                                    str(len(charts)), size="sm", variant="light",
                                    color="red" if n_err else "violet", circle=True,
                                ),
                            ],
                        )
                    ),
                    dmc.AccordionPanel(
                        dmc.Stack(
                            gap=2,
                            children=[
                                dmc.NavLink(
                                    id={"type": "nav-link", "index": chart.id},
                                    label=chart.title,
                                    leftSection=DashIconify(
                                        icon="tabler:alert-triangle" if chart.error else "tabler:point-filled",
                                        width=13,
                                        color="red" if chart.error else "#7048e8",
                                    ),
                                    variant="light",
                                    active=chart.id == DEFAULT_CHART_ID,
                                    py=4,
                                    n_clicks=0,
                                    **{"data-search": search_text_for(chart)},
                                )
                                for chart in charts
                            ],
                        )
                    ),
                ],
            )
        )

    return dmc.AppShellNavbar(
        id="app-navbar",
        children=dmc.ScrollArea(
            h="100%",
            p="sm",
            children=[
                dmc.Text("Every trace type + variants", size="xs", fw=700, c="dimmed", tt="uppercase", mb=4),
                dmc.Accordion(
                    accordion_items,
                    multiple=True,
                    value=REGISTRY.categories,
                    chevronPosition="right",
                    variant="filled",
                ),
            ],
        ),
    )


# --------------------------------------------------------------------------- #
# Main content — one full-page, non-scrolling chart at a time
# --------------------------------------------------------------------------- #

def build_chart_view(chart):
    info_bar = dmc.Group(
        justify="space-between", align="flex-start", wrap="nowrap",
        px="lg", py="sm",
        children=[
            dmc.Stack(
                gap=2,
                children=[
                    dmc.Group(
                        gap="xs",
                        children=[
                            dmc.Text(chart.title, fw=700, size="xl"),
                            dmc.Badge(chart.category, variant="dot", color="violet", size="sm"),
                        ],
                    ),
                    dmc.Text(chart.description, size="sm", c="dimmed"),
                ],
            ),
            dmc.Badge(chart.trace_type, variant="light", color="violet", size="lg", radius="sm"),
        ],
    )

    if chart.figure is not None:
        body = html.Div(
            dcc.Graph(
                figure=to_fullpage_figure(chart.figure),
                config={"displaylogo": False, "responsive": True, "displayModeBar": "hover"},
                style={"height": "100%", "width": "100%"},
            ),
            style={"flex": "1 1 auto", "minHeight": 0, "padding": "0 16px 12px 16px"},
        )
    else:
        body = html.Div(
            dmc.Alert(
                chart.error,
                title="This chart failed to render — see build log",
                color="red",
                variant="light",
                icon=DashIconify(icon="tabler:alert-triangle"),
            ),
            style={"padding": "0 16px"},
        )

    return [
        info_bar,
        body,
    ]


def build_main():
    return dmc.AppShellMain(
        style={"height": f"calc(100vh - {HEADER_HEIGHT}px)", "overflow": "hidden"},
        children=html.Div(
            id="chart-view-container",
            style={"height": "100%", "width": "100%", "display": "flex", "flexDirection": "column"},
            children=build_chart_view(CHARTS_BY_ID[DEFAULT_CHART_ID]),
        ),
    )


def build_log_modal():
    return dmc.Modal(
        id="log-modal",
        title="Chart build log",
        size="lg",
        opened=False,
        children=[
            dmc.Text(f"Log file: {LOG_FILE}", size="xs", c="dimmed", mb="sm"),
            dmc.ScrollArea(
                h=420,
                children=dmc.Code(
                    id="log-modal-content", block=True, children="",
                    style={"whiteSpace": "pre-wrap", "fontSize": 12},
                ),
            ),
        ],
    )


# --------------------------------------------------------------------------- #
# Layout
# --------------------------------------------------------------------------- #

app.layout = dmc.MantineProvider(
    id="mantine-provider",
    forceColorScheme="light",
    theme={
        "primaryColor": "violet",
        "defaultRadius": "md",
        "fontFamily": "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
    },
    children=dmc.AppShell(
        id="app-shell",
        header={"height": HEADER_HEIGHT},
        navbar={"width": 300, "breakpoint": "sm", "collapsed": {"mobile": True}},
        padding=0,
        children=[
            build_header(),
            build_navbar(),
            build_main(),
            build_log_modal(),
        ],
    ),
)
add_why_plotly(app, "chart-master-app")


# --------------------------------------------------------------------------- #
# Callbacks
# --------------------------------------------------------------------------- #

@app.callback(
    Output("mantine-provider", "forceColorScheme"),
    Input("theme-switch", "checked"),
)
def toggle_color_scheme(is_dark):
    return "dark" if is_dark else "light"


@app.callback(
    Output("app-shell", "navbar"),
    Input("navbar-burger", "opened"),
    State("app-shell", "navbar"),
)
def toggle_navbar(opened, navbar):
    navbar = dict(navbar or {"width": 300, "breakpoint": "sm"})
    navbar["collapsed"] = {"mobile": not opened}
    return navbar


@app.callback(
    Output("log-modal", "opened"),
    Output("log-modal-content", "children"),
    Input("open-log-btn", "n_clicks"),
    prevent_initial_call=True,
)
def open_log_modal(n_clicks):
    try:
        text = LOG_FILE.read_text(encoding="utf-8") if LOG_FILE.exists() else "(log file is empty)"
    except Exception as exc:  # noqa: BLE001
        text = f"Could not read log file: {exc}"
    return True, text or "(log file is empty)"


@app.callback(
    Output("chart-view-container", "children"),
    Output({"type": "nav-link", "index": ALL}, "active"),
    Input({"type": "nav-link", "index": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def show_selected_chart(_n_clicks):
    triggered = ctx.triggered_id
    if not triggered or not triggered.get("index"):
        raise PreventUpdate
    chart_id = triggered["index"]
    chart = CHARTS_BY_ID.get(chart_id)
    if chart is None:
        raise PreventUpdate
    active_list = [c.id == chart_id for c in REGISTRY.charts]
    return build_chart_view(chart), active_list


app.clientside_callback(
    """
    function(searchValue, searchTexts) {
        const term = (searchValue || "").trim().toLowerCase();
        return searchTexts.map(function(text) {
            if (!term) { return {}; }
            return (text && text.includes(term)) ? {} : {display: "none"};
        });
    }
    """,
    Output({"type": "nav-link", "index": ALL}, "style"),
    Input("search-input", "value"),
    State({"type": "nav-link", "index": ALL}, "data-search"),
)


if __name__ == "__main__":
    logger.info(
        "App ready: %d/%d charts rendered successfully, %d failed.",
        REGISTRY.ok_count, TOTAL, REGISTRY.error_count,
    )
    app.run(debug=True, port=8051)
