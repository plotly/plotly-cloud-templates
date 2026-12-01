"""
Alignment Chart

View multiple sequence alignments of genomic or proteomic sequences with the
Dash Bio AlignmentChart: pick a bundled dataset or upload a FASTA file, tune
colors, conservation and gap tracks, and inspect any residue or column.
"""

import base64
import json
import os
import re

import dash
import dash_bio
import dash_mantine_components as dmc
from dash import ALL, Input, Output, State, clientside_callback, ctx, dcc, html
from dash_iconify import DashIconify

import alignment as aln
from why_plotly import add_why_plotly, header_buttons

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "Manrope, system-ui, sans-serif"
THEME = {"fontFamily": FONT, "headings": {"fontFamily": FONT}, "primaryColor": "teal", "defaultRadius": "md"}


def _read(name):
    with open(os.path.join(HERE, "data", name), encoding="utf-8") as f:
        return f.read()


DATASETS = {
    "dataset1": {"label": "Ferredoxin sample", "file": "sample.fasta",
                 "blurb": "Plant ferredoxin proteins, pre-aligned"},
    "dataset2": {"label": "p53, unaligned", "file": "p53.fasta",
                 "blurb": "Raw p53 sequences before alignment"},
    "dataset3": {"label": "p53, aligned (Clustal)", "file": "p53_clustalo.fasta",
                 "blurb": "p53 sequences aligned with Clustal"},
}
for d in DATASETS.values():
    d["fasta"] = _read(d["file"])

COLORSCALES = [
    ("buried", "Buried"), ("cinema", "Cinema"), ("clustal2", "Clustal2"), ("clustal", "Clustal"),
    ("helix", "Helix"), ("hydro", "Hydrophobicity"), ("lesk", "Lesk"), ("mae", "Mae"),
    ("nucleotide", "Nucleotide"), ("purine", "Purine"), ("strand", "Strand"), ("taylor", "Taylor"),
    ("turn", "Turn"), ("zappo", "Zappo"),
]
CONSERVATION_COLORSCALES = [
    "Blackbody", "Bluered", "Blues", "Earth", "Electric", "Greens", "Greys", "Hot", "Jet",
    "Picnic", "Portland", "Rainbow", "RdBu", "Reds", "Viridis", "YlGnBu", "YlOrRd",
]
GAP_COLORS = ["black", "grey", "white", "turquoise", "blue", "green", "red", "purple"]

# Control id -> (chart prop, default). One place drives the chart, the reset button and the layout.
CONTROLS = {
    "ctl-colorscale": ("colorscale", "clustal2"),
    "ctl-overview": ("overview", "heatmap"),
    "ctl-textsize": ("textsize", 10),
    "ctl-consensus": ("showconsensus", True),
    "ctl-labels": ("showlabel", True),
    "ctl-ids": ("showid", True),
    "ctl-conservation": ("showconservation", True),
    "ctl-cons-method": ("conservationmethod", "entropy"),
    "ctl-cons-colorscale": ("conservationcolorscale", "Viridis"),
    "ctl-gap": ("showgap", True),
    "ctl-correctgap": ("correctgap", True),
    "ctl-groupbars": ("groupbars", False),
    "ctl-gapcolor": ("gapcolor", "grey"),
}
DEFAULT_DATASET = "dataset3"
UPLOAD_EXT = (".fasta", ".fa", ".fas", ".faa", ".fna", ".txt")

app = dash.Dash(
    __name__,
    title="Alignment Chart",
    external_stylesheets=[
        "https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800"
        "&family=JetBrains+Mono:wght@400;500;700&display=swap"
    ],
)
server = app.server


# ---------- Layout helpers ----------

def section(title, icon, children):
    return html.Div(
        [
            dmc.Group([DashIconify(icon=icon, width=15), dmc.Text(title, className="side-title")], gap=6),
            dmc.Stack(children, gap="sm"),
        ],
        className="side-section",
    )


def field(label, control, hint=None):
    return html.Div(
        [
            dmc.Text(label, className="field-label"),
            control,
            dmc.Text(hint, className="field-hint") if hint else None,
        ],
        className="field",
    )


def switch(cid, label, hint):
    return dmc.Switch(id=cid, label=label, description=hint, checked=CONTROLS[cid][1],
                      size="sm", color="teal", className="toggle")


def segmented(cid, data):
    return dmc.SegmentedControl(id=cid, data=data, value=CONTROLS[cid][1], fullWidth=True, size="xs",
                                color="teal")


