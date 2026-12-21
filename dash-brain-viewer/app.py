import json
import os
import re

import dash_mantine_components as dmc
import plotly.graph_objects as go
from dash import ALL, Dash, Input, Output, Patch, State, ctx, dcc, html, no_update
from plotly.colors import get_colorscale

from mni import BRAIN_COLORSCALE, DATASETS, create_mesh_data
from mri import CROSSHAIR, PLANES, clamp_point, plane_title, point_from_click, slice_figure
from why_plotly import add_why_plotly, header_buttons

app = Dash(__name__, title="MRI Reconstruction")
server = app.server

GITHUB_LINK = os.environ.get(
    "GITHUB_LINK",
    "https://github.com/plotly/dash-sample-apps/tree/master/apps/dash-brain-viewer",
)

DATASET_OPTIONS = [
    ("human_atlas", "Brain Atlas"),
    ("human", "Cortical Thickness"),
    ("mouse", "Mouse Brain"),
]
DEFAULT_DATASET = "human_atlas"
MRI_DATASETS = {"human_atlas", "human"}  # surfaces in MNI space, so they line up with the MRI template
DEFAULT_CURSOR = [-38.0, -24.0, 58.0]  # left precentral gyrus

# Camera presets (MNI axes: +x right, +y anterior, +z superior)
VIEWS = {
    "Left": dict(eye=dict(x=-2.1, y=0, z=0), up=dict(x=0, y=0, z=1)),
    "Right": dict(eye=dict(x=2.1, y=0, z=0), up=dict(x=0, y=0, z=1)),
    "Top": dict(eye=dict(x=0, y=0, z=2.1), up=dict(x=0, y=1, z=0)),
    "Bottom": dict(eye=dict(x=0, y=0, z=-2.1), up=dict(x=0, y=1, z=0)),
    "Front": dict(eye=dict(x=0, y=2.1, z=0), up=dict(x=0, y=0, z=1)),
    "Back": dict(eye=dict(x=0, y=-2.1, z=0), up=dict(x=0, y=0, z=1)),
}

COLORSCALES = ["Brain", "Viridis", "Plasma", "Inferno", "Cividis", "Turbo", "Spectral", "RdBu", "Portland", "Greys"]

ANNOTATION_TEXT = "Click here to annotate<br>(Click point to remove)"
ANNOTATION_TEXT_KEY = re.compile(r"^scene\.annotations\[(\d+)\]\.text$")

# Warm the mesh cache so the first page load is fast (shared across workers with --preload)
for _key in DATASETS:
    create_mesh_data(_key)


# ---------- figure helpers ----------

def resolve_colorscale(name: str, reverse: bool = False) -> list:
    scale = BRAIN_COLORSCALE if name == "Brain" else get_colorscale(name)
    if reverse:
        scale = [[1 - pos, color] for pos, color in reversed(scale)]
    return scale


def swatch(name: str, reverse: bool = False, class_name: str = "swatch"):
    """Colorscale drawn as discrete colour blocks, like the original dash-colorscales picker."""
    return html.Div(
        [html.Span(style={"background": color}) for _, color in resolve_colorscale(name, reverse)],
        className=class_name,
    )


def marker_props(markers: list[dict]) -> dict:
    return {
        "x": [m["x"] for m in markers],
        "y": [m["y"] for m in markers],
        "z": [m["z"] for m in markers],
    }


def annotations(markers: list[dict]) -> list[dict]:
    return [
        dict(
            x=m["x"], y=m["y"], z=m["z"], text=m["text"],
            ay=-100,
            font=dict(color="black"),
            bgcolor="white", bordercolor="black", borderwidth=1, borderpad=5,
            arrowcolor="white", arrowwidth=2, arrowhead=0,
            captureevents=True,
        )
        for m in markers
    ]


AXIS = dict(
    showbackground=True,
    backgroundcolor="#141414",
    gridcolor="rgb(255, 255, 255)",
    zerolinecolor="rgb(255, 255, 255)",
)


def cursor_props(cursor, dataset) -> dict:
    return {"x": [cursor[0]], "y": [cursor[1]], "z": [cursor[2]], "visible": dataset in MRI_DATASETS}


