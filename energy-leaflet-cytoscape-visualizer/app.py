"""Dash Cytoscape + Leaflet + Context Menu demo for designing a BT (low-voltage)
distribution network. UI chrome is built entirely with Dash Mantine Components.

Left panel   : pick a transformer, see network stats, display options, legend.
Center map   : the network overlaid on a real basemap (CyLeaflet),
               right-click a node/edge to edit the topology (context menu).
Right panel  : the same network as a clean tree; the downstream subtree of the
               current selection is highlighted.
Bottom-left  : selection KPIs and downstream connection points.
Bottom-right : daily profile of the aggregated downstream load (kVA).
"""
import copy
import math
import time

import dash
import dash_cytoscape as cyto
import dash_leaflet as dl
import dash_mantine_components as dmc
import plotly.graph_objects as go
from dash import Input, Output, State, callback_context, dcc, html, no_update
from dash.exceptions import PreventUpdate
from dash_iconify import DashIconify

import data as netdata
from why_plotly import add_why_plotly, header_buttons

cyto.load_extra_layouts()
dmc.add_figure_templates()

NETWORK = netdata.build_network()
PR_IDS = netdata.all_pr_ids(NETWORK)
LOAD_DF = netdata.build_load_curves(PR_IDS)

DEFAULT_TRANSFO = next(iter(NETWORK))

MAP_ID = "network-map"
MAP_CY_ID = {"id": MAP_ID, "component": "cyleaflet", "sub": "cy"}

# Palette (kept in one place so the map, tree, legend and chart agree)
C_TRANSFO = "#e03131"
C_POLE = "#495057"
C_PR = "#4263eb"
C_EDGE = "#f59f00"
C_SELECT = "#7048e8"
C_ACCENT = "#4c6ef5"

CONTEXT_MENU_ITEMS = [
    {
        "id": "add-node",
        "label": "Add node here",
        "tooltipText": "Add a new pole at this location",
        "availableOn": ["canvas"],
    },
    {
        "id": "edit-edge",
        "label": "Edit conductor",
        "tooltipText": "Change the length and conductor type",
        "availableOn": ["edge"],
    },
    {
        "id": "split-edge",
        "label": "Split edge",
        "tooltipText": "Insert a node in the middle of this edge",
        "availableOn": ["edge"],
    },
    {
        "id": "revert-edge",
        "label": "Reverse direction",
        "tooltipText": "Reverse the direction of this edge",
        "availableOn": ["edge"],
    },
    {
        "id": "remove-edge",
        "label": "Remove edge",
        "tooltipText": "Remove this edge",
        "availableOn": ["edge"],
    },
    {
        "id": "link-nodes",
        "label": "Link to selected node",
        "tooltipText": "Draw an edge between the last selected node and this node",
        "availableOn": ["node"],
    },
]

BASEMAPS = {
    # "light" reuses the OSM tiles; a CSS filter (.basemap-light in style.css) mutes them.
    "light": dict(
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        maxZoom=19,
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    ),
    "streets": dict(
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        maxZoom=19,
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    ),
    "satellite": dict(
        url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        maxZoom=19,
        attribution="Tiles &copy; Esri",
    ),
}

CONVERSION_FACTOR = 20037508.34


def xy_to_lonlat(x, y):
    """Inverse of CyLeaflet's lonLatToXY (EPSG:3857 with Cytoscape's flipped y axis).
    Must match dash_cytoscape's JS `xYToLonLat` exactly, or new nodes land in the
    wrong hemisphere and the map auto-fits to the whole world."""
    lon = x * 180.0 / CONVERSION_FACTOR
    lat = math.atan(math.exp(-y * math.pi / CONVERSION_FACTOR)) * 360.0 / math.pi - 90.0
    return lon, lat


def _id_selector(prefix, ids):
    return ", ".join(f'{prefix}[id = "{i}"]' for i in ids)


