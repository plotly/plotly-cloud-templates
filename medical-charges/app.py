"""Medicare Provider Charges: what hospitals bill vs. what Medicare pays (CMS inpatient data, 2016)."""

import os
from functools import lru_cache

import dash
import dash_ag_grid as dag
import dash_design_kit as ddk
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, State, ctx, dcc, html, no_update

from why_plotly import add_why_plotly, header_buttons

app = dash.Dash(__name__)
app.title = "Medicare Provider Charges"
server = app.server

APP_DIR = "medical-charges"
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "processed")

# Chart colours (validated categorical pair + single-hue sequential ramp for the map)
CHARGE = "#1F78D1"
PAYMENT = "#E8590C"
INK = "#1E293B"
MUTED = "#64748B"
GRID = "#E2E8F0"
SEQ_BLUE = [[0, "#CFE3F7"], [0.5, "#5A9FE0"], [1, "#0B3D7A"]]
FONT = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"

REGION = "Hospital Referral Region (HRR) Description"
DRG = "DRG Definition"
CHARGES = "Average Covered Charges"
TOTAL = "Average Total Payments"
MEDICARE = "Average Medicare Payments"
DISCHARGES = "Total Discharges"

METRICS = {
    CHARGES: "Covered charges (billed)",
    TOTAL: "Total payments",
    MEDICARE: "Medicare payments",
}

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
STATE_OPTIONS = [{"label": name, "value": code} for code, name in sorted(STATE_NAMES.items(), key=lambda kv: kv[1])]

TABLE_COLUMNS = ["Provider Name", "Provider City", DRG, DISCHARGES, CHARGES, TOTAL, MEDICARE]


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

@lru_cache(maxsize=None)
def load_state(state):
    path = os.path.join(DATA_DIR, f"df_{state}_lat_lon.csv")
    if not os.path.exists(path):
        return pd.DataFrame(columns=["Provider Id", "Provider Name", "Provider City", REGION, DRG,
                                     DISCHARGES, CHARGES, TOTAL, MEDICARE, "lat", "lon"])
    df = pd.read_csv(path)
    for col in [CHARGES, TOTAL, MEDICARE, DISCHARGES, "lat", "lon"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["Provider Name"] = df["Provider Name"].str.title()
    df["Provider City"] = df["Provider City"].str.title()
    return df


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


def money(value):
    if pd.isna(value):
        return "–"
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:.1f}M"
    if abs(value) >= 1_000:
        return f"${value / 1_000:.1f}K"
    return f"${value:,.0f}"


def short(label, n=48):
    return label if len(label) <= n else label[: n - 1] + "…"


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


def kpi(id_, label, icon):
    return ddk.DataCard(id=id_, label=label, value="–", icon=icon)


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def control(component, label):
    return ddk.ControlItem(component, label=label)