def build_figure(dataset: str, colorscale: list, markers: list[dict], cursor=DEFAULT_CURSOR) -> go.Figure:
    fig = go.Figure(create_mesh_data(dataset))
    fig.data[0].colorscale = colorscale
    fig.add_scatter3d(
        **marker_props(markers),
        mode="markers",
        name="Marker",
        marker=dict(size=14, color="#ff7f0e", line=dict(width=3)),
        hovertemplate="Click point to remove annotation<extra></extra>",
    )
    # Cursor shared with the MRI slices (trace index = len(mesh traces) + 1)
    fig.add_scatter3d(**cursor_props(cursor, dataset), mode="markers", name="Cursor", hoverinfo="skip",
                      marker=dict(size=7, color=CROSSHAIR, symbol="diamond", line=dict(width=1, color="white")))
    fig.update_layout(
        template="none",
        uirevision=dataset,
        margin=dict(t=0, b=0, l=0, r=0),
        font=dict(size=12, color="white", family="Open Sans, sans-serif"),
        showlegend=False,
        plot_bgcolor="#141414",
        paper_bgcolor="#141414",
        scene=dict(
            xaxis=AXIS, yaxis=AXIS, zaxis=AXIS,
            aspectratio=dict(x=1, y=1.2, z=1),
            camera=dict(eye=dict(x=1.25, y=1.25, z=1.25)),
            annotations=annotations(markers),
        ),
    )
    return fig


# ---------- layout ----------

def subheader(title, hint=None):
    children = [html.Span(title, className="subheader")]
    if hint:
        children += [html.Span(" | ", className="divider"), html.Span(hint, className="small-text")]
    return html.Div(children, className="subheader-row")


header = html.Header(
    [
        html.Div(
            [
                html.Div(
                    [
                        html.A(
                            html.Img(src=app.get_asset_url("dash-logo-white.png"), alt="Plotly",
                                     className="dash-logo"),
                            href="https://plotly.com/dash/", target="_blank",
                        ),
                        html.H4("MRI Reconstruction"),
                    ],
                    className="header__title",
                ),
                html.P(
                    "Click the brain to annotate it and move the MRI cursor. Drag to rotate, or pick a view.",
                    className="header__info",
                ),
            ]
        ),
        html.Div(header_buttons("dash-brain-viewer", className="header__button"), className="header__actions"),
    ],
    className="header",
)

left = html.Main(
    [
        header,
        html.Div(
            [
                dcc.Graph(
                    id="brain-graph",
                    figure=build_figure(DEFAULT_DATASET, BRAIN_COLORSCALE, []),
                    config={
                        "edits": {"annotationText": True},
                        "scrollZoom": True,
                        "displaylogo": False,
                        "modeBarButtonsToRemove": ["resetCameraLastSave3d"],
                    },
                    className="brain-graph",
                ),
                html.Div(
                    [html.Button(name, id={"type": "view", "name": name}, n_clicks=0, className="view-btn")
                     for name in VIEWS],
                    className="view-bar",
                ),
            ],
            className="graph__container",
        ),
        html.Section(
            [
                html.Div(
                    [html.Span("MRI slices", className="slices__title"),
                     html.Span(" · MNI152 template, 1 mm · click a slice to move the cursor", className="small-text"),
                     html.Span(id="cursor-readout", className="cursor-readout")],
                    className="slices__head",
                ),
                html.Div(
                    [
                        html.Div(
                            [html.Div(id=f"title-{plane}", className="slice__title"),
                             dcc.Graph(id=f"slice-{plane}", config={"displayModeBar": False}, className="slice__graph")],
                            className="slice",
                        )
                        for plane in PLANES
                    ],
                    id="slices-grid",
                    className="slices__grid",
                ),
                html.Div("MRI slices are shown for the human datasets, whose surfaces are in MNI space.",
                         id="slices-note", className="slices__note", style={"display": "none"}),
            ],
            className="slices",
        ),
    ],
    className="app__left__section",
)

colorscale_menu = dmc.Menu(
    [
        dmc.MenuTarget(html.Button(id="colorscale-current", className="colorscale-button")),
        dmc.MenuDropdown(
            [
                dmc.MenuItem(
                    dmc.Group([swatch(name, class_name="swatch swatch-sm"), dmc.Text(name, size="sm")],
                              gap="sm", wrap="nowrap"),
                    id={"type": "colorscale-option", "name": name},
                )
                for name in COLORSCALES
            ]
        ),
    ],
    position="bottom-start",
    shadow="md",
)