def build_stylesheet(show_labels, highlight=None):
    """Cytoscape stylesheet. `highlight` = (node_ids, edge_ids) fades everything
    except that subgraph."""
    label_style = (
        {
            "label": "data(label)",
            "font-size": 9,
            "font-weight": 600,
            "color": "#343a40",
            "text-background-color": "#ffffff",
            "text-background-opacity": 0.85,
            "text-background-padding": 2,
            "text-background-shape": "roundrectangle",
        }
        if show_labels
        else {"label": ""}
    )
    sheet = [
        {
            "selector": "node",
            "style": {**label_style, "text-valign": "top", "text-margin-y": -5},
        },
        {
            "selector": 'node[kind = "transfo"]',
            "style": {
                "shape": "triangle",
                "background-color": C_TRANSFO,
                "border-color": "#ffffff",
                "border-width": 2,
                "width": 24,
                "height": 22,
            },
        },
        {
            "selector": 'node[kind = "pole"]',
            "style": {
                "shape": "ellipse",
                "background-color": C_POLE,
                "border-color": "#ffffff",
                "border-width": 2,
                "width": 13,
                "height": 13,
            },
        },
        {
            "selector": 'node[kind = "pr"]',
            "style": {
                "shape": "round-rectangle",
                "background-color": "#ffffff",
                "border-color": C_PR,
                "border-width": 2.5,
                "width": 13,
                "height": 13,
            },
        },
        {
            "selector": 'node[kind = "boundary"]',
            "style": {"opacity": 0, "width": 1, "height": 1, "events": "no"},
        },
        {
            "selector": "edge",
            "style": {
                "width": 2.5,
                "line-color": C_EDGE,
                "target-arrow-color": C_EDGE,
                "target-arrow-shape": "triangle",
                "arrow-scale": 0.8,
                "curve-style": "straight",
            },
        },
    ]
    if highlight:
        node_ids, edge_ids = highlight
        sheet.append({"selector": "node, edge", "style": {"opacity": 0.22}})
        if node_ids:
            sheet.append({"selector": _id_selector("node", node_ids), "style": {"opacity": 1}})
        if edge_ids:
            sheet.append(
                {
                    "selector": _id_selector("edge", edge_ids),
                    "style": {"opacity": 1, "width": 3.5},
                }
            )
        sheet.append({"selector": 'node[kind = "boundary"]', "style": {"opacity": 0}})
    sheet += [
        {
            "selector": "node:selected",
            "style": {"border-color": C_SELECT, "border-width": 4, "overlay-opacity": 0},
        },
        {
            "selector": "edge:selected",
            "style": {"line-color": C_SELECT, "target-arrow-color": C_SELECT, "width": 4},
        },
    ]
    return sheet


def elements_index(elements):
    nodes, edges = {}, {}
    for el in elements:
        d = el["data"]
        if "source" in d:
            edges[d["id"]] = el
        else:
            nodes[d["id"]] = el
    return nodes, edges


def downstream_subgraph(elements, start_id):
    """Return (node_ids, edge_ids) reachable from start_id following edge direction."""
    if not start_id:
        return set(), set()
    _, edges = elements_index(elements)
    adjacency = {}
    for e in edges.values():
        adjacency.setdefault(e["data"]["source"], []).append((e["data"]["target"], e["data"]["id"]))

    seen, edge_ids, stack = set(), set(), [start_id]
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        for nxt, eid in adjacency.get(cur, []):
            edge_ids.add(eid)
            stack.append(nxt)
    return seen, edge_ids


def downstream_pr_ids(elements, start_id):
    nodes, _ = elements_index(elements)
    reach, _ = downstream_subgraph(elements, start_id)
    result = []
    for nid in reach:
        node = nodes.get(nid)
        if node is not None and (node["data"].get("kind") == "pr" or node["data"].get("also_pr")):
            result.append(nid)
    return sorted(result)


def selection_subgraph(selection, elements):
    """Downstream subgraph for a node or edge selection (an edge includes itself)."""
    if not selection:
        return set(), set()
    if selection["kind"] == "edge":
        _, edges = elements_index(elements)
        edge = edges.get(selection["id"])
        if not edge:
            return set(), set()
        node_ids, edge_ids = downstream_subgraph(elements, edge["data"]["target"])
        return node_ids | {edge["data"]["source"]}, edge_ids | {selection["id"]}
    return downstream_subgraph(elements, selection["id"])


