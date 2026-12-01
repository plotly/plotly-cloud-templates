"""Colors, fonts and Plotly templates for light and dark mode."""

import plotly.graph_objects as go

FONT = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
N_BANDS = 16

# Sequential: the app's original 16-step green scale, light -> dark, one color per rate band.
GREENS = [
    "#f2fffb", "#bbffeb", "#98ffe0", "#79ffd6", "#6df0c8", "#69e7c0", "#59dab2", "#45d0a5",
    "#31c194", "#2bb489", "#25a27b", "#1e906d", "#188463", "#157658", "#11684d", "#10523e",
]

BAND_COLORS = {"light": GREENS, "dark": GREENS}

# Categorical (fixed order, never cycled): one slot per selected county, max 8.
CATEGORICAL = {
    "light": ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
    "dark": ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"],
}

INK = {
    "light": dict(surface="#ffffff", text="#191919", muted="#666666", grid="#e7e7e7", axis="#c2c2c2"),
    "dark": dict(surface="#1f1f1f", text="#efefef", muted="#9c9c9c", grid="#303030", axis="#474747"),
}

MAP_STYLE = {"light": "light", "dark": "dark"}


def template(scheme):
    ink = INK[scheme]
    return go.layout.Template(
        layout=dict(
            font=dict(family=FONT, size=12, color=ink["text"]),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            colorway=CATEGORICAL[scheme],
            margin=dict(l=8, r=8, t=8, b=8),
            hoverlabel=dict(font=dict(family=FONT, size=12), bgcolor=ink["surface"],
                            bordercolor=ink["axis"], font_color=ink["text"]),
            xaxis=dict(gridcolor=ink["grid"], linecolor=ink["axis"], zeroline=False,
                       tickfont=dict(color=ink["muted"]), title_font=dict(color=ink["muted"])),
            yaxis=dict(gridcolor=ink["grid"], linecolor=ink["axis"], zeroline=False,
                       tickfont=dict(color=ink["muted"]), title_font=dict(color=ink["muted"])),
            legend=dict(font=dict(color=ink["muted"]), bgcolor="rgba(0,0,0,0)"),
        )
    )