app.layout = ddk.App(
    [
        ddk.Header(
            [
                ddk.Logo(src=app.get_asset_url("plotly-logo.png")),
                html.Div(
                    [
                        ddk.Title("Medicare Provider Charges"),
                        html.Div("What U.S. hospitals bill vs. what Medicare pays · CMS inpatient data, FY2016",
                                 className="subtitle"),
                    ],
                    className="title-block",
                ),
                html.Div(header_buttons(APP_DIR, className="hdr-btn"), className="hdr-actions"),
            ]
        ),
        ddk.Row(
            [
                kpi("kpi-hospitals", "Hospitals", "hospital"),
                kpi("kpi-discharges", "Discharges", "users"),
                kpi("kpi-charge", "Avg billed per stay", "file-invoice-dollar"),
                kpi("kpi-paid", "Avg paid per stay", "hand-holding-usd"),
                kpi("kpi-ratio", "Billed ÷ paid", "balance-scale"),
            ]
        ),
        ddk.Row(
            [
                ddk.ControlCard(
                    width=25,
                    children=[
                        ddk.CardHeader(title="Filters"),
                        control(dcc.Dropdown(id="state", options=STATE_OPTIONS, value="CA", clearable=False), "State"),
                        control(dcc.Dropdown(id="regions", multi=True, placeholder="All referral regions"),
                                "Hospital referral region"),
                        control(dcc.Dropdown(id="procedures", multi=True, placeholder="All procedures (type to search)",
                                             optionHeight=48), "Procedure (DRG)"),
                        control(dcc.RadioItems(id="metric",
                                               options=[{"label": v, "value": k} for k, v in METRICS.items()],
                                               value=CHARGES, className="metric-radio"), "Colour map by"),
                        html.Div(id="hospital-chip"),
                        html.P(
                            "Tip: click a hospital on the map to drill into it.",
                            className="hint",
                        ),
                    ],
                ),
                ddk.Card(
                    width=75,
                    children=[
                        ddk.CardHeader(id="map-title", title="Hospitals"),
                        dcc.Graph(id="map", config={"displayModeBar": False, "scrollZoom": True},
                                  style={"height": "500px"}),
                    ],
                ),
            ]
        ),
        ddk.Row(
            [
                ddk.Card(
                    width=55,
                    children=[
                        ddk.CardHeader(title="Billed vs. paid for the most common procedures"),
                        dcc.Graph(id="procedure-gap", config={"displayModeBar": False}),
                    ],
                ),
                ddk.Card(
                    width=45,
                    children=[
                        ddk.CardHeader(id="top-title", title="Highest-billing hospitals"),
                        dcc.Graph(id="top-hospitals", config={"displayModeBar": False}),
                    ],
                ),
            ]
        ),
        ddk.Row(
            ddk.Card(
                width=100,
                children=[
                    ddk.CardHeader(
                        id="table-title",
                        title="Provider charges",
                        children=html.Button("Export CSV", id="export", n_clicks=0, className="ghost-btn"),
                    ),
                    dag.AgGrid(
                        id="table",
                        columnDefs=[
                            {"field": "Provider Name", "headerName": "Provider", "minWidth": 240, "flex": 2,
                             "filter": "agTextColumnFilter", "pinned": "left"},
                            {"field": "Provider City", "headerName": "City", "minWidth": 120, "flex": 1,
                             "filter": "agTextColumnFilter"},
                            {"field": DRG, "headerName": "Procedure", "minWidth": 300, "flex": 2,
                             "tooltipField": DRG, "filter": "agTextColumnFilter"},
                            {"field": DISCHARGES, "headerName": "Discharges", "type": "numericColumn",
                             "minWidth": 110, "filter": "agNumberColumnFilter",
                             "valueFormatter": {"function": "d3.format(',')(params.value)"}},
                            {"field": CHARGES, "headerName": "Billed", "type": "numericColumn", "minWidth": 120,
                             "filter": "agNumberColumnFilter", "sort": "desc",
                             "valueFormatter": {"function": "d3.format('$,.0f')(params.value)"}},
                            {"field": TOTAL, "headerName": "Total paid", "type": "numericColumn", "minWidth": 120,
                             "filter": "agNumberColumnFilter",
                             "valueFormatter": {"function": "d3.format('$,.0f')(params.value)"}},
                            {"field": MEDICARE, "headerName": "Medicare paid", "type": "numericColumn",
                             "minWidth": 130, "filter": "agNumberColumnFilter",
                             "valueFormatter": {"function": "d3.format('$,.0f')(params.value)"}},
                            {"headerName": "Billed ÷ paid", "type": "numericColumn", "minWidth": 120,
                             "filter": "agNumberColumnFilter",
                             "valueGetter": {"function": f"params.data['{TOTAL}'] ? "
                                                         f"params.data['{CHARGES}'] / params.data['{TOTAL}'] : null"},
                             "valueFormatter": {"function": "params.value == null ? '' : d3.format('.1f')(params.value) + '×'"}},
                        ],
                        defaultColDef={"resizable": True, "sortable": True, "floatingFilter": False},
                        dashGridOptions={
                            "pagination": True,
                            "paginationPageSize": 20,
                            "paginationPageSizeSelector": [20, 50, 100],
                            "animateRows": False,
                            "suppressCellFocus": True,
                            "tooltipShowDelay": 300,
                        },
                        csvExportParams={"fileName": "medicare_provider_charges.csv"},
                        className="ag-theme-quartz",
                        style={"height": "560px"},
                    ),
                ],
            )
        ),
        html.Footer(
            [
                "Source: ",
                html.A("CMS Medicare Inpatient Hospitals by Provider and Service, FY2016",
                       href="https://data.cms.gov/provider-summary-by-type-of-service/medicare-inpatient-hospitals",
                       target="_blank", rel="noopener"),
                ". Averages are weighted by discharges. “Billed” is the hospital's list charge; "
                "“Total paid” includes Medicare, co-payments and deductibles.",
            ],
            className="footnote",
        ),
        dcc.Store(id="hospital"),
    ]
)
add_why_plotly(app, APP_DIR, floating=False)


