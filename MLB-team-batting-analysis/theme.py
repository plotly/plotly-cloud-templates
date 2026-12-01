"""Colors and fonts used by the figures.

Keep these in sync with assets/style.css.
"""

FONT = "Inter, system-ui, sans-serif"

SURFACE = "#2E2E2E"
TEXT = "#D9D9D9"
MUTED = "#8C8C8C"
GRID = "rgba(255, 255, 255, 0.07)"
NEUTRAL = "#5C5C5C"

# Categorical slots, assigned in this fixed order within each chart
CATEGORICAL = ["#5B9BD5", "#E8875B", "#5FB89A", "#D9B44A", "#9A86C9"]

BASE_LAYOUT = dict(
    font=dict(family=FONT, size=12, color=TEXT),
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    hoverlabel=dict(bgcolor=SURFACE, bordercolor=GRID, font=dict(family=FONT, color=TEXT)),
    hovermode="x unified",
    hoverdistance=50,
    margin=dict(l=4, r=4, t=4, b=4),
    barcornerradius=3,
    legend=dict(
        orientation="h",
        yanchor="bottom",
        y=1,
        xanchor="left",
        x=0,
        font=dict(size=11, color=MUTED),
        itemsizing="constant",
        itemwidth=30,
    ),
    xaxis=dict(
        showgrid=False,
        zeroline=False,
        showline=False,
        tickformat="d",
        tickfont=dict(color=MUTED, size=11),
        automargin=True,
        showspikes=True,
        spikemode="across",
        spikesnap="cursor",
        spikethickness=1,
        spikedash="solid",
        spikecolor="rgba(255, 255, 255, 0.25)",
    ),
    yaxis=dict(
        gridcolor=GRID,
        griddash="dot",
        zeroline=False,
        showline=False,
        tickfont=dict(color=MUTED, size=11),
        nticks=5,
        automargin=True,
        fixedrange=True,
    ),
)
