"""Shared visual theme.

Provides a Mantine-flavoured base Plotly template (fonts, gridlines,
transparent backgrounds) plus a library of distinct, vivid "funky" palettes
and colorscales that each chart module hand-picks from, so that no two
charts in the gallery end up looking alike.
"""

import plotly.graph_objects as go
import plotly.io as pio

# Core Mantine-inspired palette (used as the template-wide default only —
# individual charts override this with one of the PALETTES below).
VIOLET = "#7048e8"
INDIGO = "#4263eb"
BLUE = "#1c7ed6"
CYAN = "#0c8599"
TEAL = "#0ca678"
GREEN = "#2f9e44"
LIME = "#74b816"
YELLOW = "#f08c00"
ORANGE = "#e8590c"
RED = "#e03131"
PINK = "#d6336c"
GRAPE = "#9c36b5"

CATEGORICAL_SEQUENCE = [
    VIOLET, CYAN, ORANGE, TEAL, PINK, INDIGO, LIME, RED, GRAPE, YELLOW, BLUE, GREEN,
]

# --------------------------------------------------------------------------- #
# A library of distinct, saturated qualitative palettes — one "personality"
# per chart so the gallery doesn't repeat the same handful of colors.
# --------------------------------------------------------------------------- #

PALETTES = {
    "sunset": ["#ff5f6d", "#ffc371", "#ff9a44", "#ff6f91", "#c9184a"],
    "candy": ["#ff3cac", "#784ba0", "#2b86c5", "#ff8bd1", "#7bdff2"],
    "neon": ["#39ff14", "#ff00ff", "#00f5ff", "#faff00", "#ff073a"],
    "ocean": ["#006d77", "#00b4d8", "#48cae4", "#0096c7", "#023e8a"],
    "citrus": ["#f9c80e", "#f86624", "#ea3546", "#43aa8b", "#90be6d"],
    "berry": ["#7209b7", "#b5179e", "#f72585", "#560bad", "#3a0ca3"],
    "cosmic": ["#5f0f40", "#9a031e", "#fb8b24", "#e36414", "#0f4c5c"],
    "tropical": ["#0fa3b1", "#f7b32b", "#f18f01", "#eb6424", "#b8336a"],
    "aurora": ["#00f5d4", "#00bbf9", "#9b5de5", "#f15bb5", "#fee440"],
    "ember": ["#ff9f1c", "#ffbf69", "#ff5714", "#c1121f", "#780000"],
    "forest": ["#2d6a4f", "#40916c", "#74c69d", "#95d5b2", "#1b4332"],
    "cyberpunk": ["#f72585", "#7209b7", "#3a0ca3", "#4361ee", "#4cc9f0"],
    "sorbet": ["#ff6b6b", "#ffd166", "#06d6a0", "#118ab2", "#073b4c"],
    "mono_violet": ["#3b0a58", "#5a189a", "#7b2cbf", "#9d4edd", "#c77dff"],
    "duo_pinkteal": ["#ef476f", "#06d6a0"],
    "duo_orangeblue": ["#f77f00", "#004e98"],
}

# Continuous / diverging colorscale names, spread out across the gallery so
# adjacent charts never reuse the same scale.
CONTINUOUS_SCALE = "Viridis"
DIVERGING_SCALE = "RdBu"

CONTINUOUS_SCALES = {
    "heatmap": "Tealrose",
    "contour": "Rainbow",
    "contourcarpet": "Jet",
    "histogram2d": "Inferno",
    "histogram2dcontour": "Electric",
    "surface": "IceFire",
    "mesh3d": "Plasma",
    "cone": "Bluered",
    "streamtube": "Turbo",
    "isosurface": "Agsunset",
    "volume": "Hot",
    "choropleth": "Sunsetdark",
    "choroplethmap": "Plasma",
    "densitymap": "Turbo",
    "scattermap": "Rainbow",
    "scattergl": "Rainbow",
    "scatterpolargl": "Plotly3",
    "scattersmith": "Cividis",
    "parcoords": "Tealrose",
    "annotated_heatmap": "Balance",
    "density_marginals": "Purp",
    "line3d": "haline",
    "trisurf": "Magma",
    "line_map": "Bluyl",
    "hexbin_map": "YlGnBu",
    "parcats_low": "#ff5252",
    "parcats_mid": "#ffd166",
    "parcats_high": "#06d6a0",
}

FONT_FAMILY = (
    "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"
)

TEMPLATE_NAME = "mantine_light"
TEMPLATE_NAME_DARK = "mantine_dark"


def palette(name: str) -> list:
    """Look up one of the hand-picked qualitative color lists by name."""
    return PALETTES[name]


def scale(trace_type: str) -> str:
    """Look up the distinct continuous colorscale assigned to a trace type."""
    return CONTINUOUS_SCALES.get(trace_type, CONTINUOUS_SCALE)


def hex_to_rgba(hex_color: str, alpha: float = 1.0) -> str:
    """Convert a '#rrggbb' hex string into an 'rgba(r,g,b,a)' string.

    Plotly's color validators in this version don't accept 8-digit
    (alpha-suffixed) hex codes, so this is the safe way to get transparency.
    """
    hex_color = hex_color.lstrip("#")
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def _register_templates() -> None:
    base_layout = dict(
        colorway=CATEGORICAL_SEQUENCE,
        font=dict(family=FONT_FAMILY, size=13, color="#343a40"),
        title=dict(font=dict(size=19, weight=700), x=0.02, xanchor="left"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=60, r=30, t=70, b=50),
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            bordercolor="rgba(0,0,0,0)",
            font=dict(size=12),
        ),
        hoverlabel=dict(font=dict(family=FONT_FAMILY, size=12), bordercolor="white"),
        xaxis=dict(
            gridcolor="rgba(148,163,184,0.25)",
            zerolinecolor="rgba(148,163,184,0.35)",
            linecolor="rgba(148,163,184,0.5)",
            showspikes=False,
        ),
        yaxis=dict(
            gridcolor="rgba(148,163,184,0.25)",
            zerolinecolor="rgba(148,163,184,0.35)",
            linecolor="rgba(148,163,184,0.5)",
        ),
        colorscale=dict(sequential="Viridis", diverging="RdBu"),
    )
    pio.templates[TEMPLATE_NAME] = go.layout.Template(layout=base_layout)

    dark_layout = dict(base_layout)
    dark_layout["font"] = dict(family=FONT_FAMILY, size=13, color="#e9ecef")
    dark_layout["xaxis"] = dict(
        gridcolor="rgba(148,163,184,0.15)",
        zerolinecolor="rgba(148,163,184,0.25)",
        linecolor="rgba(148,163,184,0.35)",
    )
    dark_layout["yaxis"] = dict(
        gridcolor="rgba(148,163,184,0.15)",
        zerolinecolor="rgba(148,163,184,0.25)",
        linecolor="rgba(148,163,184,0.35)",
    )
    pio.templates[TEMPLATE_NAME_DARK] = go.layout.Template(layout=dark_layout)


_register_templates()


def finalize(fig: go.Figure, title: str, subtitle: str = None, height: int = 460, colorway=None) -> go.Figure:
    """Apply the shared template + sensible defaults to a freshly built figure."""
    title_dict = dict(text=title)
    if subtitle:
        title_dict = dict(text=f"{title}<br><sup style='font-weight:400'>{subtitle}</sup>")
    fig.update_layout(
        template=TEMPLATE_NAME,
        title=title_dict,
        height=height,
        showlegend=fig.layout.showlegend if fig.layout.showlegend is not None else True,
    )
    if colorway:
        fig.update_layout(colorway=colorway)
    return fig