# ---------------------------------------------------------------------------
# Callbacks
# ---------------------------------------------------------------------------

@app.callback(
    Output("regions", "options"),
    Output("regions", "value"),
    Output("procedures", "options"),
    Output("procedures", "value"),
    Input("state", "value"),
)
def update_filter_options(state):
    df = load_state(state)
    regions = sorted(df[REGION].dropna().unique())
    # Most common procedures first so the list is useful before typing.
    procs = df.groupby(DRG)[DISCHARGES].sum().sort_values(ascending=False).index
    return (
        [{"label": r.split(" - ", 1)[-1], "value": r} for r in regions],
        None,
        [{"label": p, "value": p} for p in procs],
        None,
    )


@app.callback(
    Output("hospital", "data"),
    Input("map", "clickData"),
    Input("top-hospitals", "clickData"),
    Input({"type": "clear-hospital", "index": dash.ALL}, "n_clicks"),
    Input("state", "value"),
    Input("regions", "value"),
    Input("procedures", "value"),
    prevent_initial_call=True,
)
def select_hospital(map_click, bar_click, _clear, *_):
    trigger = ctx.triggered_id
    if trigger == "map" and map_click:
        return map_click["points"][0]["customdata"][0]
    if trigger == "top-hospitals" and bar_click:
        return bar_click["points"][0]["customdata"][0]
    return None


@app.callback(
    Output("hospital-chip", "children"),
    Input("hospital", "data"),
    State("state", "value"),
)
def hospital_chip(hospital, state):
    if hospital is None:
        return None
    rows = load_state(state)
    rows = rows[rows["Provider Id"] == hospital]
    if rows.empty:
        return None
    name = rows["Provider Name"].iloc[0]
    return html.Div(
        [
            html.Span(name, className="chip-label", title=name),
            html.Button("×", id={"type": "clear-hospital", "index": 0}, n_clicks=0,
                        className="chip-x", title="Show all hospitals"),
        ],
        className="chip",
    )


@app.callback(
    Output("kpi-hospitals", "value"),
    Output("kpi-discharges", "value"),
    Output("kpi-charge", "value"),
    Output("kpi-paid", "value"),
    Output("kpi-ratio", "value"),
    Input("state", "value"),
    Input("regions", "value"),
    Input("procedures", "value"),
    Input("hospital", "data"),
)
def update_kpis(state, regions, procedures, hospital):
    df = filtered(state, regions, procedures, hospital)
    if df.empty:
        return "0", "0", "–", "–", "–"
    charge, paid = weighted(df, CHARGES), weighted(df, TOTAL)
    return (
        f"{df['Provider Id'].nunique():,}",
        f"{int(df[DISCHARGES].sum()):,}",
        money(charge),
        money(paid),
        f"{charge / paid:.1f}×" if paid else "–",
    )


