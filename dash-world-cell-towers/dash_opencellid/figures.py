"""
Build the Plotly figures displayed by the app
"""
import base64
import io

import datashader.transfer_functions as tf
import numpy as np
import pandas as pd
import plotly.graph_objects as go

from dash_opencellid.theme import RADIO_COLORS, RADIO_LABELS, palette, template

# When this many towers or fewer are in view, draw each one as a point with a tooltip
# instead of a Datashader image
MAX_POINTS = 5000

HISTOGRAM_HEIGHT = 170


def blank_figure(height=None, scheme="light"):
    """Empty placeholder figure shown until the dataset has loaded"""
    fig = go.Figure(layout={"template": template(scheme), "height": height})
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def _selection_props(selected_data):
    # selectedpoints=False clears the selection drawn on the chart; None keeps it
    return False if selected_data is None else None


def _selections(selected_data):
    """
    The user's box selection, to draw it again on the updated figure. Without it,
    Plotly removes the box when the figure changes and reports an empty selection.
    """
    box = (selected_data or {}).get("range")
    if not box:
        return []
    selection = {"type": "rect", "line": {"width": 1, "dash": "dot"}}
    for axis in ["x", "y"]:
        if axis in box:
            selection.update({f"{axis}ref": axis, f"{axis}0": box[axis][0], f"{axis}1": box[axis][1]})
        else:
            selection.update({f"{axis}ref": "paper", f"{axis}0": 0, f"{axis}1": 1})
    return [selection]


def _overlay_histogram(x, total, selected, selected_data, hovertemplate, customdata, scheme):
    """Histogram of all towers with the selected towers overlaid on top"""
    colors = palette(scheme)
    selectedpoints = _selection_props(selected_data)
    fig = go.Figure(
        [
            go.Bar(
                x=x,
                y=total,
                customdata=customdata,
                marker={"color": colors["bar_total"], "cornerradius": 3},
                selectedpoints=selectedpoints,
                unselected={"marker": {"opacity": 1}},
                hovertemplate=hovertemplate,
            ),
            go.Bar(
                x=x,
                y=selected,
                customdata=customdata,
                marker={"color": colors["bar_selected"], "cornerradius": 3},
                selectedpoints=selectedpoints,
                selected={"marker": {"color": colors["bar_selected"], "opacity": 1}},
                unselected={"marker": {"color": colors["bar_unselected"], "opacity": 0.8}},
                hovertemplate=hovertemplate,
            ),
        ]
    )
    fig.update_layout(
        template=template(scheme),
        height=HISTOGRAM_HEIGHT,
        barmode="overlay",
        bargap=0.12,
        showlegend=False,
        dragmode="select",
        selectdirection="h",
        hovermode="closest",
        selectionrevision=True,
        selections=_selections(selected_data),
    )
    fig.update_yaxes(type="log", dtick=1)
    return fig


def build_range_histogram(total_counts, selected_counts, selected_data, scheme="light"):
    """Histogram of the towers' signal range, binned by log10(range)"""
    fig = _overlay_histogram(
        total_counts.index,
        total_counts.values,
        selected_counts.values,
        selected_data,
        "Range ≈ %{customdata:,} m<br>%{y:,} towers<extra></extra>",
        (10 ** total_counts.index).astype("int64"),
        scheme,
    )
    tick_values = np.arange(np.ceil(total_counts.index.min()), total_counts.index.max() + 1)
    fig.update_xaxes(
        tickvals=tick_values,
        ticktext=[format_distance(10**v) for v in tick_values],
    )
    return fig


def format_distance(meters):
    if meters >= 1000:
        return f"{meters / 1000:,.0f} km"
    return f"{meters:,.0f} m"


def build_created_histogram(total_counts, selected_counts, selected_data, scheme="light"):
    """Histogram of the year each tower was added to the database"""
    fig = _overlay_histogram(
        total_counts.index,
        total_counts.values,
        selected_counts.values,
        selected_data,
        "%{x|%Y}<br>%{y:,} towers<extra></extra>",
        None,
        scheme,
    )
    return fig


def _shaded_image_uri(agg):
    """Shade a Datashader aggregation into a base64 encoded png"""
    img = tf.shade(agg, color_key=RADIO_COLORS, min_alpha=100)
    # Grow isolated pixels so that sparse towers stay visible when zoomed in
    img = tf.dynspread(img, threshold=0.5, max_px=2).to_pil()
    # Upscale to reduce blurring when the map is zoomed before the next update
    img = img.resize((img.width * 2, img.height * 2))
    buffer = io.BytesIO()
    img.save(buffer, format="png")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def _tower_points(towers, colors):
    """Scattermap trace with one point and tooltip per tower"""
    description = towers["Description"].astype(object).fillna("Unknown operator")
    status = towers["Status"].astype(object).fillna("Unknown")
    radio = towers["radio"].astype(str)
    created = pd.to_datetime(towers["created"]).dt.strftime("%b %Y")
    customdata = np.column_stack(
        [
            description.str.slice(0, 30),
            radio.map(RADIO_LABELS).fillna(radio),
            (10 ** towers["log10_range"]).round().astype("int64"),
            towers["mcc"],
            towers["net"],
            created,
            status,
        ]
    )
    return go.Scattermap(
        lat=towers["lat"],
        lon=towers["lon"],
        mode="markers",
        marker={
            "color": radio.map(RADIO_COLORS).fillna(colors["bar_selected"]),
            "size": 9,
            "opacity": 0.85,
        },
        customdata=customdata,
        hovertemplate=(
            "<b>%{customdata[0]}</b><br>"
            "%{customdata[1]} · %{customdata[6]}<br>"
            "Range: %{customdata[2]:,} m<br>"
            "MCC %{customdata[3]} · MNC %{customdata[4]}<br>"
            "Added %{customdata[5]}<br>"
            "%{lat:.4f}°, %{lon:.4f}°"
            "<extra></extra>"
        ),
    )


# An empty layer added to the dark map, so that it never has the same number of layers
# as the light map. Plotly loses its layers when the map style changes, and only
# recreates them when their number changes.
_STYLE_SWITCH_LAYER = {
    "sourcetype": "geojson",
    "source": {"type": "FeatureCollection", "features": []},
    "visible": False,
}


def build_map(view, coordinates_4326, agg, towers, uirevision, scheme="light"):
    """
    Map of the selected towers: each tower as a point when few are in view (towers is
    not None), otherwise a Datashader image of agg covering coordinates_4326
    """
    colors = palette(scheme)
    layers = []
    if towers is not None:
        trace = _tower_points(towers, colors)
    else:
        # The map needs a trace even when every tower is drawn as an image layer
        trace = go.Scattermap(lat=[], lon=[], hoverinfo="skip")
        if agg is not None:
            (lon0, lat0), (lon1, lat1) = coordinates_4326
            layers.append(
                {
                    "sourcetype": "image",
                    "source": _shaded_image_uri(agg),
                    "coordinates": [
                        [lon0, lat1],
                        [lon1, lat1],
                        [lon1, lat0],
                        [lon0, lat0],
                    ],
                }
            )
    if scheme == "dark":
        layers.append(_STYLE_SWITCH_LAYER)

    fig = go.Figure(trace)
    fig.update_layout(
        template=template(scheme),
        autosize=True,
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        showlegend=False,
        # Keep the user's pan/zoom across updates; a new value moves the view
        uirevision=uirevision,
        map={"style": colors["map_style"], "layers": layers, **view},
    )
    return fig
