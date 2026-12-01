import os

import dash


app = dash.Dash(
    __name__,
    suppress_callback_exceptions=True,
    external_stylesheets=[
        "assets/styles.css",
        "assets/media_queries.css",
    ],
)

app.title = "Lithium Supply Chain Tracker"

# Dash always renders a favicon <link> (falling back to its own default
# icon when assets/favicon.ico is absent), so the only way to have none
# at all is to drop the {%favicon%} placeholder from the index template.
app.index_string = """<!DOCTYPE html>
<html>
    <head>
        {%metas%}
        <title>{%title%}</title>
        {%css%}
    </head>
    <body>
        {%app_entry%}
        <footer>
            {%config%}
            {%scripts%}
            {%renderer%}
        </footer>
    </body>
</html>"""


DEFAULT_SANKEY_NODES = [
    "Resource Country",
    "Product",
]

# Brand color ramp (light -> dark) used as the Mantine primary color
# (drives buttons and other primary-colored controls).
BRAND_COLOR = [
    "#eaf3fd",
    "#d3e6fb",
    "#a9cdf6",
    "#7cb2f0",
    "#5399e9",
    "#3a8be5",
    "#257de0",
    "#1b67bd",
    "#155297",
    "#103f74",
]
INK = "#0b1b2e"  # header / headline text
NAVY = INK
BRAND = "#257de0"
BRAND_SOFT = "#c9def7"
TEXT = "#0f1e33"
TEXT_MUTED = "#5f6f84"
GRID = "#e8edf3"
PAGE_BACKGROUND = "#f3f6fa"
CARD_BORDER = "#e1e7ef"

# Validated categorical order (adjacent-pair CVD safe on white). Slots are
# handed to entities by their overall volume in the full dataset, so a
# country keeps its color whatever filters or year are applied.
SERIES_COLORS = [
    "#257de0",  # blue
    "#f47230",  # orange
    "#00b894",  # aqua
    "#f2a600",  # yellow
    "#ee7fac",  # magenta
    "#008a17",  # green
    "#6a4ce2",  # violet
    "#ec4647",  # red
]
OTHER_COLOR = "#a7b3c2"  # long tail / "Other" bucket
SPOT_COLOR = "#3d4b5e"  # spot-market pools
UNITS = "kt LCE"

MANTINE_THEME = {
    "fontFamily": "'Inter', system-ui, sans-serif",
    "headings": {"fontFamily": "'Inter', system-ui, sans-serif", "fontWeight": "600"},
    "primaryColor": "brand",
    "defaultRadius": "md",
    "colors": {"brand": BRAND_COLOR},
    "black": TEXT,
}
