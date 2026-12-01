"""
Page layout built with Dash Mantine Components: a sidebar of filters next to a map
that fills the rest of the screen
"""
from textwrap import dedent

import dash_mantine_components as dmc
from dash import dcc, html
from dash_iconify import DashIconify
from why_plotly import header_buttons

from dash_opencellid.figures import HISTOGRAM_HEIGHT, blank_figure
from dash_opencellid.regions import SELECT_DATA
from dash_opencellid.theme import FONT_FAMILY, RADIO_CATEGORIES, RADIO_COLORS, RADIO_LABELS

HEADER_HEIGHT = 60
NAVBAR_WIDTH = {"base": 340, "lg": 380}

THEME = {
    "fontFamily": FONT_FAMILY,
    "headings": {"fontFamily": FONT_FAMILY},
    "primaryColor": "dark",
    "defaultRadius": "md",
}

HELP = {
    "towers": """
        The number of towers that are visible on the map and match every filter.

        **Reset all** clears every filter and recenters the map.
    """,
    "radio": """
        The towers in the map area using each radio technology, and their share of
        the towers in view. Colors match the map.

        Untick a technology to hide it, or click **Only** to show just that one.
    """,
    "range": """
        The approximate signal range of each tower, on a log scale. Light bars show
        every tower in the dataset, and dark bars show the towers matching the other
        filters, anywhere in the world.

        Drag across the chart to select a range.
    """,
    "created": """
        The year each tower was added to the OpenCelliD database, on a log scale.
        Light bars show every tower in the dataset, and dark bars show the towers
        matching the other filters, anywhere in the world.

        Drag across the chart to select a period.
    """,
}


def help_popover(name):
    return dmc.Popover(
        [
            dmc.PopoverTarget(
                dmc.ActionIcon(
                    DashIconify(icon="tabler:info-circle", width=15),
                    variant="subtle",
                    color="gray",
                    size="xs",
                    **{"aria-label": "About this filter"},
                )
            ),
            dmc.PopoverDropdown(dcc.Markdown(dedent(HELP[name]), className="help-text")),
        ],
        width=280,
        position="right-start",
        withArrow=True,
        shadow="md",
    )


def section(title, name, body, clear_id=None, icon=None):
    """A titled block of the sidebar, with a help popover and a clear button"""
    title_group = dmc.Group(
        [
            dmc.Group(
                [
                    DashIconify(icon=icon, width=15, className="section-icon") if icon else None,
                    dmc.Text(title, size="sm", fw=600),
                    help_popover(name),
                ],
                gap=6,
                wrap="nowrap",
            ),
            dmc.Button(
                "Clear",
                id=clear_id,
                variant="subtle",
                color="gray",
                size="compact-xs",
                fw=500,
            )
            if clear_id
            else None,
        ],
        justify="space-between",
        wrap="nowrap",
        mb=8,
    )
    return html.Div([title_group, body], className="sidebar-section")


def histogram(id):
    return dcc.Graph(
        id=id,
        figure=blank_figure(HISTOGRAM_HEIGHT),
        config={"displayModeBar": False},
        style={"height": HISTOGRAM_HEIGHT},
        className="histogram",
    )


def radio_row(radio):
    """Checkbox of a radio technology, with its count and share of the towers in view"""
    return html.Div(
        [
            dmc.Group(
                [
                    dmc.Checkbox(
                        value=radio,
                        label=RADIO_LABELS[radio],
                        color=RADIO_COLORS[radio],
                        size="xs",
                        styles={"label": {"paddingInlineStart": 10, "cursor": "pointer"}},
                    ),
                    dmc.Group(
                        [
                            dmc.Button(
                                "Only",
                                id={"type": "radio-only", "radio": radio},
                                variant="subtle",
                                color="gray",
                                size="compact-xs",
                                className="only-button",
                            ),
                            dmc.Text("–", id=f"radio-count-{radio}", size="sm", fw=500, className="tabular"),
                        ],
                        gap=4,
                        wrap="nowrap",
                    ),
                ],
                justify="space-between",
                wrap="nowrap",
            ),
            html.Div(
                html.Div(id=f"radio-bar-{radio}", className="radio-bar-fill"),
                className="radio-bar-track",
            ),
        ],
        className="radio-row",
    )