def apply_context_menu_action(menu_item_id, ctx, elements, last_node_id):
    """Return updated elements, or None if nothing changed."""
    elements = copy.deepcopy(elements)
    nodes, edges = elements_index(elements)

    if menu_item_id == "add-node":
        lon, lat = xy_to_lonlat(ctx["x"], ctx["y"])
        new_id = "N" + str(int(time.time() * 1000))[-8:]
        elements.append(
            {"data": {"id": new_id, "label": new_id, "kind": "pole", "lat": lat, "lon": lon}}
        )
        return elements

    if menu_item_id == "remove-edge":
        eid = ctx["elementId"]
        return [e for e in elements if e["data"]["id"] != eid]

    if menu_item_id == "revert-edge":
        eid = ctx["elementId"]
        for e in elements:
            if e["data"]["id"] == eid:
                e["data"]["source"], e["data"]["target"] = (
                    e["data"]["target"],
                    e["data"]["source"],
                )
        return elements

    if menu_item_id == "split-edge":
        eid, src, tgt = ctx["elementId"], ctx["edgeSource"], ctx["edgeTarget"]
        src_node, tgt_node = nodes.get(src), nodes.get(tgt)
        if src_node is None or tgt_node is None:
            return None
        mid_lat = (src_node["data"]["lat"] + tgt_node["data"]["lat"]) / 2
        mid_lon = (src_node["data"]["lon"] + tgt_node["data"]["lon"]) / 2
        new_id = "N" + str(int(time.time() * 1000))[-8:]
        elements = [e for e in elements if e["data"]["id"] != eid]
        elements.append(
            {"data": {"id": new_id, "label": new_id, "kind": "pole", "lat": mid_lat, "lon": mid_lon}}
        )
        elements.append(
            {"data": {"id": f"e-{src}-{new_id}", "source": src, "target": new_id, "kind": "conductor"}}
        )
        elements.append(
            {"data": {"id": f"e-{new_id}-{tgt}", "source": new_id, "target": tgt, "kind": "conductor"}}
        )
        return elements

    if menu_item_id == "link-nodes":
        tgt = ctx["elementId"]
        if not last_node_id or last_node_id not in nodes or last_node_id == tgt or tgt not in nodes:
            return None
        new_edge_id = f"e-{last_node_id}-{tgt}-link"
        if new_edge_id in edges:
            return None
        elements.append(
            {"data": {"id": new_edge_id, "source": last_node_id, "target": tgt, "kind": "conductor"}}
        )
        return elements

    return None


MAP_ZOOM_OUT_PAD = 0.6  # fraction of the network's own lat/lon span added as margin
MIN_PAD_DEG = 0.0008  # floor so a tiny/single-node network still gets some margin


def with_map_padding(elements):
    """Append two invisible nodes that widen the auto-fit bounding box, so the
    CyLeaflet map shows some margin around the network instead of a tight crop."""
    lats = [e["data"]["lat"] for e in elements if "source" not in e["data"] and "lat" in e["data"]]
    lons = [e["data"]["lon"] for e in elements if "source" not in e["data"] and "lon" in e["data"]]
    if not lats:
        return elements
    pad_lat = max((max(lats) - min(lats)) * MAP_ZOOM_OUT_PAD, MIN_PAD_DEG)
    pad_lon = max((max(lons) - min(lons)) * MAP_ZOOM_OUT_PAD, MIN_PAD_DEG)
    padding_nodes = [
        {"data": {"id": "__pad_nw", "kind": "boundary", "lat": max(lats) + pad_lat, "lon": min(lons) - pad_lon}},
        {"data": {"id": "__pad_se", "kind": "boundary", "lat": min(lats) - pad_lat, "lon": max(lons) + pad_lon}},
    ]
    return elements + padding_nodes


def make_cy_leaflet(elements, show_labels, basemap="light"):
    return cyto.CyLeaflet(
        id=MAP_ID,
        cytoscape_props={
            "elements": with_map_padding(elements),
            "stylesheet": build_stylesheet(show_labels),
            "contextMenu": CONTEXT_MENU_ITEMS,
            "boxSelectionEnabled": False,
        },
        tiles=dl.TileLayer(**BASEMAPS.get(basemap, BASEMAPS["light"])),
        width="100%",
        height="100%",
    )


LAYOUT_OPTIONS = [
    {"label": "Tree (dagre)", "value": "dagre"},
    {"label": "Breadth-first", "value": "breadthfirst"},
    {"label": "Force-directed", "value": "cose"},
    {"label": "Circle", "value": "circle"},
]

app = dash.Dash(__name__)
app.title = "LV Network Studio"
server = app.server


# ---------------------------------------------------------------------------
# Small UI helpers
# ---------------------------------------------------------------------------
def icon(name, size=16, **kw):
    return DashIconify(icon=name, width=size, **kw)


def section_label(text):
    return dmc.Text(text, size="xs", fw=700, tt="uppercase", c="dimmed", lts="0.04em")


def panel_header(title, icon_name, subtitle=None, right=None):
    return dmc.Group(
        justify="space-between",
        wrap="nowrap",
        gap="sm",
        className="panel-header",
        children=[
            dmc.Group(
                gap=10,
                wrap="nowrap",
                children=[
                    dmc.ThemeIcon(icon(icon_name, 16), variant="light", radius="md", size=30),
                    dmc.Stack(
                        gap=0,
                        children=[
                            dmc.Text(title, fw=700, size="sm", lh=1.3),
                            dmc.Text(subtitle, size="xs", c="dimmed", lh=1.3) if subtitle else None,
                        ],
                    ),
                ],
            ),
            right,
        ],
    )