right = html.Aside(
    [
        html.Div(
            [
                subheader("Click colorscale to change"),
                dmc.Group(
                    [colorscale_menu, dmc.Switch(id="reverse", label="Reverse", size="sm", color="#BA2456")],
                    gap="lg",
                ),
            ],
            className="block",
        ),
        html.Div(
            [
                subheader("Select option"),
                dmc.RadioGroup(
                    dmc.Group([dmc.Radio(label=label, value=value, color="#BA2456")
                               for value, label in DATASET_OPTIONS], gap="lg"),
                    id="dataset",
                    value=DEFAULT_DATASET,
                ),
            ],
            className="block",
        ),
        html.Div(
            [subheader("Click data", "Click on points in the graph."), html.Pre(id="click-data", className="info__container")],
            className="block block-fill",
        ),
        html.Div(
            [subheader("Relayout data", "Drag the graph corners to rotate it."),
             html.Pre(id="relayout-data", className="info__container")],
            className="block block-fill",
        ),
        html.Div(
            [
                "Dash/Python code on ",
                html.A("GitHub", href=GITHUB_LINK, target="_blank", className="red-ish"),
                ". Brain data from McGill's ACE Lab ",
                html.A("Surface Viewer", href="https://brainbrowser.cbrain.mcgill.ca/surface-viewer#ct",
                       target="_blank", className="red-ish"),
                ". MRI slices: ",
                html.A("MNI ICBM152 2009a", href="https://www.bic.mni.mcgill.ca/ServicesAtlases/ICBM152NLin2009",
                       target="_blank", className="red-ish"),
                " template (Fonov et al. 2011), as packaged with nilearn.",
            ],
            className="credits",
        ),
    ],
    className="app__right__section",
)

app.layout = dmc.MantineProvider(
    html.Div(
        [left, right, dcc.Store(id="markers", data=[]), dcc.Store(id="colorscale", data="Brain"),
         dcc.Store(id="cursor", data=DEFAULT_CURSOR)],
        className="page",
    ),
    theme={"fontFamily": "Open Sans, sans-serif"},
    forceColorScheme="dark",
)
add_why_plotly(app, "dash-brain-viewer", floating=False)


# ---------- callbacks ----------

@app.callback(
    Output("markers", "data"),
    Input("brain-graph", "clickData"),
    Input("brain-graph", "relayoutData"),
    Input("dataset", "value"),
    State("markers", "data"),
    prevent_initial_call=True,
)
def update_markers(click_data, relayout_data, dataset, markers):
    if ctx.triggered_id == "dataset":
        return []

    if "brain-graph.relayoutData" in ctx.triggered_prop_ids:
        # Persist label text edited directly on the graph
        changed = False
        for key, value in (relayout_data or {}).items():
            match = ANNOTATION_TEXT_KEY.match(key)
            if match and int(match[1]) < len(markers):
                markers[int(match[1])]["text"] = value
                changed = True
        return markers if changed else no_update

    if not click_data or not click_data.get("points"):
        return no_update

    point = click_data["points"][0]
    marker_trace = len(create_mesh_data(dataset))
    curve = point.get("curveNumber")
    if curve == marker_trace:
        # A repeated or stale click can name a marker that is already gone
        index = point.get("pointNumber")
        if index is None or not 0 <= index < len(markers):
            return no_update
        markers.pop(index)
    elif curve is not None and curve < marker_trace and all(k in point for k in ("x", "y", "z")):
        # Only clicks on the brain surface add a marker (not the cursor trace)
        markers.append({"x": point["x"], "y": point["y"], "z": point["z"], "text": ANNOTATION_TEXT})
    else:
        return no_update
    return markers