def kpi(kid, label, icon):
    return dmc.GridCol(
        dmc.Paper(
            [
                dmc.Group([dmc.Text(label, className="kpi-label"),
                           html.Div(DashIconify(icon=icon, width=16), className="kpi-icon")],
                          justify="space-between", wrap="nowrap"),
                dmc.Text(id=f"{kid}-value", className="kpi-value"),
                dmc.Text(id=f"{kid}-hint", className="kpi-hint"),
            ],
            className="card kpi",
        ),
        span={"base": 6, "md": 3},
    )


# ---------- Sidebar ----------

navbar = dmc.AppShellNavbar(
    dmc.ScrollArea(
        dmc.Stack(
            [
                section("Data", "tabler:database", [
                    dmc.Select(
                        id="dataset", value=DEFAULT_DATASET, allowDeselect=False, checkIconPosition="right",
                        data=[{"value": k, "label": d["label"]} for k, d in DATASETS.items()],
                        leftSection=DashIconify(icon="tabler:dna-2", width=16),
                    ),
                    dcc.Upload(
                        id="upload",
                        children=html.Div([
                            DashIconify(icon="tabler:cloud-upload", width=22),
                            html.Div([html.B("Drop a FASTA file"), html.Span(" or browse")]),
                        ], className="dropzone-inner"),
                        className="dropzone",
                        accept=",".join(UPLOAD_EXT),
                    ),
                    html.Div(id="upload-status"),
                    html.A(
                        [DashIconify(icon="tabler:download", width=14), "Download sample file"],
                        href="/assets/sample_data/p53_clustalo.fasta", download="p53_clustalo.fasta",
                        className="side-link",
                    ),
                ]),
                section("Display", "tabler:palette", [
                    field("Residue colorscale", dmc.Select(
                        id="ctl-colorscale", value=CONTROLS["ctl-colorscale"][1], allowDeselect=False,
                        data=[{"value": v, "label": l} for v, l in COLORSCALES], searchable=True,
                    )),
                    field("Overview", segmented("ctl-overview", [
                        {"value": "heatmap", "label": "Heatmap"},
                        {"value": "slider", "label": "Slider"},
                        {"value": "none", "label": "None"},
                    ])),
                    field("Text size", dmc.Slider(
                        id="ctl-textsize", min=8, max=12, step=1, value=CONTROLS["ctl-textsize"][1],
                        marks=[{"value": v, "label": f"{v}px"} for v in range(8, 13)],
                        size="sm", color="teal", className="slider",
                    )),
                    switch("ctl-consensus", "Consensus row", "Most frequent residue per column"),
                    switch("ctl-labels", "Track labels", None),
                    switch("ctl-ids", "Sequence IDs", None),
                ]),
                section("Conservation", "tabler:chart-bar", [
                    switch("ctl-conservation", "Conservation bars", "Bar plot above the alignment"),
                    field("Method", segmented("ctl-cons-method", [
                        {"value": "entropy", "label": "Entropy"},
                        {"value": "conservation", "label": "Conservation"},
                    ]), "Normalized entropy or conservation (MLE)"),
                    field("Colorscale", dmc.Select(
                        id="ctl-cons-colorscale", value=CONTROLS["ctl-cons-colorscale"][1], allowDeselect=False,
                        data=CONSERVATION_COLORSCALES, searchable=True,
                    )),
                ]),
                section("Gaps", "tabler:separator", [
                    switch("ctl-gap", "Gap bars", "Share of gaps per column"),
                    switch("ctl-correctgap", "Penalize gaps", "Lowers conservation of gappy columns"),
                    switch("ctl-groupbars", "Group bars", "Draw gap and conservation side by side"),
                    field("Gap color", html.Div(
                        [html.Button(id={"type": "swatch", "color": c}, title=c, n_clicks=0,
                                     className="swatch", style={"--swatch": c}) for c in GAP_COLORS],
                        className="swatches",
                    )),
                    dcc.Store(id="ctl-gapcolor", data=CONTROLS["ctl-gapcolor"][1]),
                ]),
            ],
            gap="lg", p="md",
        ),
        type="auto", h="100%",
    ),
    className="navbar",
)

# ---------- Header ----------

header = dmc.AppShellHeader(
    dmc.Group(
        [
            dmc.Burger(id="burger", size="sm", hiddenFrom="sm", opened=False),
            html.Div(DashIconify(icon="tabler:dna-2", width=20), className="brand-mark"),
            dmc.Stack([dmc.Text("Alignment Chart", className="brand-name"),
                       dmc.Text("Multiple sequence alignment viewer · Dash Bio", className="brand-sub")],
                      gap=0, className="brand-text"),
            html.Div(header_buttons("dash-alignment-chart", className="header-btn"), className="header-actions"),
        ],
        gap="sm", h="100%", px="lg", wrap="nowrap",
    ),
    className="header",
)