def panel(children, className="", **style):
    return html.Div(children, className=f"panel {className}".strip(), style=style or None)


def stat_tile(label, value_id, icon_name, color):
    return dmc.Paper(
        className="stat-tile",
        p="xs",
        radius="md",
        children=dmc.Group(
            gap=8,
            wrap="nowrap",
            children=[
                dmc.ThemeIcon(icon(icon_name, 14), variant="light", color=color, radius="md", size=26),
                dmc.Stack(
                    gap=0,
                    children=[
                        dmc.Text("-", id=value_id, fw=700, size="sm", lh=1.2),
                        dmc.Text(label, size="10px", c="dimmed", lh=1.2),
                    ],
                ),
            ],
        ),
    )


def kpi(label, value_id, hint_id=None, color=None):
    return dmc.Paper(
        className="kpi",
        p="sm",
        radius="md",
        children=[
            dmc.Text(label, size="xs", c="dimmed", fw=600),
            dmc.Text("-", id=value_id, fz=20, fw=800, lh=1.25, **({"c": color} if color else {})),
            dmc.Text("", id=hint_id, size="xs", c="dimmed") if hint_id else None,
        ],
    )


def legend_item(swatch_class, label, color):
    return dmc.Group(
        gap=8,
        wrap="nowrap",
        children=[
            html.Span(className=f"swatch {swatch_class}", style={"--c": color}),
            dmc.Text(label, size="xs"),
        ],
    )


def tip(kbd, text):
    return dmc.Group(
        gap=8,
        wrap="nowrap",
        align="flex-start",
        children=[dmc.Kbd(kbd, size="xs", className="tip-kbd"), dmc.Text(text, size="xs", c="dimmed", lh=1.4)],
    )


# ---------------------------------------------------------------------------
# Panels
# ---------------------------------------------------------------------------
control_panel = panel(
    className="control-panel",
    children=dmc.ScrollArea(
        type="auto",
        offsetScrollbars=True,
        style={"height": "100%"},
        children=dmc.Stack(
            gap="md",
            p="md",
            children=[
                dmc.Stack(
                    gap=6,
                    children=[
                        section_label("Transformer"),
                        dmc.Select(
                            id="transfo-search",
                            data=list(NETWORK),
                            value=DEFAULT_TRANSFO,
                            placeholder="Search transformer...",
                            leftSection=icon("tabler:search", 15),
                            searchable=True,
                            allowDeselect=False,
                            nothingFoundMessage="No transformer found",
                        ),
                        dmc.Text(id="transfo-note", size="xs", c="dimmed"),
                    ],
                ),
                dmc.SimpleGrid(
                    cols=2,
                    spacing=8,
                    verticalSpacing=8,
                    children=[
                        stat_tile("PRs", "stat-pr", "tabler:home-bolt", "indigo"),
                        stat_tile("Poles", "stat-pole", "tabler:circle-dot", "gray"),
                        stat_tile("Conductors", "stat-edge", "tabler:line", "yellow"),
                        stat_tile("Cable length", "stat-length", "tabler:ruler-measure", "teal"),
                    ],
                ),
                dmc.Divider(),
                dmc.Stack(
                    gap=10,
                    children=[
                        section_label("Display"),
                        dmc.Switch(id="show-labels", label="Show node labels", checked=True, size="sm"),
                        dmc.Stack(
                            gap=4,
                            children=[
                                dmc.Text("Basemap", size="xs", fw=600),
                                dmc.SegmentedControl(
                                    id="basemap",
                                    value="light",
                                    fullWidth=True,
                                    size="xs",
                                    radius="md",
                                    data=[
                                        {"label": "Light", "value": "light"},
                                        {"label": "Streets", "value": "streets"},
                                        {"label": "Satellite", "value": "satellite"},
                                    ],
                                ),
                            ],
                        ),
                        dmc.Select(
                            id="layout-dropdown",
                            label="Topology layout",
                            data=LAYOUT_OPTIONS,
                            value="dagre",
                            allowDeselect=False,
                            size="sm",
                            styles={"label": {"fontSize": 12, "fontWeight": 600, "marginBottom": 4}},
                        ),
                    ],
                ),
                dmc.Paper(
                    id="edit-edge-panel",
                    withBorder=True,
                    radius="md",
                    p="sm",
                    className="edit-edge-panel",
                    style={"display": "none"},
                    children=dmc.Stack(
                        gap="xs",
                        children=[
                            dmc.Group(
                                gap=6,
                                children=[icon("tabler:edit", 15, color=C_ACCENT), dmc.Text("Edit conductor", fw=700, size="sm")],
                            ),
                            dmc.Text(id="edit-edge-name", size="xs", c="dimmed"),
                            dmc.NumberInput(id="edit-edge-length", label="Length (m)", min=0, size="xs"),
                            dmc.Select(
                                id="edit-edge-conductor",
                                label="Conductor type",
                                data=netdata.CONDUCTOR_TYPES,
                                size="xs",
                            ),
                            dmc.Group(
                                grow=True,
                                gap="xs",
                                children=[
                                    dmc.Button("Apply", id="edit-edge-apply", n_clicks=0, size="xs"),
                                    dmc.Button("Cancel", id="edit-edge-cancel", n_clicks=0, variant="default", size="xs"),
                                ],
                            ),
                        ],
                    ),
                ),
                dmc.Divider(),
                dmc.Stack(
                    gap=8,
                    children=[
                        section_label("Legend"),
                        legend_item("tri", "Transformer", C_TRANSFO),
                        legend_item("dot", "Pole / junction", C_POLE),
                        legend_item("sq", "Connection point (PR)", C_PR),
                        legend_item("line", "Conductor (flow direction)", C_EDGE),
                    ],
                ),
                dmc.Divider(),
                dmc.Stack(
                    gap=8,
                    children=[
                        section_label("Editing on the map"),
                        tip("Click", "Select a node or conductor to see its downstream load."),
                        tip("Right-click", "Empty map: add a pole. Conductor: edit, split, reverse or remove it."),
                        tip("Right-click", "Node: link it to the last node you clicked."),
                    ],
                ),
            ],
        ),
    ),
)

