"""
App callbacks
"""
import time

import datashader as ds
import dash_mantine_components as dmc
import pandas as pd
from dash import ALL, ClientsideFunction, Input, Output, State, callback, clientside_callback, ctx, dcc, no_update
from dash.exceptions import PreventUpdate
from dash_iconify import DashIconify

from dash_opencellid import data, regions
from dash_opencellid.data import get_dataset
from dash_opencellid.figures import (
    MAX_POINTS,
    build_created_histogram,
    build_map,
    build_range_histogram,
    format_distance,
)
from dash_opencellid.theme import RADIO_CATEGORIES, RADIO_COLORS, RADIO_LABELS
from dash_opencellid.utils import epsg_4326_to_3857

# Width of the Datashader image rendered for the map. Its height follows the shape of
# the area in view so that pixels stay square.
MAP_IMAGE_WIDTH = 1200
# Largest number of towers that can be exported to CSV at once
EXPORT_LIMIT = 100_000


def _compact(n):
    """Format a count compactly: 1234 -> 1.2K, 3456789 -> 3.5M"""
    for divisor, suffix in [(1e9, "B"), (1e6, "M"), (1e3, "K")]:
        if n >= divisor:
            return f"{n / divisor:.1f}".rstrip("0").rstrip(".") + suffix
    return f"{n:,}"


# ---------------------------------------------------------------------------
# Dataset loading, theme, and navigation
# ---------------------------------------------------------------------------


@callback(
    Output("data-status", "children"),
    Output("data-status-card", "style"),
    Output("data-loader", "style"),
    Output("data-ready", "data"),
    Output("data-poll", "disabled"),
    Output("data-heartbeat", "data"),
    Output("data-title", "children"),
    Input("data-poll", "n_intervals"),
)
def poll_data_status(_):
    """Show the dataset loading progress until it is ready"""
    heartbeat = time.time() * 1000
    if data.is_ready():
        return no_update, {"display": "none"}, no_update, True, True, heartbeat, no_update
    if data.error is not None:
        # Stop polling, but keep the error on screen
        return (
            data.status, None, {"display": "none"}, False, True, heartbeat,
            "Couldn't load the dataset",
        )
    return data.status, None, None, False, False, heartbeat, "Preparing the dataset"


# While loading, warn when the server stops answering the status requests (e.g. it ran
# out of memory and is restarting), instead of showing the last status forever
clientside_callback(
    """
    function (_, heartbeat) {
        const seconds = heartbeat ? Math.round((Date.now() - heartbeat) / 1000) : 0;
        if (seconds < 20) {
            return [null, {display: "none"}];
        }
        return [
            `The server hasn't answered for ${seconds} seconds. It may have run out ` +
            "of memory and be restarting: check the app's runtime logs and app size.",
            {display: "block"},
        ];
    }
    """,
    Output("data-connection", "children"),
    Output("data-connection", "style"),
    Input("data-poll", "n_intervals"),
    State("data-heartbeat", "data"),
)


@callback(
    Output("color-scheme", "data"),
    Input("theme-toggle", "n_clicks"),
    State("color-scheme", "data"),
    prevent_initial_call=True,
)
def toggle_color_scheme(_, scheme):
    return "light" if scheme == "dark" else "dark"


@callback(
    Output("mantine-provider", "forceColorScheme"),
    Output("theme-toggle", "children"),
    Input("color-scheme", "data"),
)
def apply_color_scheme(scheme):
    icon = "tabler:sun" if scheme == "dark" else "tabler:moon"
    return scheme or "light", DashIconify(icon=icon, width=18)


@callback(
    Output("app-shell", "navbar"),
    Input("burger", "opened"),
    State("app-shell", "navbar"),
)
def toggle_navbar(opened, navbar):
    return {**navbar, "collapsed": {"mobile": not opened}}


# ---------------------------------------------------------------------------
# Filters
# ---------------------------------------------------------------------------


def _triggered_by_click():
    """False when a pattern-matching input fired only because it was (re)rendered"""
    return bool(ctx.triggered and ctx.triggered[0]["value"])