# ---------- Main ----------

about = dmc.Modal(
    id="about",
    title=dmc.Text("About the Alignment Chart", fw=700),
    size="lg",
    children=dmc.Stack([
        dmc.Text(
            "The AlignmentChart component aligns multiple genomic or proteomic sequences from a FASTA "
            "or Clustal file. It can show subplots for gap and conservation, industry-standard residue "
            "colorscales and a consensus sequence. It renders with WebGL, so large alignments stay "
            "responsive, and you can move through long sequences with the slider or heatmap overview."
        ),
        dmc.Text(
            "Hover or click a residue to see its column in the inspector. Drag on the chart to zoom "
            "into a range of columns, and double-click to reset."
        ),
        dmc.Anchor("dash.plotly.com/dash-bio/alignmentchart",
                   href="https://dash.plotly.com/dash-bio/alignmentchart", target="_blank"),
    ], gap="sm", className="about"),
)

main = dmc.AppShellMain(
    html.Div(
        [
            dcc.Store(id="data-store"),
            dmc.Group(
                [
                    html.Div([html.H1(id="headline", className="headline"),
                              html.Div(id="subline", className="subline")]),
                    dmc.Button("Reset view", id="reset", variant="default", size="xs",
                               leftSection=DashIconify(icon="tabler:restore", width=14)),
                ],
                justify="space-between", align="flex-end", wrap="nowrap",
            ),
            dmc.Grid(
                [
                    kpi("kpi-seqs", "Sequences", "tabler:list-details"),
                    kpi("kpi-len", "Alignment length", "tabler:ruler-2"),
                    kpi("kpi-gaps", "Gap content", "tabler:separator"),
                    kpi("kpi-ident", "Identical columns", "tabler:equal"),
                ],
                gutter="md",
            ),
            dmc.Grid(
                [
                    dmc.GridCol(dmc.Paper(
                        [
                            dmc.Group(
                                [
                                    dmc.Text("Alignment", className="card-title"),
                                    dmc.Group([
                                        dmc.Text("Drag to zoom · double-click to reset", className="card-hint",
                                                 visibleFrom="md"),
                                        dmc.ActionIcon(DashIconify(icon="tabler:info-circle", width=18),
                                                       id="about-open", variant="subtle", color="gray",
                                                       **{"aria-label": "About this chart"}),
                                    ], gap=6),
                                ],
                                justify="space-between", wrap="nowrap",
                            ),
                            dcc.Loading(
                                html.Div(
                                    dash_bio.AlignmentChart(
                                        id="chart", height=640, data=DATASETS[DEFAULT_DATASET]["fasta"],
                                        **{prop: default for prop, default in CONTROLS.values()},
                                    ),
                                    className="chart-wrap",
                                ),
                                type="dot", color="#0f766e", delay_show=300,
                            ),
                        ],
                        className="card chart-card",
                    ), span={"base": 12, "lg": 9}),
                    dmc.GridCol(dmc.Paper(
                        [
                            dmc.Group([dmc.Text("Inspector", className="card-title"),
                                       html.Div(id="event-badge")], justify="space-between", wrap="nowrap"),
                            html.Div(id="inspector"),
                        ],
                        className="card",
                    ), span={"base": 12, "lg": 3}),
                ],
                gutter="md",
            ),
            about,
        ],
        className="main",
    ),
)

app.layout = dmc.MantineProvider(
    dmc.AppShell(
        [header, navbar, main],
        id="shell", header={"height": 60}, padding=0,
        navbar={"width": 300, "breakpoint": "sm", "collapsed": {"mobile": True}},
    ),
    theme=THEME, forceColorScheme="light",
)
add_why_plotly(app, "dash-alignment-chart", floating=False)


# ---------- Inspector rendering ----------

def empty_state(icon, title, text):
    return html.Div(
        [DashIconify(icon=icon, width=28), dmc.Text(title, fw=700, size="sm"), dmc.Text(text, className="card-hint")],
        className="empty",
    )


def stat(label, value, mono=False):
    return html.Div([dmc.Text(label, className="stat-label"),
                     dmc.Text(value, className="stat-value mono" if mono else "stat-value")], className="stat")