map_panel = panel(
    className="map-panel",
    children=[
        panel_header("Geographic view", "tabler:map-2", "Right-click to edit the network"),
        html.Div(
            className="panel-body",
            children=html.Div(
                id="map-container",
                className="basemap-light",
                style={"height": "100%", "width": "100%"},
                children=make_cy_leaflet(NETWORK[DEFAULT_TRANSFO], True),
            ),
        ),
    ],
)

tree_panel = panel(
    className="tree-panel",
    children=[
        panel_header(
            "Network topology",
            "tabler:hierarchy-2",
            "Downstream of the selection is highlighted",
        ),
        html.Div(
            className="panel-body",
            children=cyto.Cytoscape(
                id="tree-view",
                elements=NETWORK[DEFAULT_TRANSFO],
                layout={"name": "dagre", "rankDir": "TB", "spacingFactor": 1.1},
                stylesheet=build_stylesheet(True),
                style={"width": "100%", "height": "100%"},
                minZoom=0.3,
                maxZoom=3,
            ),
        ),
    ],
)

info_panel = panel(
    className="info-panel",
    children=[
        panel_header(
            "Selection",
            "tabler:pointer",
            "Click any node or conductor",
            right=dmc.Badge(
                "-",
                id="current-selection",
                variant="light",
                size="lg",
                radius="sm",
                leftSection=html.Span(id="current-selection-icon"),
                style={"textTransform": "none"},
            ),
        ),
        dmc.ScrollArea(
            type="auto",
            offsetScrollbars=True,
            className="panel-body",
            children=dmc.Stack(
                gap="sm",
                p="md",
                pt=4,
                children=[
                    dmc.SimpleGrid(
                        cols={"base": 2, "sm": 4},
                        spacing=8,
                        verticalSpacing=8,
                        children=[
                            kpi("Peak load", "peak-display", "peak-time", color="indigo"),
                            kpi("Average load", "avg-display", "avg-hint"),
                            kpi("Load factor", "lf-display", "lf-hint"),
                            kpi("Downstream PRs", "pr-count", "pr-hint"),
                        ],
                    ),
                    dmc.Stack(
                        gap=6,
                        children=[
                            section_label("Downstream connection points"),
                            dmc.Group(id="downstream-pr-display", gap=6),
                        ],
                    ),
                ],
            ),
        ),
    ],
)

chart_panel = panel(
    className="chart-panel",
    children=[
        panel_header(
            "Downstream load profile",
            "tabler:chart-area-line",
            "Daily range and mean of the aggregated load, Jun 2022 - May 2023",
        ),
        html.Div(
            className="panel-body",
            children=dcc.Graph(
                id="load-chart",
                style={"height": "100%"},
                config={"displayModeBar": False, "responsive": True},
            ),
        ),
    ],
)