header = dmc.AppShellHeader(
    dmc.Group(
        [
            dmc.Group(
                [
                    dmc.Burger(id="burger", size="sm", hiddenFrom="sm", opened=False),
                    dmc.ThemeIcon(
                        DashIconify(icon="tabler:antenna-bars-5", width=20),
                        size=36,
                        radius="md",
                        variant="gradient",
                        gradient={"from": "#2a78d6", "to": "#1baf7a", "deg": 135},
                        visibleFrom="sm",
                    ),
                    dmc.Stack(
                        [
                            dmc.Title("World Cell Towers", order=4, lh=1.2),
                            dmc.Text(
                                "49 million towers from the OpenCelliD database",
                                size="xs",
                                c="dimmed",
                                visibleFrom="md",
                            ),
                        ],
                        gap=0,
                    ),
                ],
                gap="sm",
                wrap="nowrap",
            ),
            dmc.Group(
                [
                    dmc.Tooltip(
                        dmc.ActionIcon(
                            DashIconify(icon="tabler:moon", width=18),
                            id="theme-toggle",
                            variant="default",
                            size=36,
                            **{"aria-label": "Toggle dark mode"},
                        ),
                        label="Toggle dark mode",
                    ),
                    dmc.Button(
                        "Reset all",
                        id="clear-all",
                        variant="default",
                        size="sm",
                        leftSection=DashIconify(icon="tabler:refresh", width=16),
                        visibleFrom="sm",
                    ),
                    *header_buttons("dash-world-cell-towers", className="header-btn"),
                ],
                gap="xs",
                wrap="nowrap",
            ),
        ],
        justify="space-between",
        h="100%",
        px="md",
        wrap="nowrap",
    )
)

summary = html.Div(
    [
        dmc.Group(
            [
                dmc.Text("Towers in view", size="sm", fw=600),
                help_popover("towers"),
            ],
            gap=6,
        ),
        dmc.Skeleton(
            dmc.Text("0", id="selected-count", className="hero-number"),
            id="selected-count-skeleton",
            visible=True,
            mt=4,
        ),
        dmc.Text("Loading...", id="selected-share", size="xs", c="dimmed", mt=2),
        dmc.Progress(id="selected-progress", value=0, size=6, radius="xl", mt=10, className="progress"),
        html.Div(id="active-filters", className="active-filters"),
    ],
    className="sidebar-section summary",
)

radio_section = section(
    "Radio technology",
    "radio",
    dmc.CheckboxGroup(
        dmc.Stack([radio_row(radio) for radio in RADIO_CATEGORIES], gap=10),
        id="radio-filter",
        value=RADIO_CATEGORIES,
    ),
    clear_id="clear-radio",
    icon="tabler:antenna",
)

range_section = section(
    "Signal range",
    "range",
    histogram("range-histogram"),
    clear_id="clear-range",
    icon="tabler:wifi",
)

created_section = section(
    "Year added",
    "created",
    histogram("created-histogram"),
    clear_id="clear-created",
    icon="tabler:calendar",
)

acknowledgements = dcc.Markdown(
    "Built with [Dash](https://dash.plotly.com/) and "
    "[Datashader](https://datashader.org/). "
    "Tower data from [OpenCelliD](https://opencellid.org/), licensed under "
    "[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). "
    "Operator names from "
    "[mcc-mnc-list](https://github.com/pbakondy/mcc-mnc-list). "
    "Base map © [CARTO](https://carto.com/basemaps/), rendered with "
    "[MapLibre](https://maplibre.org/).",
    className="acknowledgements",
)

navbar = dmc.AppShellNavbar(
    dmc.ScrollArea(
        [summary, radio_section, range_section, created_section, acknowledgements],
        type="scroll",
        h="100%",
        scrollbarSize=6,
    ),
    className="navbar",
)