def composition(counts, total):
    gaps = counts.pop(aln.GAP, 0)
    rows = [
        html.Div(
            [
                html.Span(res, className="comp-res mono"),
                html.Div(html.Div(className="comp-fill", style={"width": f"{100 * n / total:.1f}%"}),
                         className="comp-track"),
                html.Span(f"{100 * n / total:.0f}%", className="comp-pct"),
            ],
            className="comp-row",
        )
        for res, n in counts.most_common(6)
    ]
    if gaps:
        rows.append(html.Div(
            [html.Span("gap", className="comp-res comp-gap"),
             html.Div(html.Div(className="comp-fill comp-fill-gap", style={"width": f"{100 * gaps / total:.1f}%"}),
                      className="comp-track"),
             html.Span(f"{100 * gaps / total:.0f}%", className="comp-pct")],
            className="comp-row",
        ))
    return rows


def hover_fields(text):
    """Turn the chart's '<b>Name</b>: X<br><b>Letter</b>: S' hover text into {'Name': 'X', ...}."""
    fields = {}
    for part in re.split(r"<br\s*/?>", str(text or "")):
        key, sep, value = re.sub(r"</?b>", "", part).partition(":")
        if sep and value.strip():
            fields[key.strip()] = value.strip()
    return fields


# ---------- Callbacks ----------

@app.callback(Output("shell", "navbar"), Input("burger", "opened"), State("shell", "navbar"))
def toggle_nav(opened, navbar):
    navbar["collapsed"] = {"mobile": not opened}
    return navbar


@app.callback(Output("about", "opened"), Input("about-open", "n_clicks"), prevent_initial_call=True)
def open_about(_):
    return True


@app.callback(
    Output("data-store", "data"),
    Output("upload-status", "children"),
    Input("dataset", "value"),
    Input("upload", "contents"),
    State("upload", "filename"),
)
def load_data(key, contents, filename):
    if ctx.triggered_id == "upload" and contents:
        try:
            if not filename.lower().endswith(UPLOAD_EXT):
                raise ValueError(f"Expected a FASTA file ({', '.join(UPLOAD_EXT)}).")
            text = base64.b64decode(contents.split(",", 1)[1]).decode("utf-8")
            aln.parse_fasta(text)
        except (ValueError, UnicodeDecodeError) as err:
            return dash.no_update, dmc.Alert(str(err), color="red", variant="light", className="upload-alert",
                                             icon=DashIconify(icon="tabler:alert-circle"))
        status = dmc.Badge(filename, variant="light", color="teal", radius="sm", fullWidth=True, tt="none",
                           leftSection=DashIconify(icon="tabler:file-check", width=14))
        return {"label": filename, "blurb": "Uploaded file", "fasta": text}, status
    d = DATASETS[key]
    return {"label": d["label"], "blurb": d["blurb"], "fasta": d["fasta"]}, None


@app.callback(
    Output("chart", "data"),
    Output("headline", "children"),
    Output("subline", "children"),
    Output("kpi-seqs-value", "children"), Output("kpi-seqs-hint", "children"),
    Output("kpi-len-value", "children"), Output("kpi-len-hint", "children"),
    Output("kpi-gaps-value", "children"), Output("kpi-gaps-hint", "children"),
    Output("kpi-ident-value", "children"), Output("kpi-ident-hint", "children"),
    Input("data-store", "data"),
)
def update_data(store):
    s = aln.summarize(aln.parse_fasta(store["fasta"]))
    status = (dmc.Badge("Aligned", color="teal", variant="light", radius="sm") if s["aligned"]
              else dmc.Badge("Unaligned", color="yellow", variant="light", radius="sm"))
    subline = dmc.Group([dmc.Text(store["blurb"], className="subline-text"),
                         dmc.Badge(s["kind"], color="gray", variant="light", radius="sm"), status], gap=8)
    if s["aligned"]:
        length_hint = "columns per sequence"
        ident = (f"{s['identical']:,}", f"{100 * s['identical'] / s['width']:.0f}% of columns, no gaps")
    else:
        length_hint = f"longest; shortest is {s['min_len']:,}"
        ident = ("—", "Align the sequences first")
    return (
        store["fasta"], store["label"], subline,
        f"{s['count']:,}", "records in the file",
        f"{s['width']:,}", length_hint,
        f"{s['gap_pct']:.1f}%", "of all positions are gaps",
        *ident,
    )


@app.callback(
    [Output("chart", prop) for prop, _ in CONTROLS.values()],
    [Input(cid, "data" if cid == "ctl-gapcolor" else
           "checked" if isinstance(default, bool) else "value")
     for cid, (_, default) in CONTROLS.items()],
)
def style_chart(*values):
    return list(values)