app.layout = dmc.MantineProvider(
    theme={
        "primaryColor": "indigo",
        "defaultRadius": "md",
        "fontFamily": "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif",
        "headings": {"fontFamily": "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"},
    },
    children=html.Div(
        className="app-shell",
        children=[
            html.Header(
                className="app-header",
                children=[
                    dmc.Group(
                        gap=12,
                        wrap="nowrap",
                        className="app-header-title",
                        children=[
                            html.Div(icon("tabler:bolt", 22, color="#ffffff"), className="app-logo"),
                            dmc.Stack(
                                gap=0,
                                style={"minWidth": 0},
                                children=[
                                    dmc.Title("LV Network Studio", order=4, c="white", lh=1.2),
                                    dmc.Text(
                                        "Design and inspect low-voltage distribution networks",
                                        size="xs",
                                        c="indigo.1",
                                    ),
                                ],
                            ),
                        ],
                    ),
                    html.Div(
                        header_buttons("energy-leaflet-cytoscape-visualizer", className="header-btn"),
                        className="header-actions",
                    ),
                ],
            ),
            html.Main(
                className="app-grid",
                children=[control_panel, map_panel, tree_panel, info_panel, chart_panel],
            ),
            dcc.Store(id="network-elements", data=NETWORK[DEFAULT_TRANSFO]),
            dcc.Store(id="selected-transfo", data=DEFAULT_TRANSFO),
            dcc.Store(id="last-tapped-node", data=DEFAULT_TRANSFO),
            dcc.Store(id="current-selection-store", data={"id": DEFAULT_TRANSFO, "kind": "node"}),
            dcc.Store(id="downstream-pr-store", data=[]),
            dcc.Store(id="edit-edge-target"),
        ],
    ),
)
add_why_plotly(app, "energy-leaflet-cytoscape-visualizer", floating=False)


# ---------------------------------------------------------------------------
# Transformer search
# ---------------------------------------------------------------------------
@app.callback(
    Output("selected-transfo", "data"),
    Output("network-elements", "data", allow_duplicate=True),
    Output("current-selection-store", "data", allow_duplicate=True),
    Input("transfo-search", "value"),
    prevent_initial_call=True,
)
def pick_transfo(tid):
    if not tid or tid not in NETWORK:
        raise PreventUpdate
    return tid, NETWORK[tid], {"id": tid, "kind": "node"}


@app.callback(
    Output("transfo-note", "children"),
    Input("selected-transfo", "data"),
)
def show_transfo_note(tid):
    meta = netdata.TRANSFO_META.get(tid, {})
    parts = [f"{meta.get('area', '')}, Montreal"]
    if meta.get("note"):
        parts.append(meta["note"].capitalize())
    return " · ".join(parts)


@app.callback(
    Output("stat-pr", "children"),
    Output("stat-pole", "children"),
    Output("stat-edge", "children"),
    Output("stat-length", "children"),
    Input("network-elements", "data"),
)
def network_stats(elements):
    nodes, edges = elements_index(elements or [])
    n_pr = sum(1 for n in nodes.values() if n["data"].get("kind") == "pr" or n["data"].get("also_pr"))
    n_pole = sum(1 for n in nodes.values() if n["data"].get("kind") == "pole")
    length = sum(e["data"].get("length_m") or 0 for e in edges.values())
    return str(n_pr), str(n_pole), str(len(edges)), f"{length:,.0f} m"


# ---------------------------------------------------------------------------
# Render the map (CyLeaflet) and the tree view whenever the data changes
# ---------------------------------------------------------------------------
@app.callback(
    Output("map-container", "children"),
    Output("map-container", "className"),
    Input("network-elements", "data"),
    Input("show-labels", "checked"),
    Input("basemap", "value"),
    # The initial map in the layout already matches these defaults; re-rendering it on
    # load races Leaflet's first fit and throws "_leaflet_pos" errors.
    prevent_initial_call=True,
)
def render_map(elements, show_labels, basemap):
    basemap = basemap or "light"
    return make_cy_leaflet(elements or [], bool(show_labels), basemap), f"basemap-{basemap}"


@app.callback(
    Output("tree-view", "elements"),
    Output("tree-view", "layout"),
    Input("network-elements", "data"),
    Input("layout-dropdown", "value"),
)
def render_tree(elements, layout_name):
    layout = {"name": layout_name or "dagre", "animate": True, "animationDuration": 350, "fit": True, "padding": 24}
    if layout_name == "dagre":
        layout.update(rankDir="TB", spacingFactor=1.1)
    return elements or [], layout


