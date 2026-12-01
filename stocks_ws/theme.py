"""Ashgrove Capital brand constants shared by the Python side of the app.

Keep in sync with the CSS custom properties in assets/style.css.
"""

import plotly.graph_objects as go

# Muted, institutional palette: one restrained accent plus desaturated
# series colors that stay distinguishable without competing for attention.
ACCENT = "#2F5F8A"

SERIES_BLUE = "#2F5F8A"
SERIES_TEAL = "#3A8A84"
SERIES_OCHRE = "#C0913F"
SERIES_PLUM = "#8466A0"
SERIES_TERRACOTTA = "#B5695A"

POSITIVE = "#3A8A5C"
NEGATIVE = "#B85450"
NEUTRAL = "#9AA5B1"

TEXT = "#1F2933"
GRID_LINE = "#EDF0F3"
FONT_FAMILY = "Inter, sans-serif"

# One color per watchlist slot, in slot order.
SLOT_COLORS = [SERIES_BLUE, SERIES_TEAL, SERIES_OCHRE, SERIES_PLUM, SERIES_TERRACOTTA]

COLORWAY = [
    *SLOT_COLORS,
    POSITIVE,
    "#8A6E5A",
    "#4F7CA3",
    "#6F8F6A",
    NEGATIVE,
]

# Base look for every chart: brand font and colors on a transparent
# background, so the charts sit on the white cards.
FIGURE_TEMPLATE = go.layout.Template(
    layout={
        "font": {"family": FONT_FAMILY, "size": 12, "color": TEXT},
        "colorway": COLORWAY,
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)",
        "hoverlabel": {
            "bgcolor": "#FFFFFF",
            "bordercolor": "#D5DBE1",
            "font": {"family": FONT_FAMILY, "size": 12, "color": TEXT},
        },
        "xaxis": {
            "automargin": True,
            "gridcolor": GRID_LINE,
            "linecolor": GRID_LINE,
            "zerolinecolor": GRID_LINE,
            "tickfont": {"color": "#7B8794"},
        },
        "yaxis": {
            "automargin": True,
            "gridcolor": GRID_LINE,
            "linecolor": GRID_LINE,
            "zerolinecolor": GRID_LINE,
            "tickfont": {"color": "#7B8794"},
        },
    }
)