@app.callback(
    Output("ctl-gapcolor", "data"),
    Input({"type": "swatch", "color": ALL}, "n_clicks"),
    Input("reset", "n_clicks"),
    prevent_initial_call=True,
)
def pick_gap_color(clicks, _):
    if ctx.triggered_id == "reset":
        return CONTROLS["ctl-gapcolor"][1]
    if not ctx.triggered_id or not any(clicks):
        return dash.no_update
    return ctx.triggered_id["color"]


@app.callback(
    Output({"type": "swatch", "color": ALL}, "className"),
    Input("ctl-gapcolor", "data"),
)
def mark_swatch(color):
    return ["swatch active" if c == color else "swatch" for c in GAP_COLORS]


RESETTABLE = {cid: default for cid, (_, default) in CONTROLS.items() if cid != "ctl-gapcolor"}


@app.callback(
    [Output(cid, "checked" if isinstance(default, bool) else "value") for cid, default in RESETTABLE.items()],
    Input("reset", "n_clicks"),
    prevent_initial_call=True,
)
def reset(_):
    return list(RESETTABLE.values())


@app.callback(
    Output("inspector", "children"),
    Output("event-badge", "children"),
    Input("chart", "eventDatum"),
    Input("data-store", "data"),
)
def inspect(datum, store):
    idle = empty_state("tabler:hand-click", "Nothing selected",
                       "Hover or click a residue to see what sits in that column.")
    if ctx.triggered_id == "data-store" or not datum:
        return idle, None
    try:
        event = json.loads(datum)
    except (TypeError, ValueError):
        return idle, None

    kind = event.get("eventType") if isinstance(event, dict) else None
    if not kind:  # raw Plotly relayout events (autosize, dragmode) carry nothing to inspect
        return dash.no_update, dash.no_update
    badge = dmc.Badge(kind, variant="light", radius="sm",
                      color={"Click": "teal", "Hover": "gray", "Zoom": "indigo"}.get(kind, "gray"))

    if kind == "Zoom":
        start = max(int(round(event.get("xStart", 0) or 0)) + 1, 1)
        end = int(round(event.get("xEnd", 0) or 0)) + 1
        return html.Div([stat("Visible columns", f"{start:,} – {end:,}"),
                         stat("Window", f"{max(end - start + 1, 0):,} columns")], className="stats"), badge
    if kind == "Autoscale":
        return empty_state("tabler:zoom-reset", "View reset", "Showing the full alignment."), badge

    x = event.get("x")
    if not isinstance(x, (int, float)):
        return dash.no_update, dash.no_update

    records = aln.parse_fasta(store["fasta"])
    col = int(x)
    width = max(len(s) for _, s in records)
    track = event.get("name", "—")
    detail = [stat("Column", f"{col + 1:,} of {width:,}"), stat("Track", track)]
    if track == "Annotations":
        info = hover_fields(event.get("text"))
        detail = [
            stat("Residue", info.get("Letter", "—"), mono=True),
            stat("Column", f"{col + 1:,} of {width:,}"),
            stat("Sequence", info.get("Name", "—")),
            stat("Organism", info.get("Organism", "—")),
        ]
    elif isinstance(event.get("y"), (int, float)):
        detail.append(stat(f"{track} value", f"{event['y']:.3f}"))

    counts = aln.column(records, col) if 0 <= col < width else None
    body = [html.Div(detail, className="stats")]
    if counts:
        top_res, top_n = max(((r, n) for r, n in counts.items() if r != aln.GAP),
                             key=lambda t: t[1], default=("—", 0))
        body += [
            dmc.Divider(my="sm"),
            dmc.Group([dmc.Text("Column composition", className="stat-label"),
                       dmc.Text(f"consensus {top_res}", className="card-hint mono")], justify="space-between"),
            html.Div(composition(counts, len(records)), className="comp"),
            dmc.Text(f"{top_n} of {len(records)} sequences share the top residue.", className="card-hint"),
        ]
    return body, badge


# Size the chart to the viewport so the alignment uses the available height
clientside_callback(
    """
    function(_) {
        const h = () => Math.max(window.innerHeight - 420, 480);
        if (!window._alnResize) {
            window._alnResize = true;
            window.addEventListener('resize', () => dash_clientside.set_props('chart', {height: h()}));
        }
        return h();
    }
    """,
    Output("chart", "height"),
    Input("data-store", "data"),
)


if __name__ == "__main__":
    app.run(debug=True, port=8050)