@app.callback(
    Output("tree-view", "stylesheet"),
    Input("show-labels", "checked"),
    Input("current-selection-store", "data"),
    Input("network-elements", "data"),
)
def style_tree(show_labels, selection, elements):
    highlight = selection_subgraph(selection, elements or [])
    return build_stylesheet(bool(show_labels), highlight if highlight[0] or highlight[1] else None)


# ---------------------------------------------------------------------------
# Context menu (add/remove/revert/edit/split/link)
# ---------------------------------------------------------------------------
EDIT_PANEL_SHOWN = {"display": "block"}
EDIT_PANEL_HIDDEN = {"display": "none"}


@app.callback(
    Output("network-elements", "data", allow_duplicate=True),
    Output("edit-edge-panel", "style"),
    Output("edit-edge-target", "data"),
    Output("edit-edge-length", "value"),
    Output("edit-edge-conductor", "value"),
    Output("edit-edge-name", "children"),
    Input(MAP_CY_ID, "contextMenuData"),
    State("network-elements", "data"),
    State("last-tapped-node", "data"),
    prevent_initial_call=True,
)
def handle_context_menu(ctx, elements, last_node_id):
    if not ctx:
        raise PreventUpdate

    if ctx["menuItemId"] == "edit-edge":
        _, edges = elements_index(elements or [])
        edge = edges.get(ctx["elementId"])
        if not edge:
            raise PreventUpdate
        d = edge["data"]
        return (
            no_update,
            EDIT_PANEL_SHOWN,
            ctx["elementId"],
            d.get("length_m"),
            d.get("conductor_type"),
            f"{d['source']} → {d['target']}",
        )

    new_elements = apply_context_menu_action(ctx["menuItemId"], ctx, elements or [], last_node_id)
    if new_elements is None:
        raise PreventUpdate
    return new_elements, EDIT_PANEL_HIDDEN, None, no_update, no_update, no_update


@app.callback(
    Output("network-elements", "data", allow_duplicate=True),
    Output("edit-edge-panel", "style", allow_duplicate=True),
    Input("edit-edge-apply", "n_clicks"),
    State("edit-edge-target", "data"),
    State("edit-edge-length", "value"),
    State("edit-edge-conductor", "value"),
    State("network-elements", "data"),
    prevent_initial_call=True,
)
def apply_edit_edge(n_clicks, edge_id, length, conductor, elements):
    if not n_clicks or not edge_id:
        raise PreventUpdate
    elements = copy.deepcopy(elements)
    for e in elements:
        if e["data"].get("id") == edge_id:
            if length is not None:
                e["data"]["length_m"] = length
            if conductor is not None:
                e["data"]["conductor_type"] = conductor
    return elements, EDIT_PANEL_HIDDEN


@app.callback(
    Output("edit-edge-panel", "style", allow_duplicate=True),
    Input("edit-edge-cancel", "n_clicks"),
    prevent_initial_call=True,
)
def cancel_edit_edge(n_clicks):
    if not n_clicks:
        raise PreventUpdate
    return EDIT_PANEL_HIDDEN


# ---------------------------------------------------------------------------
# Selection tracking (map + tree) -> downstream PR computation
# ---------------------------------------------------------------------------
@app.callback(
    Output("last-tapped-node", "data"),
    Output("current-selection-store", "data", allow_duplicate=True),
    Input(MAP_CY_ID, "tapNodeData"),
    Input(MAP_CY_ID, "tapEdgeData"),
    Input("tree-view", "tapNodeData"),
    Input("tree-view", "tapEdgeData"),
    prevent_initial_call=True,
)
def track_selection(map_node, map_edge, tree_node, tree_edge):
    # prop_id looks like "tree-view.tapNodeData" or '{"component":...}.tapEdgeData'
    prop_id = callback_context.triggered[0]["prop_id"]
    _, _, prop_name = prop_id.rpartition(".")

    if prop_id.startswith("tree-view."):
        data = tree_node if prop_name == "tapNodeData" else tree_edge
    else:
        data = map_node if prop_name == "tapNodeData" else map_edge
    kind = "node" if prop_name == "tapNodeData" else "edge"

    if not data or data.get("kind") == "boundary":
        raise PreventUpdate

    selection = {"id": data.get("id"), "kind": kind}
    last_node = data.get("id") if kind == "node" else no_update
    return last_node, selection


CHART_LAYOUT = dict(
    template="mantine_light",
    margin={"l": 48, "r": 16, "t": 8, "b": 28},
    yaxis={"title": {"text": "kVA", "font": {"size": 11}}, "rangemode": "tozero", "gridcolor": "#eef0f4"},
    xaxis={"showgrid": False},
    hovermode="x unified",
    showlegend=True,
    legend={"orientation": "h", "x": 1, "xanchor": "right", "y": 1.02, "yanchor": "bottom", "font": {"size": 11}},
    font={"family": "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"},
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
)


