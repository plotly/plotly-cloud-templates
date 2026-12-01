"""Medicare Provider Charges: what hospitals bill vs. what they're paid (CMS inpatient data, FY2016)."""

import glob
import math
import os
from functools import lru_cache

import dash
import dash_ag_grid as dag
import pandas as pd
import plotly.graph_objects as go
from dash import ALL, Input, Output, State, ctx, dcc, html, no_update

from why_plotly import add_why_plotly, header_buttons

app = dash.Dash(__name__)
app.title = "Medicare Provider Charges"
server = app.server

APP_DIR = "medical-charges"
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "processed")

# Colours. Billed/paid is a validated categorical pair; maps use single-hue sequential ramps.
CHARGE = "#1F78D1"
PAYMENT = "#E8590C"
INK = "#0F172A"
MUTED = "#64748B"
GRID = "#E2E8F0"
SEQ_LIGHT = [[0, "#D6E6F8"], [0.5, "#5A9FE0"], [1, "#0B3D7A"]]  # on white
SEQ_DARK = [[0, "#1B3A63"], [0.5, "#3D7FC9"], [1, "#A9D2FF"]]  # on the navy hero
FONT = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"

REGION = "Hospital Referral Region (HRR) Description"
DRG = "DRG Definition"
CHARGES = "Average Covered Charges"
TOTAL = "Average Total Payments"
MEDICARE = "Average Medicare Payments"
DISCHARGES = "Total Discharges"
NUMERIC = [CHARGES, TOTAL, MEDICARE, DISCHARGES, "lat", "lon"]

METRICS = {CHARGES: "Billed", TOTAL: "Total paid", MEDICARE: "Medicare paid"}

STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DC": "District of Columbia", "DE": "Delaware",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "MA": "Massachusetts", "MD": "Maryland", "ME": "Maine", "MI": "Michigan", "MN": "Minnesota",
    "MO": "Missouri", "MS": "Mississippi", "MT": "Montana", "NC": "North Carolina",
    "ND": "North Dakota", "NE": "Nebraska", "NH": "New Hampshire", "NJ": "New Jersey",
    "NM": "New Mexico", "NV": "Nevada", "NY": "New York", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VA": "Virginia",
    "VT": "Vermont", "WA": "Washington", "WI": "Wisconsin", "WV": "West Virginia", "WY": "Wyoming",
}
STATE_OPTIONS = [{"label": n, "value": c} for c, n in sorted(STATE_NAMES.items(), key=lambda kv: kv[1])]


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

@lru_cache(maxsize=None)
def load_state(state):
    path = os.path.join(DATA_DIR, f"df_{state}_lat_lon.csv")
    if not os.path.exists(path):
        return pd.DataFrame(columns=["Provider Id", "Provider Name", "Provider City", REGION, DRG, *NUMERIC])
    df = pd.read_csv(path)
    for col in NUMERIC:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df[DISCHARGES] = df[DISCHARGES].fillna(0)
    df["Provider Name"] = df["Provider Name"].str.title()
    df["Provider City"] = df["Provider City"].str.title()
    return df


def _state_summary():
    """Discharge-weighted billed / paid per state, for the national map."""
    cols = ["Provider State", "Provider Id", DISCHARGES, CHARGES, TOTAL]
    df = pd.concat(pd.read_csv(f, usecols=cols) for f in glob.glob(os.path.join(DATA_DIR, "df_*_lat_lon.csv")))
    for c in [DISCHARGES, CHARGES, TOTAL]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df[DISCHARGES] = df[DISCHARGES].fillna(0)
    df = df.assign(c=df[CHARGES] * df[DISCHARGES], p=df[TOTAL] * df[DISCHARGES])
    g = df.groupby("Provider State").agg(c=("c", "sum"), p=("p", "sum"), n=(DISCHARGES, "sum"),
                                         hospitals=("Provider Id", "nunique"))
    g["billed"], g["paid"] = g["c"] / g["n"], g["p"] / g["n"]
    g["ratio"] = g["c"] / g["p"]
    g["rank"] = g["ratio"].rank(ascending=False, method="min").astype(int)
    national = df["c"].sum() / df["p"].sum()
    return g.drop(columns=["c", "p"]), national


STATES, NATIONAL_RATIO = _state_summary()


def filtered(state, regions=None, procedures=None, hospital=None):
    df = load_state(state)
    if regions:
        df = df[df[REGION].isin(regions)]
    if procedures:
        df = df[df[DRG].isin(procedures)]
    if hospital is not None:
        df = df[df["Provider Id"] == hospital]
    return df


