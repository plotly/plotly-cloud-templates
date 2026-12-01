"""
Colors and the Plotly figure templates shared by the layout, the charts, and the
Datashader map rendering. Every color that depends on the light/dark color scheme is
looked up with palette(scheme) or template(scheme).
"""
import plotly.graph_objects as go

# Radio technologies in display order (newest first) and the color of each. The five
# colors were checked with a color vision deficiency validator on all pairs, since
# they are all shown together on the map; radio names are always shown next to the
# colors (filter list, map legend, tooltips) so color is never the only cue.
RADIO_COLORS = {
    "NR": "#1baf7a",  # 5G
    "LTE": "#e34948",  # 4G
    "UMTS": "#008300",  # 3G
    "CDMA": "#eda100",
    "GSM": "#2a78d6",  # 2G
}
RADIO_LABELS = {
    "NR": "5G NR",
    "LTE": "4G LTE",
    "UMTS": "3G UMTS",
    "CDMA": "CDMA",
    "GSM": "2G GSM",
}
RADIO_CATEGORIES = list(RADIO_COLORS)

FONT_FAMILY = "Inter, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"

# Chart ink and neutral bar colors for each color scheme (Mantine gray/dark scales)
PALETTES = {
    "light": {
        "text": "#212529",
        "text_muted": "#868e96",
        "grid": "#eef0f2",
        "hover_bg": "#ffffff",
        "bar_total": "#e9ecef",  # all towers, drawn underneath the selection
        "bar_selected": "#495057",  # towers in the current selection
        "bar_unselected": "#adb5bd",  # bars outside a histogram's own selection
        "map_style": "carto-positron",
    },
    "dark": {
        "text": "#c9c9c9",
        "text_muted": "#828282",
        "grid": "#2e2e2e",
        "hover_bg": "#2e2e2e",
        "bar_total": "#333333",
        "bar_selected": "#c9c9c9",
        "bar_unselected": "#5c5c5c",
        "map_style": "carto-darkmatter",
    },
}


def palette(scheme):
    return PALETTES.get(scheme, PALETTES["light"])


def _template(colors):
    axis = {
        "gridcolor": colors["grid"],
        "zeroline": False,
        "linecolor": colors["grid"],
        "tickfont": {"color": colors["text_muted"], "size": 11},
        "title": {"font": {"color": colors["text_muted"], "size": 11}},
        "automargin": True,
    }
    return go.layout.Template(
        layout=go.Layout(
            font={"family": FONT_FAMILY, "color": colors["text"], "size": 12},
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin={"l": 4, "r": 4, "t": 4, "b": 4},
            hoverlabel={
                "bgcolor": colors["hover_bg"],
                "bordercolor": colors["grid"],
                "font": {"family": FONT_FAMILY, "color": colors["text"], "size": 12},
            },
            xaxis=axis,
            yaxis=axis,
        )
    )


TEMPLATES = {scheme: _template(colors) for scheme, colors in PALETTES.items()}


def template(scheme):
    return TEMPLATES.get(scheme, TEMPLATES["light"])