def empty_figure(message):
    fig = go.Figure()
    fig.update_layout(**CHART_LAYOUT)
    fig.update_layout(
        xaxis={"visible": False},
        yaxis={"visible": False},
        annotations=[
            {
                "text": message,
                "showarrow": False,
                "xref": "paper",
                "yref": "paper",
                "x": 0.5,
                "y": 0.5,
                "font": {"size": 13, "color": "#868e96"},
            }
        ],
    )
    return fig


def make_chart(series):
    daily = series.resample("D").agg(["min", "mean", "max"])
    peak_ts = series.idxmax()
    fig = go.Figure(
        [
            go.Scatter(
                x=daily.index, y=daily["max"], mode="lines",
                line={"width": 0.8, "color": "rgba(76, 110, 245, 0.45)"},
                name="Daily max", hovertemplate="%{y:.1f} kVA", showlegend=False,
            ),
            go.Scatter(
                x=daily.index, y=daily["min"], mode="lines", line={"width": 0},
                fill="tonexty", fillcolor="rgba(76, 110, 245, 0.18)",
                name="Daily range", hovertemplate="%{y:.1f} kVA",
            ),
            go.Scatter(
                x=daily.index, y=daily["mean"], mode="lines",
                line={"width": 2, "color": C_ACCENT}, name="Daily mean", hovertemplate="%{y:.1f} kVA",
            ),
            go.Scatter(
                x=[peak_ts], y=[series.max()], mode="markers",
                marker={"size": 9, "color": C_TRANSFO, "line": {"width": 2, "color": "white"}},
                name="Peak", hovertemplate="%{y:.1f} kVA",
            ),
        ]
    )
    fig.update_layout(**CHART_LAYOUT)
    fig.update_xaxes(hoverformat="%a %d %b %Y")
    return fig


SELECTION_ICONS = {"node": "tabler:circle-dot", "edge": "tabler:line"}


@app.callback(
    Output("current-selection", "children"),
    Output("current-selection", "color"),
    Output("current-selection-icon", "children"),
    Output("downstream-pr-display", "children"),
    Output("downstream-pr-store", "data"),
    Output("load-chart", "figure"),
    Output("peak-display", "children"),
    Output("peak-time", "children"),
    Output("avg-display", "children"),
    Output("avg-hint", "children"),
    Output("lf-display", "children"),
    Output("lf-hint", "children"),
    Output("pr-count", "children"),
    Output("pr-hint", "children"),
    Input("current-selection-store", "data"),
    Input("network-elements", "data"),
)
def update_selection_display(selection, elements):
    no_pr = [dmc.Text("No connection points downstream", size="xs", c="dimmed")]
    if not selection:
        return ("-", "gray", None, no_pr, [], empty_figure("Select a node or conductor"),
                "-", "", "-", "", "-", "", "0", "")

    start_id = selection["id"]
    if selection["kind"] == "edge":
        _, edges = elements_index(elements or [])
        edge = edges.get(start_id)
        start_id = edge["data"]["target"] if edge else None
    pr_ids = downstream_pr_ids(elements or [], start_id)

    label = selection["id"]
    badge_color = "indigo" if selection["kind"] == "node" else "yellow"
    sel_icon = icon(SELECTION_ICONS[selection["kind"]], 12)
    pr_badges = (
        [dmc.Badge(pr, variant="outline", color="indigo", size="sm", radius="sm") for pr in pr_ids]
        if pr_ids
        else no_pr
    )

    cols = [c for c in pr_ids if c in LOAD_DF.columns]
    pr_hint = "metered" if cols else "none metered"
    if not cols:
        return (label, badge_color, sel_icon, pr_badges, pr_ids,
                empty_figure("No metered connection points downstream of this selection"),
                "-", "", "-", "", "-", "", str(len(pr_ids)), pr_hint)

    series = LOAD_DF[cols].sum(axis=1)
    peak, avg = series.max(), series.mean()
    peak_ts = series.idxmax()
    return (
        label,
        badge_color,
        sel_icon,
        pr_badges,
        pr_ids,
        make_chart(series),
        f"{peak:.1f} kVA",
        peak_ts.strftime("%d %b %Y, %H:%M"),
        f"{avg:.1f} kVA",
        "over 12 months",
        f"{avg / peak:.0%}",
        "average / peak",
        str(len(pr_ids)),
        pr_hint,
    )


if __name__ == "__main__":
    app.run(debug=True, port=8080)