def hospital_summary(df, metric):
    g = df.assign(_w=df[metric] * df[DISCHARGES]).groupby(
        ["Provider Id", "Provider Name", "Provider City", "lat", "lon"], as_index=False
    ).agg(_w=("_w", "sum"), discharges=(DISCHARGES, "sum"), procedures=(DRG, "nunique"))
    g["value"] = g["_w"] / g["discharges"]
    return g.drop(columns="_w").dropna(subset=["lat", "lon", "value"])


@app.callback(
    Output("map", "figure"),
    Output("map-title", "title"),
    Input("state", "value"),
    Input("regions", "value"),
    Input("procedures", "value"),
    Input("metric", "value"),
    Input("hospital", "data"),
)
def update_map(state, regions, procedures, metric, hospital):
    title = f"Hospitals in {STATE_NAMES.get(state, state)} · colour = avg {METRICS[metric].lower()} per stay"
    hs = hospital_summary(filtered(state, regions, procedures), metric)
    if hs.empty:
        return empty_figure("No hospitals match these filters", 500), title

    size = 8 + 22 * (hs["discharges"] / hs["discharges"].max()) ** 0.5
    selected = hs["Provider Id"] == hospital if hospital is not None else None

    fig = go.Figure(
        go.Scattermap(
            lat=hs["lat"],
            lon=hs["lon"],
            mode="markers",
            marker=dict(
                size=size,
                color=hs["value"],
                colorscale=SEQ_BLUE,
                opacity=0.85 if selected is None else [1.0 if s else 0.25 for s in selected],
                colorbar=dict(title=dict(text="Avg per stay", font=dict(size=11)), tickformat="$~s",
                              thickness=12, len=0.6, x=0.99, xanchor="right", bgcolor="rgba(255,255,255,0.85)"),
            ),
            customdata=hs[["Provider Id", "Provider Name", "Provider City", "value", "discharges", "procedures"]],
            hovertemplate=(
                "<b>%{customdata[1]}</b><br>%{customdata[2]}<br>"
                f"Avg {METRICS[metric].lower()}: " "$%{customdata[3]:,.0f}<br>"
                "Discharges: %{customdata[4]:,}<br>Procedures: %{customdata[5]}<extra></extra>"
            ),
        )
    )
    if hospital is not None and selected.any():
        center = dict(lat=float(hs.loc[selected, "lat"].iloc[0]), lon=float(hs.loc[selected, "lon"].iloc[0]))
        zoom = 9
    else:
        center = dict(lat=float(hs["lat"].median()), lon=float(hs["lon"].median()))
        span = max(hs["lat"].max() - hs["lat"].min(), hs["lon"].max() - hs["lon"].min(), 0.5)
        zoom = max(2.5, min(9, 8.2 - 1.45 * float(pd.Series([span]).pipe(lambda s: s.apply(lambda v: __import__("math").log2(v))).iloc[0])))
    base_layout(fig, map=dict(style="carto-positron", center=center, zoom=zoom),
                margin=dict(l=0, r=0, t=0, b=0), height=500, uirevision=f"{state}-{hospital}")
    return fig, title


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
        return empty_figure("No procedures match these filters")

    g = df.assign(_c=df[CHARGES] * df[DISCHARGES], _p=df[TOTAL] * df[DISCHARGES]).groupby(DRG).agg(
        c=("_c", "sum"), p=("_p", "sum"), n=(DISCHARGES, "sum"))
    g = g.nlargest(12, "n")
    g["billed"], g["paid"] = g["c"] / g["n"], g["p"] / g["n"]
    g = g.sort_values("billed")
    labels = [short(d.split(" - ", 1)[-1].capitalize(), 42) for d in g.index]

    fig = go.Figure()
    for (_, r), y in zip(g.iterrows(), labels):
        fig.add_trace(go.Scatter(x=[r["paid"], r["billed"]], y=[y, y], mode="lines",
                                 line=dict(color=GRID, width=3), hoverinfo="skip", showlegend=False))
    common = dict(y=labels, mode="markers", customdata=list(zip(g.index, g["billed"], g["paid"], g["n"])))
    hover = ("<b>%{customdata[0]}</b><br>Billed: $%{customdata[1]:,.0f}<br>Paid: $%{customdata[2]:,.0f}"
             "<br>Billed ÷ paid: %{text}<br>Discharges: %{customdata[3]:,}<extra></extra>")
    ratio = [f"{b / p:.1f}×" for b, p in zip(g["billed"], g["paid"])]
    fig.add_trace(go.Scatter(x=g["paid"], name="Total paid", text=ratio, hovertemplate=hover,
                             marker=dict(color=PAYMENT, size=11, line=dict(color="white", width=2)), **common))
    fig.add_trace(go.Scatter(x=g["billed"], name="Billed", text=ratio, hovertemplate=hover,
                             marker=dict(color=CHARGE, size=11, line=dict(color="white", width=2)), **common))
    base_layout(
        fig, height=420, margin=dict(l=8, r=16, t=8, b=8),
        legend=dict(orientation="h", y=1.06, x=0, xanchor="left", font=dict(size=12)),
        xaxis=dict(tickformat="$~s", gridcolor=GRID, zeroline=False, title=None, rangemode="tozero"),
        yaxis=dict(automargin=True, tickfont=dict(size=11), title=None),
        hovermode="closest",
    )
    return fig