def weighted(df, col):
    """Discharge-weighted mean: each row is already an average over its discharges."""
    w = df[DISCHARGES].sum()
    return (df[col] * df[DISCHARGES]).sum() / w if w else float("nan")


def by_hospital(df, cols=(CHARGES, TOTAL)):
    """One row per hospital with discharge-weighted averages of `cols`."""
    w = {c: df[c] * df[DISCHARGES] for c in cols}
    g = df.assign(**{f"_{i}": v for i, v in enumerate(w.values())}).groupby(
        ["Provider Id", "Provider Name", "Provider City", "lat", "lon"], as_index=False
    ).agg(n=(DISCHARGES, "sum"), procedures=(DRG, "nunique"), **{f"_{i}": (f"_{i}", "sum") for i in range(len(cols))})
    g = g[g["n"] > 0]
    for i, c in enumerate(cols):
        g[c] = g.pop(f"_{i}") / g["n"]
    return g


def money(value, digits=1):
    if value is None or pd.isna(value):
        return "–"
    if abs(value) >= 1_000_000_000:
        return f"${value / 1_000_000_000:.{digits}f}B"
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:.{digits}f}M"
    if abs(value) >= 1_000:
        return f"${value / 1_000:.{digits}f}K"
    return f"${value:,.0f}"


def drg_name(drg, n=None):
    name = drg.split(" - ", 1)[-1].capitalize().replace(" w ", " with ").replace(" w/o ", " without ")
    name = name.replace(" mcc", " MCC").replace(" cc", " CC")
    return name if n is None else short(name, n)


