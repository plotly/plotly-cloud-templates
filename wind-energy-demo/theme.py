"""Design tokens: brand palette, Mantine theme, Plotly template and data colours.

Brand palette: prussian-blue #001b2e, charcoal-blue #294c60, pale-slate #adb6c4,
papaya-whip #ffefd3, peach-glow #ffc49b. Each anchors a 10-shade scale (★), shared
with the wildfire-smoke app so the two demos read as one family.

Data colours are chosen by job (dataviz skill) and validated with its
validate_palette.js on the white chart surface:
  * fuels (categorical, stacked order below) — worst adjacent CVD ΔE 10.7, normal-vision ΔE 18.6
  * wind speed (sequential) — one hue, the charcoal ramp, light → dark
  * net position (diverging) — charcoal (exporting) ↔ slate midpoint ↔ peach (importing)
"""

import plotly.graph_objects as go
import plotly.io as pio

PRUSSIAN = "#001b2e"
CHARCOAL_BLUE = "#294c60"
PALE_SLATE = "#adb6c4"
PAPAYA_WHIP = "#ffefd3"
PEACH_GLOW = "#ffc49b"

# light → dark; ★ marks the brand anchor
CHARCOAL = ["#eef3f6", "#d9e4ea", "#b5c9d5", "#8eabbd", "#6a8ea4", "#4b7389", "#294c60", "#1d3b4e", "#0d2a3d", "#001b2e"]  # ★6, ★9
SLATE = ["#f7f8fa", "#eef0f4", "#e1e5eb", "#cdd3dc", "#adb6c4", "#8692a3", "#5f6d80", "#475668", "#2f3f50", "#001b2e"]  # ★4
PAPAYA = ["#fffbf4", "#fff7e9", "#ffefd3", "#f9e2bb", "#f0d09e", "#e3b97d", "#c99a5c", "#a77b42", "#835e30", "#5f4220"]  # ★2
PEACH = ["#fff6ef", "#ffead9", "#ffd8bb", "#ffc49b", "#f0a878", "#d48552", "#a85a32", "#874729", "#683620", "#4a2617"]  # ★3

FONT = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
CANVAS = PAPAYA[0]
TEXT = PRUSSIAN
TEXT_2 = SLATE[6]  # ≥4.5:1 on white and on the canvas
GRID = "rgba(173, 182, 196, 0.35)"
ACCENT = PEACH[5]  # peach-glow, deepened for marks on white (cursor lines, particles)

MANTINE_THEME = {
    "primaryColor": "charcoal",
    "colors": {"charcoal": CHARCOAL, "gray": SLATE, "papaya": PAPAYA, "peach": PEACH},
    "black": PRUSSIAN,
    "autoContrast": True,
    "fontFamily": FONT,
    "headings": {"fontFamily": FONT, "fontWeight": "650"},
    "defaultRadius": "md",
    "shadows": {
        "xs": "0 1px 2px rgba(0, 27, 46, 0.06)",
        "sm": "0 1px 3px rgba(0, 27, 46, 0.08), 0 1px 2px rgba(0, 27, 46, 0.04)",
        "md": "0 8px 24px rgba(0, 27, 46, 0.10), 0 2px 6px rgba(0, 27, 46, 0.06)",
    },
    "components": {
        "SegmentedControl": {"defaultProps": {"size": "xs", "withItemsBorders": False}},
        "Tooltip": {"defaultProps": {"withArrow": True, "openDelay": 200}},
    },
}

# ── Fuels ──────────────────────────────────────────────────────────────────────
# Stack order (bottom → top) is part of the validated palette: only neighbours touch.
FUELS = ["nuclear", "coal", "gas", "wind", "storage", "hydro", "other", "solar"]
FUEL_LABELS = {
    "nuclear": "Nuclear",
    "coal": "Coal",
    "gas": "Natural gas",
    "wind": "Wind",
    "storage": "Battery storage",
    "hydro": "Hydro",
    "other": "Other (oil, geothermal, biomass, and more)",
    "solar": "Solar",
}
FUEL_SHORT = {**FUEL_LABELS, "other": "Other", "storage": "Battery"}
FUEL_COLORS = {
    "nuclear": "#9c6ad6",
    "coal": "#29639c",
    "gas": "#5aa9de",
    "wind": "#e8743a",
    "storage": "#b04fb8",
    "hydro": "#1f9d6b",
    "other": "#8a5aa0",
    "solar": "#c99700",
}

# ── Sequential: wind speed (m/s at 100 m), one hue light → dark ───────────────
SPEED_MAX = 25.0
SPEED_COLORSCALE = [[0.0, CHARCOAL[3]], [0.2, CHARCOAL[4]], [0.4, CHARCOAL[5]], [0.6, CHARCOAL[6]], [0.8, CHARCOAL[8]], [1.0, CHARCOAL[9]]]

# ── Diverging: net position of a grid operator (exporting ↔ importing) ─────────
NET_CLASSES = [  # (label, upper bound as share of demand, colour)
    ("Exporting over 15%", -0.15, CHARCOAL[7]),
    ("Exporting", -0.03, CHARCOAL[5]),
    ("Balanced (±3%)", 0.03, SLATE[4]),
    ("Importing", 0.15, PEACH[4]),
    ("Importing over 15%", float("inf"), PEACH[6]),
]

MAP_STYLE = "carto-positron"

GRAPH_CONFIG = {
    "displaylogo": False,
    "responsive": True,
    "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d", "toggleSpikelines"],
}

# ── Plotly template ────────────────────────────────────────────────────────────
pio.templates["griddesk"] = go.layout.Template(
    layout=go.Layout(
        font=dict(family=FONT, size=12, color=TEXT_2),
        title=dict(font=dict(family=FONT, size=14, color=TEXT)),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        colorway=[FUEL_COLORS[f] for f in FUELS],
        margin=dict(l=48, r=16, t=16, b=36),
        hoverlabel=dict(bgcolor="#ffffff", bordercolor=CHARCOAL[6], font=dict(family=FONT, size=12, color=TEXT)),
        xaxis=dict(gridcolor=GRID, linecolor=SLATE[3], zeroline=False, ticks="", tickfont=dict(color=TEXT_2)),
        yaxis=dict(gridcolor=GRID, linecolor=SLATE[3], zeroline=False, ticks="", tickfont=dict(color=TEXT_2)),
        legend=dict(font=dict(size=11, color=TEXT), bgcolor="rgba(0,0,0,0)"),
    )
)