@app.callback(
    Output("brain-graph", "figure"),
    Input("dataset", "value"),
    Input("colorscale", "data"),
    Input("reverse", "checked"),
    Input("markers", "data"),
    Input("cursor", "data"),
    prevent_initial_call=True,
)
def update_figure(dataset, colorscale_name, reverse, markers, cursor):
    colorscale = resolve_colorscale(colorscale_name, reverse)
    if "dataset.value" in ctx.triggered_prop_ids:
        return build_figure(dataset, colorscale, markers, cursor)

    # Patch only what changed so the (large) mesh isn't re-sent to the browser
    fig = Patch()
    fig["data"][0]["colorscale"] = colorscale
    marker_trace = len(create_mesh_data(dataset))
    for dim, values in marker_props(markers).items():
        fig["data"][marker_trace][dim] = values
    fig["layout"]["scene"]["annotations"] = annotations(markers)
    for key, value in cursor_props(cursor, dataset).items():
        fig["data"][marker_trace + 1][key] = value
    return fig


@app.callback(
    Output("brain-graph", "figure", allow_duplicate=True),
    Output({"type": "view", "name": ALL}, "className"),
    Input({"type": "view", "name": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def set_view(clicks):
    if not ctx.triggered_id or not any(clicks):
        return no_update, no_update
    name = ctx.triggered_id["name"]
    camera = json.loads(json.dumps(VIEWS[name]))
    # A tiny per-click offset makes a repeated click re-apply the view after the user has rotated
    camera["eye"] = {k: v * (1 + 1e-6 * (sum(clicks) % 7)) for k, v in camera["eye"].items()}
    camera["center"] = dict(x=0, y=0, z=0)
    fig = Patch()
    fig["layout"]["scene"]["camera"] = camera
    return fig, ["view-btn is-active" if n == name else "view-btn" for n in VIEWS]


@app.callback(
    Output("cursor", "data"),
    Input("brain-graph", "clickData"),
    *[Input(f"slice-{plane}", "clickData") for plane in PLANES],
    State("cursor", "data"),
    State("dataset", "value"),
    prevent_initial_call=True,
)
def move_cursor(brain_click, *args):
    *slice_clicks, cursor, dataset = args
    trigger = ctx.triggered_id
    if trigger == "brain-graph":
        if dataset not in MRI_DATASETS or not brain_click or not brain_click.get("points"):
            return no_update
        point = brain_click["points"][0]
        if point["curveNumber"] >= len(create_mesh_data(dataset)) or not all(k in point for k in "xyz"):
            return no_update  # a marker (or a click without coordinates), not the cortex
        return clamp_point([point["x"], point["y"], point["z"]])
    for plane, click in zip(PLANES, slice_clicks):
        if trigger == f"slice-{plane}":
            new = point_from_click(plane, click, cursor)
            return new if new else no_update
    return no_update


@app.callback(
    *[Output(f"slice-{plane}", "figure") for plane in PLANES],
    *[Output(f"title-{plane}", "children") for plane in PLANES],
    Output("cursor-readout", "children"),
    Output("slices-grid", "style"),
    Output("slices-note", "style"),
    Input("cursor", "data"),
    Input("dataset", "value"),
)
def update_slices(cursor, dataset):
    if dataset not in MRI_DATASETS:
        return (*[no_update] * len(PLANES), *[no_update] * len(PLANES), "", {"display": "none"}, {})
    figs = [slice_figure(plane, cursor) for plane in PLANES]
    titles = [plane_title(plane, cursor) for plane in PLANES]
    readout = "Cursor  " + ", ".join(f"{round(c)}" for c in cursor) + " mm"
    return (*figs, *titles, readout, {}, {"display": "none"})


@app.callback(
    Output("colorscale", "data"),
    Input({"type": "colorscale-option", "name": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def pick_colorscale(_clicks):
    if not ctx.triggered_id or not any(_clicks):
        return no_update
    return ctx.triggered_id["name"]


@app.callback(
    Output("colorscale-current", "children"),
    Input("colorscale", "data"),
    Input("reverse", "checked"),
)
def show_colorscale(name, reverse):
    return swatch(name, reverse)


@app.callback(Output("click-data", "children"), Input("brain-graph", "clickData"))
def display_click_data(click_data):
    return json.dumps(click_data, indent=4)


@app.callback(Output("relayout-data", "children"), Input("brain-graph", "relayoutData"))
def display_relayout_data(relayout_data):
    return json.dumps(relayout_data, indent=4)


if __name__ == "__main__":
    app.run(debug=True)