@app.callback(
    Output("top-hospitals", "figure"),
    Output("top-title", "title"),
    Input("state", "value"),
    Input("regions", "value"),
    Input("procedures", "value"),
    Input("metric", "value"),
    Input("hospital", "data"),
)
def update_top_hospitals(state, regions, procedures, metric, hospital):
    title = f"Highest avg {METRICS[metric].lower()} per stay"
    hs = hospital_summary(filtered(state, regions, procedures), metric)
    hs = hs[hs["discharges"] >= 50]  # ignore tiny providers whose average is noisy
    if hs.empty:
        return empty_figure("Not enough discharges to rank hospitals"), title

    top = hs.nlargest(12, "value").sort_values("value")
    colors = [CHARGE if hospital is None or pid == hospital else "#BCD6F2" for pid in top["Provider Id"]]
    fig = go.Figure(
        go.Bar(
            x=top["value"],
            y=[short(n, 34) for n in top["Provider Name"]],
            orientation="h",
            marker=dict(color=colors, cornerradius=4),
            text=[money(v) for v in top["value"]],
            textposition="outside",
            cliponaxis=False,
            textfont=dict(color=INK, size=11),
            customdata=top[["Provider Id", "Provider Name", "Provider City", "discharges"]],
            hovertemplate=("<b>%{customdata[1]}</b><br>%{customdata[2]}<br>Avg: $%{x:,.0f}"
                           "<br>Discharges: %{customdata[3]:,}<br><i>Click to drill in</i><extra></extra>"),
        )
    )
    base_layout(
        fig, height=420, margin=dict(l=8, r=48, t=8, b=8), bargap=0.25,
        xaxis=dict(tickformat="$~s", gridcolor=GRID, zeroline=False, title=None),
        yaxis=dict(automargin=True, tickfont=dict(size=11), title=None),
    )
    return fig, title


@app.callback(
    Output("table", "rowData"),
    Output("table-title", "title"),
    Input("state", "value"),
    Input("regions", "value"),
    Input("procedures", "value"),
    Input("hospital", "data"),
)
def update_table(state, regions, procedures, hospital):
    df = filtered(state, regions, procedures, hospital)
    rows = df[TABLE_COLUMNS].sort_values(CHARGES, ascending=False)
    return rows.to_dict("records"), f"Provider charges · {len(rows):,} hospital–procedure rows"


@app.callback(
    Output("table", "exportDataAsCsv"),
    Input("export", "n_clicks"),
    prevent_initial_call=True,
)
def export_csv(_):
    return True


if __name__ == "__main__":
    app.run(debug=True)
