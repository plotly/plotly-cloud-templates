import dash_mantine_components as dmc
from dash import html

import pages
from constants import MANTINE_THEME, NAVY, app
from why_plotly import add_why_plotly, header_buttons

server = app.server

header = html.Div(
    dmc.Group(
        gap=14,
        justify="space-between",
        wrap="nowrap",
        style={"height": "100%"},
        children=[
            html.Div(
                [
                    html.Div("Li", className="brand-mark"),
                    html.Div(
                        [
                            html.Div(
                                "Lithium Supply Chain Tracker", className="app-title"
                            ),
                            html.Div(
                                "Trace forecast lithium from mine to market, 2022–2032",
                                className="app-subtitle",
                            ),
                        ],
                        style={"minWidth": 0},
                    ),
                ],
                className="brand",
            ),
            html.Div(
                header_buttons("lithium-supply-chain", className="header-btn"),
                className="header-actions",
            ),
        ],
    ),
    className="app-header",
)



app.layout = dmc.MantineProvider(
    theme=MANTINE_THEME,
    children=[
        html.Meta(
            name="viewport",
            content="width=device-width, initial-scale=1, shrink-to-fit=no",
        ),
        html.Link(
            rel="stylesheet",
            href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap",
        ),
        html.Meta(name="theme-color", content=NAVY),
        header,
        html.Div(
            id="content",
            className="app-content",
            children=pages.supply_sankey.layout(),
        ),
    ],
)
add_why_plotly(app, "lithium-supply-chain", floating=False)


if __name__ == "__main__":
    app.run(debug=True,port=8060)