@callback(
    Output("radio-filter", "value"),
    Output("range-histogram", "selectedData"),
    Output("created-histogram", "selectedData"),
    Input("clear-radio", "n_clicks"),
    Input("clear-range", "n_clicks"),
    Input("clear-created", "n_clicks"),
    Input("clear-all", "n_clicks"),
    Input({"type": "remove-filter", "filter": ALL}, "n_clicks"),
    Input({"type": "radio-only", "radio": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def clear_filters(*_):
    """Clear the filter whose button was clicked, or all of them"""
    if not _triggered_by_click():
        raise PreventUpdate
    trigger = ctx.triggered_id
    if trigger == "clear-all":
        return RADIO_CATEGORIES, None, None
    if isinstance(trigger, dict) and trigger["type"] == "radio-only":
        return [trigger["radio"]], no_update, no_update
    name = trigger["filter"] if isinstance(trigger, dict) else trigger.removeprefix("clear-")
    return (
        RADIO_CATEGORIES if name == "radio" else no_update,
        None if name == "range" else no_update,
        None if name == "created" else no_update,
    )


@callback(
    Output("map-view", "data"),
    Output("map-revision", "data"),
    Output("region-select", "value"),
    Input("map-graph", "relayoutData"),
    Input("region-select", "value"),
    Input("reset-map", "n_clicks"),
    Input("clear-all", "n_clicks"),
    Input({"type": "remove-filter", "filter": ALL}, "n_clicks"),
    State("map-revision", "data"),
    prevent_initial_call=True,
)
def sync_map_view(relayout_data, region, _reset, _clear_all, _remove, revision):
    """
    Keep track of the map area to render: the area the user panned/zoomed to, a
    region picked from the list, or None for the whole world. Changing the revision
    moves the map to the view in the figure instead of keeping the user's view.
    """
    trigger = ctx.triggered_id
    if trigger in ("reset-map", "clear-all") or (
        isinstance(trigger, dict) and trigger["filter"] == "view" and _triggered_by_click()
    ):
        return None, revision + 1, None
    if trigger == "region-select":
        if not region:
            raise PreventUpdate
        bounds, view = regions.region_view(region)
        return {"bounds": bounds, "view": view, "jump": True}, revision + 1, no_update
    if trigger == "map-graph":
        coordinates = (relayout_data or {}).get("map._derived", {}).get("coordinates")
        if not coordinates:
            # A map event that doesn't move the view, e.g. a resize
            raise PreventUpdate
        lons, lats = zip(*coordinates)
        bounds = [
            [max(min(lons), -180), max(min(lats), -85)],
            [min(max(lons), 180), min(max(lats), 85)],
        ]
        view = {"zoom": relayout_data.get("map.zoom"), "center": relayout_data.get("map.center")}
        return {"bounds": bounds, "view": view}, no_update, no_update
    raise PreventUpdate


def _histogram_selection(selected_data):
    """Return the (start, end) of a histogram's box selection, or None"""
    if not selected_data or "range" not in selected_data:
        return None
    start, end = selected_data["range"]["x"]
    return (start, end) if start <= end else (end, start)


@callback(
    Output("active-filters", "children"),
    Input("radio-filter", "value"),
    Input("range-histogram", "selectedData"),
    Input("created-histogram", "selectedData"),
    Input("map-view", "data"),
    State("region-select", "value"),
)
def show_active_filters(radios, selected_range, selected_created, map_view, region):
    """Summarize the active filters as removable pills"""
    pills = []
    if set(radios or []) != set(RADIO_CATEGORIES):
        names = [RADIO_LABELS[r] for r in RADIO_CATEGORIES if r in (radios or [])]
        pills.append(("radio", "tabler:antenna", ", ".join(names) if names else "No radio"))
    log10_range = _histogram_selection(selected_range)
    if log10_range:
        start, end = (format_distance(10**v) for v in log10_range)
        pills.append(("range", "tabler:wifi", f"{start} – {end}"))
    created = _histogram_selection(selected_created)
    if created:
        start, end = (pd.Timestamp(v).year for v in created)
        pills.append(("created", "tabler:calendar", f"{start}" if start == end else f"{start} – {end}"))
    if map_view:
        pills.append(("view", "tabler:map-pin", regions.LABELS.get(region, "Map area")))

    if not pills:
        return dmc.Text("No filters. Showing every tower in the world.", size="xs", c="dimmed")
    return dmc.Group(
        [
            dmc.Badge(
                label,
                variant="default",
                size="lg",
                radius="xl",
                tt="none",
                fw=500,
                className="filter-pill",
                leftSection=DashIconify(icon=icon, width=13),
                rightSection=dmc.ActionIcon(
                    DashIconify(icon="tabler:x", width=12),
                    id={"type": "remove-filter", "filter": name},
                    variant="transparent",
                    color="gray",
                    size="xs",
                    **{"aria-label": f"Remove {label} filter"},
                ),
            )
            for name, icon, label in pills
        ],
        gap=6,
    )


# ---------------------------------------------------------------------------
# Charts and map
# ---------------------------------------------------------------------------


def _filter_rows(df, radio_values, selected_range, selected_created):
    """
    Return the mask of the rows matching the signal range and year added selections
    (None when there are none), the matching slices of the pre-computed histogram, and
    the selected radio technologies
    """
    mask = None
    range_slice = created_slice = slice(None, None)
    log10_range = _histogram_selection(selected_range)
    if log10_range:
        range_slice = slice(*log10_range)
        mask = df["log10_range"].between(*log10_range)
    created = _histogram_selection(selected_created)
    if created:
        created = pd.to_datetime(list(created)).as_unit("ns")
        created_slice = slice(*created)
        created_mask = df["created"].between(*created.asi8)
        mask = created_mask if mask is None else mask & created_mask

    available = get_dataset("total_radio_counts").index
    selected = set(radio_values or [])
    radios = [radio for radio in available if radio in selected]
    return mask, range_slice, created_slice, radios


def _map_area(map_view):
    """
    Return the area to render, in EPSG:4326 and EPSG:3857, clipped to the data, and
    the center/zoom to show
    """
    data_4326 = get_dataset("data_4326")
    if not map_view:
        center = get_dataset("data_center_4326")[0]
        view = {
            "zoom": 1,
            "pitch": 0,
            "bearing": 0,
            "center": {"lon": center[0], "lat": center[1]},
        }
        return data_4326, get_dataset("data_3857"), view
    (lon0, lat0), (lon1, lat1) = map_view["bounds"]
    bounds_4326 = [
        [max(lon0, data_4326[0][0]), max(lat0, data_4326[0][1])],
        [min(lon1, data_4326[1][0]), min(lat1, data_4326[1][1])],
    ]
    return bounds_4326, epsg_4326_to_3857(bounds_4326), map_view["view"]


def _in_view(df, bounds_3857, radios, mask):
    (x0, y0), (x1, y1) = bounds_3857
    in_view = (
        df["x_3857"].between(x0, x1) & df["y_3857"].between(y0, y1) & df["radio"].isin(radios)
    )
    return in_view if mask is None else in_view & mask


@callback(
    Output("selected-count", "children"),
    Output("selected-share", "children"),
    Output("selected-progress", "value"),
    Output("selected-count-skeleton", "visible"),
    *[Output(f"radio-count-{radio}", "children") for radio in RADIO_CATEGORIES],
    *[Output(f"radio-bar-{radio}", "style") for radio in RADIO_CATEGORIES],
    Output("map-mode", "children"),
    Output("export-button", "disabled"),
    Output("export-tooltip", "label"),
    Output("map-graph", "figure"),
    Output("range-histogram", "figure"),
    Output("created-histogram", "figure"),
    Input("map-view", "data"),
    Input("radio-filter", "value"),
    Input("range-histogram", "selectedData"),
    Input("created-histogram", "selectedData"),
    Input("data-ready", "data"),
    Input("color-scheme", "data"),
    State("map-revision", "data"),
)
def update_plots(
    map_view,
    radio_values,
    selected_range,
    selected_created,
    data_ready,
    scheme,
    revision,
):
    if not data_ready or not data.wait_until_ready(timeout=20):
        raise PreventUpdate

    df = get_dataset("cell_towers_df")
    bounds_4326, bounds_3857, view = _map_area(map_view)
    (x0, y0), (x1, y1) = bounds_3857
    mask, range_slice, created_slice, radios = _filter_rows(
        df, radio_values, selected_range, selected_created
    )

    # Count the towers in view of each radio technology
    map_columns = ["x_3857", "y_3857", "radio"]
    towers = df[map_columns] if mask is None else df.loc[mask, map_columns]
    height = int(MAP_IMAGE_WIDTH * (y1 - y0) / max(x1 - x0, 1))
    canvas = ds.Canvas(
        plot_width=MAP_IMAGE_WIDTH,
        plot_height=min(max(height, 200), 1600),
        x_range=(x0, x1),
        y_range=(y0, y1),
    )
    agg_all = canvas.points(towers, x="x_3857", y="y_3857", agg=ds.count_cat("radio"))
    counts_in_view = agg_all.sum(["y_3857", "x_3857"]).to_series()
    agg = agg_all.sel(radio=radios)
    n_selected = int(counts_in_view.reindex(radios, fill_value=0).sum())

    # Few enough towers in view to draw each one with a tooltip
    points = None
    if 0 < n_selected <= MAX_POINTS:
        points = df[_in_view(df, bounds_3857, radios, mask)]

    map_figure = build_map(
        view, bounds_4326, agg if n_selected else None, points, revision, scheme
    )
    # After a jump to a region, assets/map.js reports the exact area in view
    map_figure.update_layout(meta={"reportView": bool(map_view and map_view.get("jump"))})

    # Histograms of the selection, from the pre-computed range/created/radio counts
    counts = get_dataset("range_created_radio_agg")
    range_histogram = build_range_histogram(
        get_dataset("total_range_counts"),
        counts.sel(radio=radios, created=created_slice).sum(["radio", "created"]).to_series(),
        selected_range,
        scheme,
    )
    created_histogram = build_created_histogram(
        get_dataset("total_created_counts"),
        counts.sel(radio=radios, log10_range=range_slice).sum(["radio", "log10_range"]).to_series(),
        selected_created,
        scheme,
    )

    # Towers in view of each technology, whether or not it is selected
    view_total = int(counts_in_view.sum())
    radio_counts, radio_bars = [], []
    for radio in RADIO_CATEGORIES:
        count = int(counts_in_view.get(radio, 0))
        share = count / view_total * 100 if view_total else 0
        radio_counts.append(_compact(count))
        radio_bars.append(
            {
                "width": f"{max(share, 0.8 if count else 0):.1f}%",
                "background": RADIO_COLORS[radio],
                "opacity": 1 if radio in radios else 0.25,
            }
        )

    if points is not None:
        mode = [
            DashIconify(icon="tabler:pointer", width=14),
            f"{n_selected:,} individual towers. Hover one for details.",
        ]
    elif n_selected:
        mode = [
            DashIconify(icon="tabler:zoom-in", width=14),
            f"Density view. Zoom in to {MAX_POINTS:,} towers or fewer to inspect them.",
        ]
    else:
        mode = [
            DashIconify(icon="tabler:filter-off", width=14),
            "No towers match the filters in this area.",
        ]

    can_export = 0 < n_selected <= EXPORT_LIMIT
    export_label = (
        f"Download the {n_selected:,} towers in view (CSV)"
        if can_export
        else f"Zoom in or filter to {_compact(EXPORT_LIMIT)} towers or fewer to download"
    )

    total = len(df)
    share = n_selected / total * 100 if total else 0
    share_text = "<0.1%" if 0 < share < 0.1 else f"{share:.1f}%"
    return (
        f"{n_selected:,}",
        f"{share_text} of {total:,} towers worldwide",
        share,
        False,
        *radio_counts,
        *radio_bars,
        mode,
        not can_export,
        export_label,
        map_figure,
        range_histogram,
        created_histogram,
    )


# See assets/map.js
clientside_callback(
    ClientsideFunction(namespace="cellTowers", function_name="syncMap"),
    Output("map-sync", "data"),
    Input("map-graph", "figure"),
)


@callback(
    Output("export-download", "data"),
    Input("export-button", "n_clicks"),
    State("map-view", "data"),
    State("radio-filter", "value"),
    State("range-histogram", "selectedData"),
    State("created-histogram", "selectedData"),
    prevent_initial_call=True,
)
def export_csv(_, map_view, radio_values, selected_range, selected_created):
    """Download the towers that are in view and match the filters"""
    if not data.is_ready():
        raise PreventUpdate
    df = get_dataset("cell_towers_df")
    _, bounds_3857, _ = _map_area(map_view)
    mask, _, _, radios = _filter_rows(df, radio_values, selected_range, selected_created)
    in_view = _in_view(df, bounds_3857, radios, mask)
    if not 0 < in_view.sum() <= EXPORT_LIMIT:
        raise PreventUpdate

    towers = df[in_view]
    export = pd.DataFrame(
        {
            "radio": towers["radio"].astype(str),
            "operator": towers["Description"],
            "status": towers["Status"],
            "mcc": towers["mcc"],
            "mnc": towers["net"],
            "lat": towers["lat"].round(5),
            "lon": towers["lon"].round(5),
            "range_m": (10 ** towers["log10_range"]).round().astype("int64"),
            "added": pd.to_datetime(towers["created"]).dt.date,
        }
    )
    return dcc.send_data_frame(export.to_csv, "cell_towers.csv", index=False)