def map_control(icon, label, id, tooltip_id=None, **kwargs):
    return dmc.Tooltip(
        dmc.ActionIcon(
            DashIconify(icon=icon, width=18),
            id=id,
            variant="default",
            size=38,
            className="map-control",
            **{"aria-label": label},
            **kwargs,
        ),
        label=label,
        position="left",
        id=tooltip_id or f"{id}-tooltip",
    )


map_legend = dmc.Group(
    [
        dmc.Group(
            [
                html.Span(className="legend-dot", style={"background": color}),
                dmc.Text(RADIO_LABELS[radio], size="xs", fw=500),
            ],
            gap=6,
            wrap="nowrap",
        )
        for radio, color in RADIO_COLORS.items()
    ],
    gap="sm",
    className="map-legend",
)

loading_card = dmc.Paper(
    dmc.Group(
        [
            dmc.Loader(size="sm", color="gray", id="data-loader"),
            dmc.Stack(
                [
                    dmc.Text("Preparing the dataset", id="data-title", fw=600, size="sm"),
                    dmc.Text("Starting...", id="data-status", size="xs", c="dimmed"),
                    dmc.Text(id="data-connection", size="xs", c="red", style={"display": "none"}),
                ],
                gap=2,
            ),
        ],
        wrap="nowrap",
    ),
    id="data-status-card",
    shadow="lg",
    p="md",
    radius="lg",
    className="overlay overlay-center glass",
)

map_panel = html.Div(
    [
        dcc.Loading(
            dcc.Graph(
                id="map-graph",
                figure=blank_figure(),
                config={"displayModeBar": False, "scrollZoom": True},
                responsive=True,
                className="map-graph",
            ),
            delay_show=600,
            overlay_style={"visibility": "visible", "opacity": 1},
            custom_spinner=dmc.Badge(
                "Updating",
                leftSection=dmc.Loader(size=10, color="gray"),
                variant="default",
                size="lg",
                radius="xl",
                className="updating-badge",
            ),
            parent_className="map-loading",
        ),
        # Top left: jump to a region
        dmc.Select(
            id="region-select",
            data=SELECT_DATA,
            placeholder="Jump to a region or city",
            searchable=True,
            clearable=False,
            nothingFoundMessage="No match",
            leftSection=DashIconify(icon="tabler:search", width=16),
            w=260,
            maxDropdownHeight=360,
            comboboxProps={"shadow": "lg"},
            className="overlay overlay-top-left region-select",
        ),
        # Top right: map controls
        dmc.Stack(
            [
                map_control("tabler:world", "Show the whole world", "reset-map"),
                map_control("tabler:download", "Download the towers in view (CSV)", "export-button",
                            tooltip_id="export-tooltip", disabled=True),
            ],
            gap=6,
            className="overlay overlay-top-right",
        ),
        # Bottom left: legend and what the map is showing
        dmc.Paper(
            [
                map_legend,
                dmc.Group(
                    "Loading...",
                    id="map-mode",
                    gap=6,
                    wrap="nowrap",
                    className="map-mode",
                ),
            ],
            p="sm",
            radius="lg",
            shadow="md",
            className="overlay overlay-bottom-left glass",
        ),
        loading_card,
        dcc.Download(id="export-download"),
    ],
    className="map-panel",
)

layout = dmc.MantineProvider(
    dmc.AppShell(
        [
            dcc.Interval(id="data-poll", interval=2000),
            dcc.Store(id="data-ready", data=False),
            dcc.Store(id="data-heartbeat"),
            dcc.Store(id="color-scheme", data="light", storage_type="local"),
            dcc.Store(id="map-view", data=None),
            dcc.Store(id="map-revision", data=0),
            dcc.Store(id="map-sync"),
            header,
            navbar,
            dmc.AppShellMain(map_panel),
        ],
        id="app-shell",
        header={"height": HEADER_HEIGHT},
        navbar={"width": NAVBAR_WIDTH, "breakpoint": "sm", "collapsed": {"mobile": True}},
        padding=0,
    ),
    id="mantine-provider",
    theme=THEME,
    forceColorScheme="light",
)