def short(label, n=48):
    """Truncate the middle so suffixes like "with MCC" / "without MCC" stay visible."""
    if len(label) <= n:
        return label
    tail = min(14, n // 3)
    return label[: n - tail - 1].rstrip() + "…" + label[-tail:].lstrip()


def base_layout(fig, **kwargs):
    fig.update_layout(
        font=dict(family=FONT, color=INK, size=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor="white", bordercolor=GRID, font=dict(family=FONT, size=12, color=INK)),
        **kwargs,
    )
    return fig


def empty_figure(message, height=380):
    fig = go.Figure()
    base_layout(fig, height=height, margin=dict(l=0, r=0, t=0, b=0),
                xaxis=dict(visible=False), yaxis=dict(visible=False))
    fig.add_annotation(text=message, showarrow=False, font=dict(color=MUTED, size=14))
    return fig


def money_axis(**kw):
    return dict(tickformat="$~s", gridcolor=GRID, zeroline=False, title=None, **kw)


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def kpi(id_, label, tone, note_id=None):
    return html.Div(
        [html.Div(label, className="kpi-label"), html.Div("–", id=id_, className="kpi-value"),
         html.Div(id=note_id, className="kpi-note") if note_id else None],
        className=f"kpi kpi-{tone}",
    )


def section(title, subtitle=None, right=None):
    return html.Div(
        [html.Div([html.H3(title, className="sec-title"),
                   html.P(subtitle, className="sec-sub") if subtitle is not None else None]), right],
        className="sec-head",
    )


graph_cfg = {"displayModeBar": False}

hero = html.Div(
    [
        html.Div(
            [
                html.Div(id="hero-eyebrow", className="eyebrow"),
                html.Div(id="hero-headline", className="headline", role="heading"),
                html.Div(
                    [
                        html.Div([html.Span(id="hero-ratio", className="ratio"),
                                  html.Span("billed for every $1 paid", className="ratio-cap")],
                                 className="ratio-block"),
                        html.Div(id="hero-context", className="hero-context"),
                    ],
                    className="hero-stats",
                ),
                html.Div(
                    [html.Span("●", className="dot dot-billed"), "Billed: the hospital's list price",
                     html.Span("●", className="dot dot-paid"), "Paid: what Medicare + the patient actually paid"],
                    className="hero-legend",
                ),
            ],
            className="hero-text",
        ),
        html.Div(
            [
                html.Div("Billed ÷ paid, by state · click a state to explore it", className="hero-map-cap"),
                dcc.Graph(id="us-map", config=graph_cfg, style={"height": "250px"}),
            ],
            className="hero-map",
        ),
    ],
    className="mc-hero",
)

kpis = html.Div(
    [
        kpi("kpi-hospitals", "Hospitals", "navy"),
        kpi("kpi-discharges", "Medicare stays", "violet"),
        kpi("kpi-billed", "Avg billed per stay", "billed"),
        kpi("kpi-paid", "Avg paid per stay", "paid"),
        kpi("kpi-gap", "Unpaid gap, all stays", "gap", "kpi-gap-note"),
    ],
    className="kpis",
)

def field(label, component, className=""):
    return html.Label([html.Span(label, className="field-label"), component], className=f"field {className}")


toolbar = html.Div(
    [
        field("State", dcc.Dropdown(id="state", options=STATE_OPTIONS, value="CA", clearable=False), "f-state"),
        field("Referral region", dcc.Dropdown(id="regions", multi=True, placeholder="All regions"), "f-region"),
        field("Procedures", dcc.Dropdown(id="procedures", multi=True, placeholder="All procedures (type to search)",
                                         optionHeight=48), "f-proc"),
        field("Colour map by", dcc.RadioItems(id="metric", options=[{"label": v, "value": k} for k, v in METRICS.items()],
                                              value=CHARGES, className="seg", inline=True), "f-metric"),
        html.Div(id="hospital-chip", className="f-chip"),
    ],
    className="toolbar",
)


def card(children, className=""):
    return html.Div(children, className=f"card {className}")


MONEY_FMT = {"function": "d3.format('$,.0f')(params.value)"}

table = dag.AgGrid(
    id="table",
    columnDefs=[
        {"field": "Provider Name", "headerName": "Hospital", "flex": 2, "minWidth": 170,
         "tooltipField": "Provider Name"},
        {"field": "Procedure", "flex": 2, "minWidth": 170, "tooltipField": DRG},
        {"field": DISCHARGES, "headerName": "Stays", "type": "rightAligned", "width": 80,
         "valueFormatter": {"function": "d3.format(',')(params.value)"}},
        {"field": CHARGES, "headerName": "Billed", "type": "rightAligned", "width": 105, "sort": "desc",
         "valueFormatter": MONEY_FMT, "cellClass": "c-billed"},
        {"field": TOTAL, "headerName": "Paid", "type": "rightAligned", "width": 95,
         "valueFormatter": MONEY_FMT, "cellClass": "c-paid"},
        {"field": "ratio", "headerName": "×", "headerTooltip": "Billed ÷ paid", "type": "rightAligned", "width": 72,
         "valueFormatter": {"function": "params.value == null ? '' : d3.format('.1f')(params.value) + '×'"},
         "cellClassRules": {"ratio-hot": "params.value >= 8", "ratio-cool": "params.value < 2"}},
    ],
    defaultColDef={"sortable": True, "resizable": False, "suppressHeaderMenuButton": True,
                   "suppressMovable": True},
    dashGridOptions={
        "rowHeight": 32,
        "headerHeight": 34,
        "suppressCellFocus": True,
        "tooltipShowDelay": 400,
        "animateRows": False,
        "cacheQuickFilter": True,
        "overlayNoRowsTemplate": "No rows match",
    },
    csvExportParams={"fileName": "medicare_provider_charges.csv",
                     "columnKeys": ["Provider Name", "Procedure", DISCHARGES, CHARGES, TOTAL, "ratio"]},
    className="ag-theme-quartz mc-grid",
    # Fixed pixel height: a % height collapses to 0 if the wrapper's CSS height isn't applied.
    style={"height": "380px", "width": "100%"},
)

app.layout = html.Div(
    [
        html.Header(
            [
                html.Img(src=app.get_asset_url("plotly-logo.png"), alt="Plotly", className="logo"),
                html.Div([html.Div("Medicare Provider Charges", className="app-title"),
                          html.Div("What U.S. hospitals bill vs. what they're paid · CMS inpatient data, FY2016",
                                   className="subtitle")], className="title-block"),
                html.Div(header_buttons(APP_DIR, className="hdr-btn"), className="hdr-actions"),
            ],
            className="app-header",
        ),
        html.Main(
            [
                hero,
                kpis,
                toolbar,
                card(
                    [
                        section(
                            "Same procedure, very different price",
                            "Every dot is a hospital, sorted by its bill. Click one to focus on it.",
                            html.Div(dcc.Dropdown(id="ladder-drg", clearable=False, optionHeight=48),
                                     className="ladder-pick"),
                        ),
                        html.Div(id="ladder-callouts", className="callouts"),
                        dcc.Graph(id="ladder", config=graph_cfg, style={"height": "300px"}),
                    ],
                    "accent-billed",
                ),
                html.Div(
                    [
                        card([html.Div(id="map-head"),
                              dcc.Graph(id="map", config={"displayModeBar": False, "scrollZoom": True},
                                        style={"height": "380px"})], "accent-navy"),
                        card([html.Div(id="top-head"),
                              dcc.Graph(id="top-hospitals", config=graph_cfg, style={"height": "380px"})],
                             "accent-gap"),
                    ],
                    className="grid grid-map",
                ),
                html.Div(
                    [
                        card([section("Billed vs. paid, most common procedures",
                                      "Discharge-weighted averages; label = billed ÷ paid."),
                              dcc.Graph(id="procedure-gap", config=graph_cfg, style={"height": "380px"})],
                             "accent-violet"),
                        card([section("Every hospital × procedure", html.Span(id="table-sub"),
                                      html.Div([dcc.Input(id="table-search", type="search", debounce=False,
                                                          placeholder="Search hospital or procedure…",
                                                          className="search"),
                                                html.Button("Export", id="export", n_clicks=0,
                                                            className="ghost-btn")], className="table-tools")),
                              table], "accent-teal"),
                    ],
                    className="grid grid-table",
                ),
            html.Footer(
                [
                    "Source: ",
                    html.A("CMS Medicare Inpatient Hospitals by Provider and Service, FY2016",
                           href="https://data.cms.gov/provider-summary-by-type-of-service/medicare-inpatient-hospitals",
                           target="_blank", rel="noopener"),
                    ". All averages are weighted by number of stays. “Billed” is the hospital's average covered "
                    "charge; “Paid” is the average total payment (Medicare plus co-payments and deductibles). "
                    "Maryland's near-1× ratio reflects its all-payer rate-setting system.",
                ],
                className="footnote",
            ),
            ],
            className="app-main",
        ),
        dcc.Store(id="hospital"),
    ]
)
add_why_plotly(app, APP_DIR, floating=False)


# ---------------------------------------------------------------------------
# Callbacks: filters & selection
# ---------------------------------------------------------------------------

@app.callback(Output("state", "value"), Input("us-map", "clickData"), prevent_initial_call=True)
def pick_state(click):
    return click["points"][0]["location"] if click else no_update


@app.callback(
    Output("regions", "options"),
    Output("regions", "value"),
    Output("procedures", "options"),
    Output("procedures", "value"),
    Output("ladder-drg", "options"),
    Input("state", "value"),
)
def update_filter_options(state):
    df = load_state(state)
    regions = sorted(df[REGION].dropna().unique())
    procs = df.groupby(DRG)[DISCHARGES].sum().sort_values(ascending=False).index  # most common first
    proc_options = [{"label": p, "value": p} for p in procs]
    return [{"label": r.split(" - ", 1)[-1], "value": r} for r in regions], None, proc_options, None, proc_options


@app.callback(
    Output("ladder-drg", "value"),
    Input("ladder-drg", "options"),
    Input("procedures", "value"),
    State("ladder-drg", "value"),
)
def default_ladder_drg(options, procedures, current):
    if procedures:
        return procedures[0]
    values = [o["value"] for o in options or []]
    if ctx.triggered_id == "procedures" and current in values:
        return no_update
    # Default to major joint replacement (the classic price-variation example) when the state has it.
    joint = next((v for v in values if v.startswith("470 ")), None)
    return joint or (values[0] if values else None)


@app.callback(
    Output("hospital", "data"),
    Input("map", "clickData"),
    Input("top-hospitals", "clickData"),
    Input("ladder", "clickData"),
    Input({"type": "clear-hospital", "index": ALL}, "n_clicks"),
    Input("state", "value"),
    Input("regions", "value"),
    Input("procedures", "value"),
    prevent_initial_call=True,
)
def select_hospital(map_click, bar_click, ladder_click, clear_clicks, *_):
    trigger = ctx.triggered_id
    if isinstance(trigger, dict) and not any(clear_clicks):
        return no_update  # the clear button just rendered; it wasn't clicked
    click = {"map": map_click, "top-hospitals": bar_click, "ladder": ladder_click}.get(trigger)
    if click:
        data = click["points"][0].get("customdata")
        return data[0] if data else no_update
    return None


@app.callback(Output("hospital-chip", "children"), Input("hospital", "data"), State("state", "value"))
def hospital_chip(hospital, state):
    if hospital is None:
        return None
    rows = filtered(state, hospital=hospital)
    if rows.empty:
        return None
    name = rows["Provider Name"].iloc[0]
    return html.Div(
        [html.Span("Focused on", className="chip-pre"), html.Span(name, className="chip-label", title=name),
         html.Button("×", id={"type": "clear-hospital", "index": 0}, n_clicks=0, className="chip-x",
                     title="Show all hospitals")],
        className="chip",
    )


# ---------------------------------------------------------------------------
# Callbacks: hero + KPIs
# ---------------------------------------------------------------------------

@app.callback(
    Output("hero-eyebrow", "children"),
    Output("hero-headline", "children"),
    Output("hero-ratio", "children"),
    Output("hero-context", "children"),
    Output("kpi-hospitals", "children"),
    Output("kpi-discharges", "children"),
    Output("kpi-billed", "children"),
    Output("kpi-paid", "children"),
    Output("kpi-gap", "children"),
    Output("kpi-gap-note", "children"),
    Input("state", "value"),
    Input("regions", "value"),
    Input("procedures", "value"),
    Input("hospital", "data"),
)
def update_story(state, regions, procedures, hospital):
    df = filtered(state, regions, procedures, hospital)
    state_name = STATE_NAMES.get(state, state)
    if hospital is not None and not df.empty:
        scope = df["Provider Name"].iloc[0]
        subject = scope
    elif regions:
        scope = f"{state_name} · {len(regions)} referral region{'s' if len(regions) > 1 else ''}"
        subject = "Hospitals in " + (regions[0].split(" - ", 1)[-1] if len(regions) == 1 else "these regions")
    else:
        scope = state_name
        subject = f"{state_name} hospitals"
    if procedures:
        scope += f" · {len(procedures)} procedure{'s' if len(procedures) > 1 else ''}"

    if df.empty or not df[DISCHARGES].sum():
        return scope, "No Medicare stays match these filters.", "–", None, "0", "0", "–", "–", "–", None

    billed, paid = weighted(df, CHARGES), weighted(df, TOTAL)
    ratio = billed / paid
    headline = [subject, " billed Medicare an average of ", html.Span(money(billed), className="hl-billed"),
                " per stay, and were paid ", html.Span(money(paid), className="hl-paid"), "."]

    st = STATES.loc[state] if state in STATES.index else None
    context = [
        html.Div([html.B(f"{NATIONAL_RATIO:.1f}×"), " U.S. average"]),
        html.Div([html.B(f"{STATES['ratio'].min():.1f}×"), f" {STATE_NAMES[STATES['ratio'].idxmin()]} (lowest)"]),
        html.Div([html.B(f"{STATES['ratio'].max():.1f}×"), f" {STATE_NAMES[STATES['ratio'].idxmax()]} (highest)"]),
    ]
    if st is not None and not (hospital or regions or procedures):
        context.insert(0, html.Div([html.B(f"#{int(st['rank'])}"), f" of {len(STATES)} states"], className="rank"))

    n = df[DISCHARGES].sum()
    gap = (df[CHARGES] * df[DISCHARGES]).sum() - (df[TOTAL] * df[DISCHARGES]).sum()
    return (
        scope.upper(),
        headline,
        f"${ratio:.2f}",
        context,
        f"{df['Provider Id'].nunique():,}",
        f"{int(n):,}",
        money(billed),
        money(paid),
        money(gap),
        f"{1 - paid / billed:.0%} of what was billed went unpaid",
    )


@app.callback(Output("us-map", "figure"), Input("state", "value"))
def update_us_map(state):
    s = STATES.reset_index()
    fig = go.Figure(
        go.Choropleth(
            locations=s["Provider State"],
            z=s["ratio"],
            locationmode="USA-states",
            colorscale=SEQ_DARK,
            marker=dict(line=dict(color=["#FFFFFF" if c == state else "#0B1F3A" for c in s["Provider State"]],
                                  width=[2.5 if c == state else 0.6 for c in s["Provider State"]])),
            customdata=list(zip(s["Provider State"].map(STATE_NAMES), s["billed"], s["paid"], s["rank"])),
            hovertemplate=("<b>%{customdata[0]}</b><br>Billed ÷ paid: %{z:.1f}×  (#%{customdata[3]})"
                           "<br>Billed: $%{customdata[1]:,.0f} · Paid: $%{customdata[2]:,.0f}<extra></extra>"),
            colorbar=dict(thickness=8, len=0.6, x=1.0, ticksuffix="×", outlinewidth=0,
                          tickfont=dict(color="#C9D7EA", size=10)),
        )
    )
    base_layout(fig, height=250, margin=dict(l=0, r=0, t=0, b=0),
                geo=dict(scope="usa", bgcolor="rgba(0,0,0,0)", showlakes=False, landcolor="#13294A"))
    return fig


# ---------------------------------------------------------------------------
# Callbacks: charts
# ---------------------------------------------------------------------------

@app.callback(
    Output("ladder", "figure"),
    Output("ladder-callouts", "children"),
    Input("state", "value"),
    Input("regions", "value"),
    Input("ladder-drg", "value"),
    Input("hospital", "data"),
)
def update_ladder(state, regions, drg, hospital):
    if not drg:
        return empty_figure("Pick a procedure", 300), None
    hs = by_hospital(filtered(state, regions, [drg])).sort_values(CHARGES).reset_index(drop=True)
    if hs.empty:
        return empty_figure("No hospitals perform this procedure here", 300), None

    x = list(range(1, len(hs) + 1))
    seg_x, seg_y = [], []
    for i, (b, p) in enumerate(zip(hs[CHARGES], hs[TOTAL]), start=1):
        seg_x += [i, i, None]
        seg_y += [p, b, None]
    cd = hs[["Provider Id", "Provider Name", "Provider City", CHARGES, TOTAL, "n"]]
    hover = ("<b>%{customdata[1]}</b><br>%{customdata[2]}<br>Billed: $%{customdata[3]:,.0f}"
             "<br>Paid: $%{customdata[4]:,.0f}<br>Stays: %{customdata[5]:,}<extra></extra>")
    msize = 7 if len(hs) > 120 else 9

    fig = go.Figure([
        go.Scatter(x=seg_x, y=seg_y, mode="lines", line=dict(color=GRID, width=2), hoverinfo="skip",
                   showlegend=False),
        go.Scatter(x=x, y=hs[TOTAL], mode="markers", name="Paid", customdata=cd, hovertemplate=hover,
                   marker=dict(color=PAYMENT, size=msize, line=dict(color="white", width=1))),
        go.Scatter(x=x, y=hs[CHARGES], mode="markers", name="Billed", customdata=cd, hovertemplate=hover,
                   marker=dict(color=CHARGE, size=msize, line=dict(color="white", width=1))),
    ])

    lo, hi = hs.iloc[0], hs.iloc[-1]
    for row, xi, anchor in [(lo, 1, "left"), (hi, len(hs), "right")]:
        fig.add_annotation(x=xi, y=row[CHARGES], text=f"<b>{money(row[CHARGES])}</b><br>{short(row['Provider Name'], 30)}",
                           showarrow=True, arrowhead=0, arrowcolor=MUTED, ax=0, ay=-34, xanchor=anchor,
                           align=anchor, font=dict(size=11, color=INK), bgcolor="rgba(255,255,255,0.9)")
    if hospital is not None and (hs["Provider Id"] == hospital).any():
        i = int(hs.index[hs["Provider Id"] == hospital][0])
        row = hs.iloc[i]
        fig.add_trace(go.Scatter(x=[i + 1], y=[row[CHARGES]], mode="markers", hoverinfo="skip", showlegend=False,
                                 marker=dict(size=20, color="rgba(0,0,0,0)", line=dict(color=INK, width=2))))
        fig.add_annotation(x=i + 1, y=row[CHARGES], text=f"<b>{short(row['Provider Name'], 28)}</b>",
                           showarrow=True, arrowhead=0, ax=0, ay=-60, font=dict(size=11, color=INK),
                           bgcolor="#FFF7D6", bordercolor="#E6C200", borderpad=3)

    base_layout(
        fig, height=300, margin=dict(l=8, r=16, t=40, b=28), hovermode="closest",
        legend=dict(orientation="h", x=0, y=1.16, xanchor="left"),
        xaxis=dict(title=dict(text=f"{len(hs)} hospitals, sorted from cheapest to most expensive bill",
                              font=dict(size=11, color=MUTED)),
                   showticklabels=False, showgrid=False, zeroline=False, range=[0, len(hs) + 1]),
        yaxis=money_axis(rangemode="tozero", automargin=True),
    )

    spread_b = hi[CHARGES] / lo[CHARGES]
    spread_p = hs[TOTAL].max() / hs[TOTAL].min()
    callouts = [
        html.Div([html.Div(drg_name(drg), className="co-title"),
                  html.Div(f"{int(hs['n'].sum()):,} Medicare stays", className="co-sub")], className="co co-wide"),
        html.Div([html.Div(f"{money(lo[CHARGES], 0)} – {money(hi[CHARGES], 0)}", className="co-num hl-billed-ink"),
                  html.Div(f"billed range · {spread_b:.1f}× spread", className="co-sub")], className="co co-billed"),
        html.Div([html.Div(f"{money(hs[TOTAL].min(), 0)} – {money(hs[TOTAL].max(), 0)}",
                           className="co-num hl-paid-ink"),
                  html.Div(f"paid range · {spread_p:.1f}× spread", className="co-sub")], className="co co-paid"),
    ]
    return fig, callouts


@app.callback(
    Output("map", "figure"),
    Output("map-head", "children"),
    Input("state", "value"),
    Input("regions", "value"),
    Input("procedures", "value"),
    Input("metric", "value"),
    Input("hospital", "data"),
)
def update_map(state, regions, procedures, metric, hospital):
    head = section(f"Hospitals in {STATE_NAMES.get(state, state)}",
                   f"Colour = avg {METRICS[metric].lower()} per stay · size = number of stays")
    hs = by_hospital(filtered(state, regions, procedures), (CHARGES, TOTAL, MEDICARE)).dropna(subset=["lat", "lon"])
    if hs.empty:
        return empty_figure("No hospitals match these filters", 380), head

    size = 7 + 23 * (hs["n"] / hs["n"].max()) ** 0.5
    selected = (hs["Provider Id"] == hospital) if hospital is not None else None
    fig = go.Figure(
        go.Scattermap(
            lat=hs["lat"], lon=hs["lon"], mode="markers",
            marker=dict(
                size=size, color=hs[metric], colorscale=SEQ_LIGHT,
                opacity=0.85 if selected is None else [1.0 if s else 0.2 for s in selected],
                colorbar=dict(title=dict(text=METRICS[metric], font=dict(size=11)), tickformat="$~s",
                              thickness=10, len=0.55, x=0.99, xanchor="right", bgcolor="rgba(255,255,255,0.85)"),
            ),
            customdata=hs[["Provider Id", "Provider Name", "Provider City", CHARGES, TOTAL, "n", "procedures"]],
            hovertemplate=("<b>%{customdata[1]}</b><br>%{customdata[2]}<br>Billed: $%{customdata[3]:,.0f}"
                           "<br>Paid: $%{customdata[4]:,.0f}<br>Stays: %{customdata[5]:,} · "
                           "%{customdata[6]} procedures<extra></extra>"),
        )
    )
    if selected is not None and selected.any():
        row = hs[selected].iloc[0]
        center, zoom = dict(lat=float(row["lat"]), lon=float(row["lon"])), 9
    else:
        center = dict(lat=float(hs["lat"].median()), lon=float(hs["lon"].median()))
        span = max(hs["lat"].max() - hs["lat"].min(), hs["lon"].max() - hs["lon"].min(), 0.5)
        zoom = max(2.5, min(9, 8.2 - 1.45 * math.log2(span)))
    base_layout(fig, map=dict(style="carto-positron", center=center, zoom=zoom),
                margin=dict(l=0, r=0, t=0, b=0), height=380, uirevision=f"{state}-{hospital}")
    return fig, head


@app.callback(
    Output("procedure-gap", "figure"),
    Input("state", "value"),
    Input("regions", "value"),
    Input("procedures", "value"),
    Input("hospital", "data"),
)
def update_procedure_gap(state, regions, procedures, hospital):
    df = filtered(state, regions, procedures, hospital)
    if df.empty:
        return empty_figure("No procedures match these filters", 380)

    g = df.assign(_c=df[CHARGES] * df[DISCHARGES], _p=df[TOTAL] * df[DISCHARGES]).groupby(DRG).agg(
        c=("_c", "sum"), p=("_p", "sum"), n=(DISCHARGES, "sum"))
    g = g[g["n"] > 0].nlargest(10, "n")
    g["billed"], g["paid"] = g["c"] / g["n"], g["p"] / g["n"]
    g = g.sort_values("billed")
    labels = [drg_name(d, 44) for d in g.index]

    seg_x, seg_y = [], []
    for y, b, p in zip(labels, g["billed"], g["paid"]):
        seg_x += [p, b, None]
        seg_y += [y, y, None]
    cd = list(zip(g.index, g["billed"], g["paid"], g["n"], [f"{b / p:.1f}×" for b, p in zip(g["billed"], g["paid"])]))
    hover = ("<b>%{customdata[0]}</b><br>Billed: $%{customdata[1]:,.0f}<br>Paid: $%{customdata[2]:,.0f}"
             "<br>Billed ÷ paid: %{customdata[4]}<br>Stays: %{customdata[3]:,}<extra></extra>")
    fig = go.Figure([
        go.Scatter(x=seg_x, y=seg_y, mode="lines", line=dict(color=GRID, width=3), hoverinfo="skip", showlegend=False),
        go.Scatter(x=g["paid"], y=labels, mode="markers", name="Paid", customdata=cd, hovertemplate=hover,
                   marker=dict(color=PAYMENT, size=11, line=dict(color="white", width=2))),
        go.Scatter(x=g["billed"], y=labels, mode="markers+text", name="Billed", customdata=cd, hovertemplate=hover,
                   text=[c[4] for c in cd], textposition="middle right", textfont=dict(size=11, color=MUTED), cliponaxis=False,
                   marker=dict(color=CHARGE, size=11, line=dict(color="white", width=2))),
    ])
    base_layout(
        fig, height=380, margin=dict(l=8, r=40, t=8, b=28), hovermode="closest",
        legend=dict(orientation="h", y=1.06, x=0, xanchor="left"),
        xaxis=money_axis(range=[0, g["billed"].max() * 1.12]),
        yaxis=dict(automargin=True, tickfont=dict(size=11), title=None),
    )
    return fig


@app.callback(
    Output("top-hospitals", "figure"),
    Output("top-head", "children"),
    Input("state", "value"),
    Input("regions", "value"),
    Input("procedures", "value"),
    Input("hospital", "data"),
)
def update_top_hospitals(state, regions, procedures, hospital):
    head = section("Biggest markups", "Billed ÷ paid per hospital (min. 50 stays). Click a bar to focus.")
    hs = by_hospital(filtered(state, regions, procedures))
    hs = hs[hs["n"] >= 50]  # tiny providers have noisy averages
    if hs.empty:
        return empty_figure("Not enough stays to rank hospitals", 380), head
    hs["ratio"] = hs[CHARGES] / hs[TOTAL]
    top = hs.nlargest(10, "ratio").sort_values("ratio")
    colors = [CHARGE if hospital is None or pid == hospital else "#BCD6F2" for pid in top["Provider Id"]]
    fig = go.Figure(
        go.Bar(
            x=top["ratio"], y=[short(n, 34) for n in top["Provider Name"]], orientation="h",
            marker=dict(color=colors, cornerradius=4),
            text=[f"{r:.1f}×" for r in top["ratio"]], textposition="outside", cliponaxis=False,
            textfont=dict(color=INK, size=11),
            customdata=top[["Provider Id", "Provider Name", "Provider City", CHARGES, TOTAL, "n"]],
            hovertemplate=("<b>%{customdata[1]}</b><br>%{customdata[2]}<br>Billed: $%{customdata[3]:,.0f}"
                           "<br>Paid: $%{customdata[4]:,.0f}<br>Stays: %{customdata[5]:,}<extra></extra>"),
        )
    )
    base_layout(
        fig, height=380, margin=dict(l=8, r=48, t=8, b=28), bargap=0.3,
        xaxis=dict(ticksuffix="×", gridcolor=GRID, zeroline=False, title=None),
        yaxis=dict(automargin=True, tickfont=dict(size=11), title=None),
    )
    return fig, head


@app.callback(
    Output("table", "rowData"),
    Output("table-sub", "children"),
    Input("state", "value"),
    Input("regions", "value"),
    Input("procedures", "value"),
    Input("hospital", "data"),
)
def update_table(state, regions, procedures, hospital):
    rows = filtered(state, regions, procedures, hospital)[["Provider Name", DRG, DISCHARGES, CHARGES, TOTAL]]
    names = {d: drg_name(d) for d in rows[DRG].unique()}
    rows = rows.assign(Procedure=rows[DRG].map(names), ratio=(rows[CHARGES] / rows[TOTAL]).round(2))
    rows = rows.sort_values(CHARGES, ascending=False)
    return rows.to_dict("records"), f"{len(rows):,} rows · click a header to sort"


@app.callback(Output("table", "dashGridOptions"), Input("table-search", "value"), State("table", "dashGridOptions"))
def search_table(text, options):
    return {**(options or {}), "quickFilterText": text or ""}


@app.callback(Output("table", "exportDataAsCsv"), Input("export", "n_clicks"), prevent_initial_call=True)
def export_csv(n):
    return bool(n)


if __name__ == "__main__":
    app.run(debug=True)
