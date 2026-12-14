"""Portfolio Risk Monitor for Bloomberg — a Plotly Dash demo on synthetic data.

Business question: how is our multi-asset portfolio performing vs its benchmark,
and where is the risk concentrated? (A PM's morning risk check.)

Run:  python app.py  →  http://127.0.0.1:8091
"""

import os
from pathlib import Path

import dash_ag_grid as dag
import dash_mantine_components as dmc
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from dash import Dash, Input, Output, State, callback, ctx, dcc, html, no_update
from dash_iconify import DashIconify
from plotly.subplots import make_subplots
from why_plotly import add_why_plotly, header_buttons


def split_pinned(defs):
    """AG Grid repeats a group header when a pinned child splits the group ("Ticket | Ticket").
    Lift pinned children out of mixed groups so every group header shows once."""
    out = []
    for d in defs:
        kids = d.get("children")
        if kids and any(k.get("pinned") for k in kids) and not all(k.get("pinned") for k in kids):
            out += [k for k in kids if k.get("pinned")]
            out.append({**d, "children": [k for k in kids if not k.get("pinned")]})
        else:
            out.append(d)
    return out

DATA_DIR = Path(__file__).parent / "data"
TODAY = pd.Timestamp("2026-11-10")  # "as of" date the synthetic data was generated for
BENCH = "NBMA Index"
BENCH_NAME = "Northbridge Multi-Asset 60/40"

# ----------------------------------------------------------------------------- brand
BRAND = {
    "amber": "#FB8B1E",      # Terminal amber (function keys, headings)
    "amber_dark": "#B05E06",
    "black": "#000000",      # Terminal background
    "panel": "#0E0E0E",      # panel / card background
    "border": "#2A2A2A",
    "grid": "#1E1E1E",
    "text": "#E6E6E6",
    "text_weak": "#8C8C8C",
    "blue": "#0068FF",       # Terminal blue
    "blue_light": "#4D9BFF",
    "success": "#4AF6C3",    # Terminal up-tick green
    "error": "#FF433D",      # Terminal down-tick red
}
FONT = '"IBM Plex Sans Condensed", "Arial Narrow", Helvetica, Arial, sans-serif'
MONO = '"IBM Plex Mono", Menlo, Consolas, monospace'
GOOGLE_FONTS = ("https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600"
                "&family=IBM+Plex+Sans+Condensed:wght@400;500;600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap")

pio.templates["bloomberg"] = go.layout.Template(
    layout=dict(
        font=dict(family=MONO, size=11, color=BRAND["text"]),
        colorway=[BRAND["amber"], BRAND["blue_light"], BRAND["text_weak"], BRAND["success"]],
        paper_bgcolor="#000000",
        plot_bgcolor="#000000",
        margin=dict(l=8, r=16, t=8, b=8),
        xaxis=dict(gridcolor="#2A2A2A", griddash="dot", gridwidth=1, linecolor="#3A3A3A", linewidth=1,
                   zeroline=False, automargin=True, tickfont=dict(family=MONO, size=10),
                   title=dict(font=dict(family=MONO, size=10, color=BRAND["amber"]))),
        yaxis=dict(gridcolor="#2A2A2A", griddash="dot", gridwidth=1, linecolor="#3A3A3A", linewidth=1,
                   zeroline=False, automargin=True, tickfont=dict(family=MONO, size=10),
                   title=dict(font=dict(family=MONO, size=10, color=BRAND["amber"]))),
        hoverlabel=dict(bgcolor="#000000", bordercolor=BRAND["amber"], align="left",
                        font=dict(family=MONO, size=11, color=BRAND["text"])),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="right", x=1, title=None,
                    bgcolor="rgba(0,0,0,0)", font=dict(family=MONO, size=10)),
        bargap=0.2,
    ),
    data=dict(scatter=[go.Scatter(line=dict(width=1))]),
)
pio.templates.default = "plotly_dark+bloomberg"

REGION = {"US": "North America", "CA": "North America", "GB": "Europe", "DE": "Europe",
          "FR": "Europe", "NL": "Europe", "CH": "Europe", "AU": "Asia Pacific",
          "SG": "Asia Pacific", "BR": "Emerging", "IN": "Emerging"}
REGIONS = ["North America", "Europe", "Asia Pacific", "Emerging"]


# ----------------------------------------------------------------------------- data
BBG_QUOTE_URL = os.environ.get("BBG_QUOTE_URL", "https://www.bloomberg.com/quote")


def bbg_quote_url(security):
    """'AAPL US Equity' -> https://www.bloomberg.com/quote/AAPL:US (equities only; bonds have no public page)."""
    parts = security.split()
    return f"{BBG_QUOTE_URL}/{parts[0]}:{parts[1]}" if len(parts) >= 3 and parts[-1] == "Equity" else None


def terminal_cmds(security, asset_class):
    """Terminal functions worth jumping to for this security."""
    fns = ["DES", "GP", "HP", "FA", "CN"] if asset_class == "Equity" else ["DES", "YAS", "GP", "CF"]
    return [f"{security} {f} <GO>" for f in fns]


def load_data():
    """Return (holdings, prices) using Bloomberg field mnemonics as column names.

    holdings: one row per security (port/bench weights + reference fields).
    prices:   wide daily PX_LAST, one column per security plus the benchmark index.

    Today this reads the synthetic CSVs in ./data. To go live with blpapi (Desktop API on a
    Terminal machine, or Server API / B-PIPE), replace the read_csv calls:

        import blpapi
        opts = blpapi.SessionOptions()
        opts.setServerHost(os.environ.get("BLP_HOST", "localhost"))
        opts.setServerPort(int(os.environ.get("BLP_PORT", "8194")))
        session = blpapi.Session(opts); session.start(); session.openService("//blp/refdata")
        refdata = session.getService("//blp/refdata")
        # ReferenceDataRequest  → NAME, GICS_SECTOR_NAME, COUNTRY_ISO, CRNCY, CUR_MKT_CAP,
        #                         VOLATILITY_30D, BETA_ADJ_OVERRIDABLE, YLD_YTM_MID, DUR_ADJ_MID
        # HistoricalDataRequest → PX_LAST, daily, 2 years
        # port_weight comes from your OMS / PORT; bench_weight from the index (INDX_MWEIGHT).
    """
    holdings = pd.read_csv(DATA_DIR / "holdings.csv")
    hist = pd.read_csv(DATA_DIR / "price_history.csv", parse_dates=["date"])
    prices = hist.pivot(index="date", columns="security", values="PX_LAST").sort_index()
    holdings["region"] = holdings["COUNTRY_ISO"].map(REGION)
    holdings["active_weight"] = holdings["port_weight"] - holdings["bench_weight"]
    holdings["ticker"] = holdings["security"].str.split().str[0]
    holdings["short"] = holdings["security"].str.replace(r" (Equity|Corp)$", "", regex=True)
    holdings["bbg_url"] = [bbg_quote_url(s) if ac == "Equity" else None
                           for s, ac in zip(holdings["security"], holdings["asset_class"])]
    return holdings, prices


HOLD, PX = load_data()
SECS = HOLD["security"].tolist()
RET = PX.pct_change().fillna(0.0)
W_PORT = HOLD.set_index("security")["port_weight"] / 100
W_BENCH = HOLD.set_index("security")["bench_weight"] / 100
PORT_R = RET[SECS] @ W_PORT                      # daily-rebalanced to target weights
BENCH_R = RET[BENCH]
ACTIVE_R = PORT_R - BENCH_R
ROLL = 63  # ~3 months of trading days
ROLLING = pd.DataFrame({
    "port": PORT_R.rolling(ROLL).std() * np.sqrt(252),
    "bench": BENCH_R.rolling(ROLL).std() * np.sqrt(252),
    "te": ACTIVE_R.rolling(ROLL).std() * np.sqrt(252),
})
SECTORS_ALL = sorted(HOLD["GICS_SECTOR_NAME"].unique())

RANGES = {"1M": TODAY - pd.DateOffset(months=1), "3M": TODAY - pd.DateOffset(months=3),
          "YTD": pd.Timestamp(TODAY.year - 1, 12, 31), "1Y": TODAY - pd.DateOffset(years=1),
          "2Y": PX.index[0]}


def pct(v, d=2, sign=True):
    if v is None or pd.isna(v):
        return "—"
    return f"{v * 100:+.{d}f}%" if sign else f"{v * 100:.{d}f}%"


def up_down(v):
    if v is None or pd.isna(v):
        return BRAND["text_weak"]
    return BRAND["success"] if v >= 0 else BRAND["error"]


# ----------------------------------------------------------------------------- UI pieces
def info(text):
    return dmc.Tooltip(label=text, multiline=True, w=260, withArrow=True, position="bottom", children=dmc.ThemeIcon(
        DashIconify(icon="tabler:info-circle", width=14), variant="transparent", size="xs", color="gray"))


_PANEL_N = [0]


def card(title, children, subtitle=None, fn=None, tip=None, action=None):
    """Terminal-style tiled panel: amber-on-black tab strip with a numeric panel code."""
    _PANEL_N[0] += 1
    sub = (subtitle if (subtitle is not None and not isinstance(subtitle, str))
           else (html.Span(subtitle, className="bb-ptitle-sub") if subtitle else None))
    chip = (html.Span([DashIconify(icon="tabler:hand-click", width=13), action], className="bb-action")
            if action else None)
    return html.Div(className="bb-panel" + (" bb-clickable" if action else ""), children=[
        html.Div(className="bb-ptab", children=[
            html.Span(title, className="bb-ptitle", title=tip),
            chip,
            html.Div(sub, className="bb-ptab-r"),
        ]),
        html.Div(children, className="bb-pbody"),
    ])


def kpi(id_, label, tip, spark=True):
    """One cell of the single-line stats row (Terminal header line)."""
    return html.Div(className="bb-stat", title=tip, children=[
        html.Span(label.upper(), className="bb-stat-k"),
        dmc.Text(id=f"{id_}-value", className="bb-stat-v"),
        dmc.Text(id=f"{id_}-sub", className="bb-stat-s"),
        dcc.Graph(id=f"{id_}-spark", config={"displayModeBar": False, "staticPlot": True},
                  className="bb-stat-spark", style={"height": 18, "width": 64}) if spark else
        dmc.Progress(id=f"{id_}-bar", value=0, color="bbamber", size=4, w=64, radius=0),
    ])


def graph(id_, height=300):
    return dcc.Loading(color=BRAND["amber"], type="circle", delay_show=250, children=dcc.Graph(
        id=id_, config={"displayModeBar": False}, style={"height": height}))


def code(snippet, lang="python"):
    return dmc.CodeHighlight(code=snippet.strip(), language=lang, withCopyButton=True, mt="xs")


def section(value, icon, title, *body):
    return dmc.AccordionItem(value=value, children=[
        dmc.AccordionControl(title, icon=DashIconify(icon=icon, width=18, color=BRAND["amber"])),
        dmc.AccordionPanel(list(body)),
    ])


P = lambda text: dmc.Text(text, size="sm", mb=6)  # noqa: E731
LI = lambda *items: dmc.List(size="sm", spacing=4, mb="xs", children=[dmc.ListItem(i) for i in items])  # noqa: E731
WORDMARK = lambda size: dmc.Text("Bloomberg", className="bb-wordmark", fz=size)  # noqa: E731

CONNECT_DRAWER = dmc.Drawer(
    id="connect-drawer",
    position="right",
    size=560,
    padding="lg",
    title=dmc.Group(gap="xs", children=[
        WORDMARK(22),
        dmc.Text("Connect Dash to Bloomberg", fw=700, size="lg"),
    ]),
    children=[
        dmc.Text(
            "This demo reads synthetic CSVs for fictional securities. The columns use Bloomberg field "
            "mnemonics (PX_LAST, CHG_PCT_1D, GICS_SECTOR_NAME, COUNTRY_ISO, CRNCY, CUR_MKT_CAP, "
            "VOLATILITY_30D, BETA_ADJ_OVERRIDABLE, YLD_YTM_MID, DUR_ADJ_MID). Swap load_data() in app.py "
            "for one of the options below and the rest of the app works unchanged. Check each mnemonic "
            "with FLDS <GO> before you rely on it.",
            size="sm", c="dimmed", mb="md",
        ),
        dmc.Alert(
            "Licensing matters more than code here. Data pulled through a Terminal's Desktop API is licensed "
            "to that Terminal user. Showing it in a shared Dash app to people without their own entitlement "
            "is redistribution and generally needs an enterprise licence (Server API / B-PIPE with "
            "entitlements, or Data License with the right usage rights). Confirm with your Bloomberg account "
            "team before you deploy.",
            title="Read this first", color="bbamber", variant="light", mb="md",
            icon=DashIconify(icon="tabler:alert-triangle", width=18),
        ),
        dmc.Accordion(
            multiple=True, value=["prereq", "sdk"], variant="separated", radius=0,
            children=[
                section("prereq", "tabler:list-check", "1 · Which Bloomberg product?",
                    LI(
                        "Desktop API (DAPI): runs on a machine with a logged-in Terminal. Your code connects to "
                        "the local Bloomberg process at localhost:8194. Good for personal analysis. Not for "
                        "serving other users.",
                        "Server API (SAPI): an enterprise server process that apps on your network connect to, "
                        "using the same blpapi calls. It is tied to Terminal users and their entitlements.",
                        "B-PIPE: Bloomberg's enterprise market-data feed for applications. It is licensed per "
                        "application/user and has its own entitlement checks. It is the usual choice for a "
                        "shared, real-time app.",
                        "Data License: per-security bulk data (reference, pricing, history) delivered over the "
                        "REST Hypermedia API, SFTP or cloud delivery. A good fit for a scheduled refresh of "
                        "an app like this one.",
                    ),
                    P("blpapi code is the same for DAPI, SAPI and B-PIPE. Only the host, port and "
                      "authentication options change."),
                ),
                section("sdk", "tabler:brand-python", "2 · Official Python API (blpapi)",
                    P("blpapi is published on Bloomberg's own package index, not on public PyPI:"),
                    code("python -m pip install --index-url=https://blpapi.bloomberg.com/repository/releases/python/simple/ blpapi",
                         lang="bash"),
                    P("Reference + history for the holdings, straight into pandas:"),
                    code('''
import os
import blpapi
import pandas as pd

opts = blpapi.SessionOptions()
opts.setServerHost(os.environ.get("BLP_HOST", "localhost"))   # DAPI: localhost
opts.setServerPort(int(os.environ.get("BLP_PORT", "8194")))
session = blpapi.Session(opts)
if not session.start() or not session.openService("//blp/refdata"):
    raise RuntimeError("Could not connect to Bloomberg")
refdata = session.getService("//blp/refdata")

SECURITIES = ["XXXX US Equity", "YYYY LN Equity"]   # your holdings

req = refdata.createRequest("HistoricalDataRequest")
for s in SECURITIES:
    req.getElement("securities").appendValue(s)
req.getElement("fields").appendValue("PX_LAST")
req.set("startDate", "20241111")
req.set("endDate", "20261110")
req.set("periodicitySelection", "DAILY")
session.sendRequest(req)

rows = []
while True:
    ev = session.nextEvent(500)
    for msg in ev:
        if not msg.hasElement("securityData"):
            continue
        sd = msg.getElement("securityData")
        sec = sd.getElementAsString("security")
        fd = sd.getElement("fieldData")
        for i in range(fd.numValues()):
            pt = fd.getValueAsElement(i)
            rows.append({"date": pt.getElementAsDatetime("date"),
                         "security": sec,
                         "PX_LAST": pt.getElementAsFloat("PX_LAST")})
    if ev.eventType() == blpapi.Event.RESPONSE:
        break

history = pd.DataFrame(rows)
# ReferenceDataRequest works the same way for GICS_SECTOR_NAME,
# COUNTRY_ISO, CRNCY, VOLATILITY_30D, YLD_YTM_MID, DUR_ADJ_MID ...
'''),
                ),
                section("xbbg", "tabler:packages", "3 · xbbg (community wrapper, unofficial)",
                    P("xbbg is an independent open-source project. It is not made or supported by Bloomberg. "
                      "It wraps the same API in Excel-style calls (bdp / bdh / bds) and still needs an "
                      "authorised Bloomberg connection (Terminal/DAPI, SAPI or B-PIPE)."),
                    code('''pip install "xbbg[pandas]"''', lang="bash"),
                    code('''
from xbbg import blp

ref = blp.bdp(SECURITIES, ["NAME", "GICS_SECTOR_NAME", "COUNTRY_ISO", "CRNCY"])
hist = blp.bdh(SECURITIES, "PX_LAST", "2024-11-11", "2026-11-10")
# check the xbbg docs for the exact frame shape your version returns
'''),
                ),
                section("dl", "tabler:api", "4 · Data License (REST Hypermedia API)",
                    P("Data License is Bloomberg's per-security data product. Its REST API (the Hypermedia "
                      "API, base https://api.bloomberg.com/eap) is link-driven. You define what to fetch "
                      "(a universe of securities, a field list, a trigger), submit a request, then download "
                      "the output file from your catalog. SFTP delivery works too."),
                    LI(
                        "Credentials are created in Bloomberg's Data License / Enterprise Console. Each call "
                        "is signed with a JWT generated from that credential.",
                        "Bloomberg ships Python samples and the full API reference to licensed clients. Start "
                        "from those rather than hand-writing the request flow.",
                        "Data License is billed by content, so request only the fields and securities the app "
                        "needs, on a daily schedule, and cache the result.",
                    ),
                ),
                section("cloud", "tabler:cloud-data-connection", "5 · Cloud & Snowflake delivery",
                    P("Data License content can be delivered straight into cloud storage and warehouses. "
                      "Dash Enterprise then reads it like any other table:"),
                    LI(
                        "Snowflake: a Bloomberg Snowflake Native App (built on Data License Plus) brings your "
                        "Data License subscriptions into your Snowflake account.",
                        "Google Cloud: Data License / DL+ delivery into BigQuery.",
                        "AWS (S3) and Microsoft Azure (Blob Storage) delivery are also available.",
                        "Access always follows your Data License contract. These are delivery channels, not "
                        "public marketplace data.",
                    ),
                    code('''
import os, snowflake.connector, pandas as pd

conn = snowflake.connector.connect(
    account=os.environ["SNOWFLAKE_ACCOUNT"], user=os.environ["SNOWFLAKE_USER"],
    authenticator="SNOWFLAKE_JWT", private_key_file=os.environ["SNOWFLAKE_KEY_PATH"],
)
# table names depend on how your DL+ app is provisioned
px = pd.read_sql("SELECT * FROM <db>.<schema>.<pricing_table>", conn)
'''),
                ),
                section("secrets", "tabler:key", "6 · Credentials, licensing & caching",
                    LI(
                        "Desktop API only works on a machine with a logged-in Terminal. You cannot run it on a "
                        "Dash Enterprise or Plotly Cloud server.",
                        "For a shared app, use SAPI / B-PIPE (enforce per-user entitlements) or Data License "
                        "content you are licensed to display to those users.",
                        "Keep hosts, ports and Data License credentials in environment variables / app "
                        "secrets. Never commit them.",
                        "Cache pulls (e.g. flask-caching or a nightly job writing to your warehouse). "
                        "Bloomberg enforces request and data limits.",
                    ),
                    code('''
# .env  (local only — add to .gitignore)
BLP_HOST=localhost
BLP_PORT=8194
''', lang="bash"),
                ),
                section("docs", "tabler:book", "7 · Docs & references",
                    dmc.Stack(gap=4, children=[
                        dmc.Anchor(t, href=h, target="_blank", size="sm", c=BRAND["amber"]) for t, h in [
                            ("Bloomberg API Library (blpapi downloads & guides)",
                             "https://www.bloomberg.com/professional/support/api-library/"),
                            ("blpapi Python package index",
                             "https://blpapi.bloomberg.com/repository/releases/python/simple/blpapi/"),
                            ("Bloomberg Data License", "https://professional.bloomberg.com/products/data/data-license/"),
                            ("Data License Plus (DL+)",
                             "https://professional.bloomberg.com/products/data/data-license/dl-plus/"),
                            ("Bloomberg Snowflake Native App (press release)",
                             "https://www.bloomberg.com/company/press/bloomberg-simplifies-data-management-with-new-snowflake-native-app-in-the-data-cloud"),
                            ("xbbg (unofficial, community)", "https://xbbg.org/"),
                            ("Dash Enterprise", "https://plotly.com/dash/"),
                        ]
                    ]),
                ),
            ],
        ),
    ],
)

_SRC_BTN, _WP_BTN = header_buttons("bloomberg-portfolio-risk-monitor", className="bb-btn")

# One header row: every control in it is a working button.
HEADER = html.Div(className="bb-top", children=[
    html.Div(className="bb-cmdbar", children=[
        WORDMARK(18),
        html.Span(className="bb-cmd-sep"),
        html.Span("Portfolio Risk Monitor", className="bb-cmd-title"),
        html.Span(f"Last sync {TODAY:%d %b %Y} 07:42 ET", className="bb-cmd-sync"),
        html.Div(className="bb-cmd-actions", children=[
            html.Button([DashIconify(icon="tabler:plug-connected", width=14), "Connect"], id="open-drawer",
                        n_clicks=0, className="bb-btn", title="Connect Dash to Bloomberg"),
            _SRC_BTN,
            _WP_BTN,
        ]),
    ]),
])


def tape():
    """Static 'as of' strip: portfolio, benchmark and the biggest movers today."""
    held = HOLD[HOLD["port_weight"] > 0].sort_values("CHG_PCT_1D")
    p1, b1 = PORT_R.iloc[-1], BENCH_R.iloc[-1]
    items = [("PORT", p1), (BENCH, b1)] + [
        (r.short, r.CHG_PCT_1D / 100) for r in pd.concat([held.head(3), held.tail(2)]).itertuples()]
    return html.Div(className="bb-tape", children=[
        *[html.Span([html.Span(k, className="bb-tape-k"),
                     html.Span(pct(v), style={"color": up_down(v)})], className="bb-tape-item")
          for k, v in items],
    ])


def num_fmt(fmt, null="—"):
    return {"function": f"params.value == null ? '{null}' : d3.format('{fmt}')(params.value)"}


def pos_neg_style(strong=False):
    w = 600 if strong else 400
    return {"styleConditions": [
        {"condition": "params.value < 0", "style": {"color": BRAND["error"], "fontWeight": w}},
        {"condition": "params.value > 0", "style": {"color": BRAND["success"], "fontWeight": w}}]}


R = {"type": "rightAligned"}
COLUMN_DEFS = [
    {"headerName": "Security", "openByDefault": True, "children": [
        {"field": "security", "headerName": "Security", "pinned": "left", "minWidth": 210,
         "headerTooltip": "Bloomberg security identifier: TICKER EXCH YellowKey", "tooltipField": "NAME"},
        {"field": "NAME", "headerName": "Name", "minWidth": 190, "columnGroupShow": "open"},
        {"field": "asset_class", "headerName": "Asset class", "width": 115, "columnGroupShow": "open",
         "cellStyle": {"styleConditions": [
             {"condition": "params.value == 'Fixed Income'", "style": {"color": BRAND["blue_light"]}}]}},
        {"field": "GICS_SECTOR_NAME", "headerName": "Sector", "minWidth": 170, "columnGroupShow": "open"},
        {"field": "COUNTRY_ISO", "headerName": "Ctry", "width": 75, "columnGroupShow": "open"},
    ]},
    {"headerName": "Weights (%)", "openByDefault": True, "children": [
        {"field": "port_weight", "headerName": "Port", **R, "width": 90, "valueFormatter": num_fmt(".2f"),
         "cellStyle": {"styleConditions": [
             {"condition": "params.value >= 5", "style": {"backgroundColor": "rgba(251,139,30,0.25)",
                                                          "color": BRAND["amber"], "fontWeight": 700}}]}},
        {"field": "bench_weight", "headerName": "Bench", **R, "width": 90, "valueFormatter": num_fmt(".2f"),
         "columnGroupShow": "open"},
        {"field": "active_weight", "headerName": "Active (pts)", "width": 160, "cellRenderer": "ActiveBar",
         "headerTooltip": "Portfolio weight minus benchmark weight, in percentage points"},
    ]},
    {"headerName": "Market", "openByDefault": True, "children": [
        {"field": "PX_LAST", "headerName": "PX_LAST", **R, "width": 100, "valueFormatter": num_fmt(",.2f")},
        {"field": "CHG_PCT_1D", "headerName": "1D %", **R, "width": 85, "valueFormatter": num_fmt("+.2f"),
         "cellStyle": pos_neg_style(True)},
        {"field": "CRNCY", "headerName": "Crncy", "width": 80, "columnGroupShow": "open"},
        {"field": "CUR_MKT_CAP", "headerName": "Mkt cap", **R, "width": 105, "columnGroupShow": "open",
         "valueFormatter": {"function": "params.value == null ? '—' : d3.format('.3s')(params.value).replace('G','B')"}},
    ]},
    {"headerName": "Performance (window)", "openByDefault": True, "children": [
        {"field": "period_ret", "headerName": "Return %", **R, "width": 100, "valueFormatter": num_fmt("+.1f"),
         "cellStyle": pos_neg_style()},
        {"field": "contrib_bps", "headerName": "Contrib bps", **R, "width": 110, "valueFormatter": num_fmt("+.0f"),
         "columnGroupShow": "open"},
    ]},
    {"headerName": "Risk", "openByDefault": True, "children": [
        {"field": "te_share", "headerName": "% of TE", **R, "width": 160, "valueFormatter": num_fmt(".1f"),
         "headerTooltip": "Contribution to tracking-error variance (ex-ante, from return covariance)",
         "cellStyle": {"function": "params.value == null ? {} : {background: 'linear-gradient(90deg, "
                                    "' + (params.value >= 10 ? 'rgba(251,139,30,0.55)' : 'rgba(140,140,140,0.35)') + ' ' "
                                    "+ Math.min(Math.abs(params.value), 40) / 40 * 100 + '%, transparent 0)', "
                                    "textAlign: 'right', fontWeight: params.value >= 10 ? 700 : 400}"}},
        {"field": "VOLATILITY_30D", "headerName": "Vol 30D", **R, "width": 90, "valueFormatter": num_fmt(".1f"),
         "columnGroupShow": "open"},
        {"field": "BETA_ADJ_OVERRIDABLE", "headerName": "Beta", **R, "width": 80, "valueFormatter": num_fmt(".2f"),
         "columnGroupShow": "open"},
        {"field": "YLD_YTM_MID", "headerName": "YTM %", **R, "width": 85, "valueFormatter": num_fmt(".2f"),
         "columnGroupShow": "open"},
        {"field": "DUR_ADJ_MID", "headerName": "Mod dur", **R, "width": 90, "valueFormatter": num_fmt(".2f"),
         "columnGroupShow": "open"},
    ]},
    {"headerName": "Terminal", "children": [
        {"field": "bbg_url", "headerName": "Open", "pinned": "right", "width": 160, "cellRenderer": "TerminalCell",
         "sortable": False, "filter": False, "suppressNavigable": True,
         "headerTooltip": "Copy the DES command for the Terminal; equities also link to the public quote page"},
    ]},
]
GRID_OPTS = {"pagination": True, "paginationPageSize": 15, "paginationPageSizeSelector": False,
             "animateRows": True, "rowSelection": {"mode": "singleRow", "checkboxes": False,
                                                                   "enableClickSelection": True},
             "tooltipShowDelay": 300, "rowHeight": 24, "headerHeight": 24, "groupHeaderHeight": 22, "localeText": {"noRowsToShow": "No holdings in this selection"}}
GRID = dag.AgGrid(
    id="holdings-grid",
    getRowId="params.data.security",
    className="ag-theme-balham-dark",
    columnDefs=split_pinned(COLUMN_DEFS),
    defaultColDef={"sortable": True, "filter": True, "resizable": True},
    dashGridOptions=GRID_OPTS,
    csvExportParams={"fileName": "holdings.csv", "columnKeys": [
        "security", "NAME", "asset_class", "GICS_SECTOR_NAME", "port_weight", "bench_weight", "active_weight",
        "PX_LAST", "CHG_PCT_1D", "period_ret", "te_share"]},
    style={"height": 24 * 15 + 24 + 22 + 48},
)

GRID_TOOLS = dmc.Group(gap=4, wrap="nowrap", children=[
    dmc.Text(id="grid-sub", size="xs", c="dimmed", ff=MONO),
    dmc.TextInput(id="grid-q", placeholder="Search holdings…", size="xs", radius=0, w=150, className="bb-q",
                  leftSection=DashIconify(icon="tabler:search", width=12)),
    html.Button([DashIconify(icon="tabler:download", width=12), "Export CSV"], id="grid-csv", n_clicks=0,
                className="bb-btn bb-btn-sm"),
])

CONTROLS = html.Div(className="bb-toolbar", children=[
    html.Span("Range", className="bb-tb-k"),
    dmc.SegmentedControl(id="f-range", value="YTD", data=list(RANGES), radius=0, size="xs",
                         color="bbamber", className="bb-seg"),
    html.Span("Sector", className="bb-tb-k"),
    dmc.Select(id="f-sector", data=SECTORS_ALL, placeholder="All sectors", clearable=True, size="xs",
               radius=0, w=230, className="bb-select", comboboxProps={"zIndex": 300}),
    html.Button([DashIconify(icon="tabler:x", width=12), "Clear filter"], id="clear-sector", n_clicks=0,
                className="bb-btn bb-btn-sm"),
    dmc.Text(id="sector-badge", style={"display": "none"}),
    html.Span([DashIconify(icon="tabler:hand-click", width=13),
               "Charts marked with this icon are clickable · click any holding for its detail"],
              className="bb-tb-hint"),
])

THEME = {
    "primaryColor": "bbamber",
    "primaryShade": 6,
    "fontFamily": FONT,
    "fontFamilyMonospace": MONO,
    "headings": {"fontFamily": FONT},
    "defaultRadius": 0,
    "colors": {
        "bbamber": ["#FFF4E6", "#FFE3C2", "#FFCC8F", "#FFB45C", "#FFA035", "#FD941F",
                    "#FB8B1E", "#D97409", "#B05E06", "#7A4103"],
        "dark": ["#E6E6E6", "#C2C2C2", "#9A9A9A", "#6E6E6E", "#2A2A2A", "#1C1C1C",
                 "#121212", "#000000", "#000000", "#000000"],
    },
}

SEC_MODAL = dmc.Modal(id="sec-modal", opened=False, size="xl", centered=True, padding="md", radius=0,
                      title=dmc.Text("Security detail", fw=700), children=html.Div(id="sec-body"))

app = Dash(__name__, title="Portfolio Risk Monitor · Bloomberg", external_stylesheets=[GOOGLE_FONTS])
server = app.server

app.layout = dmc.MantineProvider(theme=THEME, forceColorScheme="dark", children=[
    dcc.Store(id="sel-sector", data=None),
    HEADER,
    tape(),
    CONNECT_DRAWER,
    SEC_MODAL,
    html.Div(className="bb-main", children=[
        CONTROLS,
        html.Div(className="bb-stats", children=[
            kpi("k-port", "Portfolio return", "Cumulative return of the book over the selected window, rebalanced "
                "daily to target weights (port_weight x PX_LAST returns)."),
            kpi("k-bench", "Benchmark return", f"Total return of {BENCH} ({BENCH_NAME}) over the same window."),
            kpi("k-active", "Active return", "Portfolio return minus benchmark return. The sparkline is the "
                "running active return."),
            kpi("k-te", "Tracking error (ann.)", "Annualised standard deviation of daily active returns. "
                "The sparkline is the rolling 3M tracking error."),
            kpi("k-top", "Largest risk name", "Security with the largest share of ex-ante tracking-error "
                "variance: active weight x (covariance x active weights) / total.", spark=False),
        ]),
        html.Div(className="bb-grid", children=[
            html.Div(className="bb-c8", children=card(
                "Cumulative return vs benchmark", graph("g-cum", 420),
                "Drawdown below · shaded = Europe sell-off", fn="COMP",
                tip="Portfolio and benchmark cumulative return; the lower panel is drawdown from the running peak.")),
            html.Div(className="bb-c4", children=card(
                "Risk: where active risk sits", graph("g-risk", 420),
                "Size = TE share · colour = active weight", fn="MARS",
                action="Click to filter or open",
                tip="Treemap of tracking-error contribution by sector then security. Amber tiles are overweights, "
                    "blue tiles underweights. Size uses the absolute contribution.")),
            html.Div(className="bb-c5", children=card(
                "Active weight by sector", graph("g-active", 360), "Portfolio minus benchmark, pts",
                fn="PORT", action="Click a bar to filter", tip="Sum of (port_weight − bench_weight) by GICS_SECTOR_NAME.")),
            html.Div(className="bb-c7", children=card(
                "Return attribution bridge", graph("g-water", 360),
                "Benchmark → portfolio, by sector", fn="PORT", action="Click a step to filter",
                tip="Active weight x security return per sector. 'Other' is the residual from daily "
                    "rebalancing and the index not equalling its constituents.")),
            html.Div(className="bb-c6", children=card(
                "Risk vs return", graph("g-scatter", 340),
                "Volatility vs return · size = weight", fn="HRA", action="Click a bubble for detail",
                tip="Realised annualised volatility against window return for held securities. Dashed "
                    "lines: median volatility and the benchmark return.")),
            html.Div(className="bb-c6", children=card(
                "Correlation, largest positions", graph("g-corr", 340),
                "Daily returns", fn="CORR", action="Click a cell for detail",
                tip="Pearson correlation of daily returns for the ten largest positions, over the window "
                    "(at least 3 months).")),
            html.Div(className="bb-c7", children=card(
                "Contribution to return", graph("g-heat", 320), "Sector × region, bps", fn="PORT", action="Click a row to filter",
                tip="Port weight x security return, summed by sector and region.")),
            html.Div(className="bb-c5", children=card(
                "Rolling 3M vol & tracking error", graph("g-roll", 320), "63d window, annualised", fn="HVT",
                tip="Rolling realised volatility of the portfolio, the benchmark and their "
                    "active return. The dotted line is an illustrative 4% tracking-error budget.")),
            html.Div(className="bb-c12", children=card("Holdings", GRID, GRID_TOOLS, fn="MON", action="Click a row for detail",
                tip="Click any row to open the security detail. Collapse column groups with the arrows in the "
                    "group headers. Amber = position ≥ 5% or ≥ 10% of TE.")),
        ]),
    ]),
    html.Div(className="bb-status", children=[
        html.Span("● SYNTHETIC DATA", className="bb-status-flag"),
        html.Span("Fictional securities, not market data", className="bb-status-i"),
        html.Span("Synthetic demo data with fictional securities · not affiliated with or endorsed by "
                  "Bloomberg L.P. or Bloomberg Finance L.P.", className="bb-status-disc"),
        html.Span(f"{TODAY:%d %b %Y}".upper() + " · Plotly Dash", className="bb-status-r"),
    ]),
])
add_why_plotly(app, "bloomberg-portfolio-risk-monitor", floating=False)


# ----------------------------------------------------------------------------- callbacks
@callback(Output("connect-drawer", "opened"), Input("open-drawer", "n_clicks"),
          State("connect-drawer", "opened"), prevent_initial_call=True)
def toggle_drawer(_, opened):
    return not opened


def _click_label(click, key="y"):
    if not click or not click.get("points"):
        return None
    return click["points"][0].get(key)


@callback(Output("sel-sector", "data"), Output("f-sector", "value"),
          Input("g-active", "clickData"), Input("g-heat", "clickData"), Input("g-water", "clickData"),
          Input("g-risk", "clickData"), Input("clear-sector", "n_clicks"), Input("f-sector", "value"),
          State("sel-sector", "data"), prevent_initial_call=True)
def pick_sector(active_click, heat_click, water_click, risk_click, _, dropdown, current):
    s = _pick_sector(active_click, heat_click, water_click, risk_click, dropdown, current)
    if s is no_update:
        return no_update, no_update
    return s, s


def _pick_sector(active_click, heat_click, water_click, risk_click, dropdown, current):
    trig = ctx.triggered_id
    if trig == "clear-sector":
        return None
    if trig == "f-sector":
        return dropdown if dropdown in SECTORS_ALL else None
    if trig == "g-risk":
        pid = _click_label(risk_click, "id")
        s = pid if pid in SECTORS_ALL else None   # leaf ids are 'sector||security' (those open the detail)
    else:
        s = _click_label({"g-active": active_click, "g-heat": heat_click, "g-water": water_click}[trig])
    if s not in SECTORS_ALL:
        return no_update
    return None if s == current else s


@callback(Output("holdings-grid", "dashGridOptions"), Input("grid-q", "value"))
def quick_filter(q):
    return {**GRID_OPTS, "quickFilterText": q or ""}


@callback(Output("holdings-grid", "exportDataAsCsv"), Input("grid-csv", "n_clicks"), prevent_initial_call=True)
def export_csv(_):
    return True


def empty_fig(msg="No data for this selection"):
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(color=BRAND["text_weak"], family=MONO))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def spark(y, color):
    fig = go.Figure(go.Scatter(x=list(range(len(y))), y=list(y), mode="lines", line=dict(color=color, width=1.6),
                               fill="tozeroy", fillcolor="rgba(140,140,140,0.10)", hoverinfo="skip"))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    return fig


def compute(range_key):
    """Per-security stats for the window plus portfolio/benchmark series."""
    start = RANGES.get(range_key, RANGES["YTD"])
    base = PX.index[PX.index <= start].max() if (PX.index <= start).any() else PX.index[0]
    win = RET.index > base
    r = RET.loc[win]
    px = PX.loc[base:]
    sec_ret = px[SECS].iloc[-1] / px[SECS].iloc[0] - 1
    vol = r[SECS].std() * np.sqrt(252) if len(r) > 2 else pd.Series(np.nan, index=SECS)
    # covariance for risk decomposition: at least ~3 months of history
    cov_r = RET.iloc[-max(len(r), ROLL):][SECS]
    cov = cov_r.cov().to_numpy() * 252
    a = (W_PORT - W_BENCH).reindex(SECS).to_numpy()
    var_a = float(a @ cov @ a)
    te_share = pd.Series(a * (cov @ a) / var_a if var_a > 0 else np.nan, index=SECS)
    stats = HOLD.set_index("security").assign(
        period_ret=sec_ret, vol=vol, contrib=W_PORT * sec_ret, te_share=te_share)
    pr = pd.concat([pd.Series([0.0], index=[base]), PORT_R.loc[win]])
    br = pd.concat([pd.Series([0.0], index=[base]), BENCH_R.loc[win]])
    return stats, pr, br


def rs_buttons():
    return dict(
        buttons=[dict(count=1, label="1M", step="month", stepmode="backward"),
                 dict(count=3, label="3M", step="month", stepmode="backward"),
                 dict(count=6, label="6M", step="month", stepmode="backward"),
                 dict(label="YTD", step="year", stepmode="todate"),
                 dict(count=1, label="1Y", step="year", stepmode="backward"),
                 dict(step="all", label="All")],
        bgcolor="#141414", activecolor=BRAND["amber"], bordercolor=BRAND["border"], borderwidth=1,
        font=dict(family=MONO, size=11, color=BRAND["text"]), x=0, y=1.0, yanchor="bottom")


@callback(
    Output("k-port-value", "children"), Output("k-port-sub", "children"),
    Output("k-bench-value", "children"), Output("k-bench-sub", "children"),
    Output("k-active-value", "children"), Output("k-active-sub", "children"),
    Output("k-te-value", "children"), Output("k-te-sub", "children"),
    Output("k-top-value", "children"), Output("k-top-sub", "children"),
    Output("k-port-value", "c"), Output("k-bench-value", "c"), Output("k-active-value", "c"),
    Output("k-port-spark", "figure"), Output("k-bench-spark", "figure"), Output("k-active-spark", "figure"),
    Output("k-te-spark", "figure"), Output("k-top-bar", "value"),
    Output("g-cum", "figure"), Output("g-risk", "figure"), Output("g-active", "figure"),
    Output("g-heat", "figure"), Output("g-scatter", "figure"), Output("g-roll", "figure"),
    Output("g-water", "figure"), Output("g-corr", "figure"),
    Output("holdings-grid", "rowData"), Output("grid-sub", "children"), Output("sector-badge", "children"),
    Input("f-range", "value"), Input("sel-sector", "data"),
)
def update(range_key, sector):
    range_key = range_key if range_key in RANGES else "YTD"
    sector = sector if sector in SECTORS_ALL else None
    stats, pr, br = compute(range_key)
    pw, bw = (1 + pr).cumprod(), (1 + br).cumprod()
    p_ret, b_ret = pw.iloc[-1] - 1, bw.iloc[-1] - 1
    active = p_ret - b_ret
    te = (pr.iloc[1:] - br.iloc[1:]).std() * np.sqrt(252) if len(pr) > 3 else np.nan
    p_dd, b_dd = pw / pw.cummax() - 1, bw / bw.cummax() - 1
    held = stats[stats["port_weight"] > 0]
    top = stats["te_share"].idxmax() if stats["te_share"].notna().any() else None

    # --- hero: cumulative return + drawdown (two stacked subplots, shared x)
    f_cum = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.7, 0.3], vertical_spacing=0.05)
    f_cum.add_trace(go.Scatter(x=bw.index, y=bw - 1, name=BENCH, line=dict(color=BRAND["blue_light"], width=1.6),
                               legendgroup="b", hovertemplate=f"{BENCH} %{{y:+.2%}}<extra></extra>"), 1, 1)
    f_cum.add_trace(go.Scatter(x=pw.index, y=pw - 1, name="Portfolio", line=dict(color=BRAND["amber"], width=2.4),
                               legendgroup="p", fill="tonexty", fillcolor="rgba(251,139,30,0.07)",
                               hovertemplate="Portfolio %{y:+.2%}<extra></extra>"), 1, 1)
    f_cum.add_trace(go.Scatter(x=p_dd.index, y=p_dd, name="Portfolio drawdown", fill="tozeroy", legendgroup="p",
                               line=dict(color=BRAND["error"], width=1), fillcolor="rgba(255,67,61,0.25)",
                               hovertemplate="Port drawdown %{y:.2%}<extra></extra>", showlegend=False), 2, 1)
    f_cum.add_trace(go.Scatter(x=b_dd.index, y=b_dd, name="Benchmark drawdown", legendgroup="b",
                               line=dict(color=BRAND["blue_light"], width=1, dash="dot"),
                               hovertemplate="Bench drawdown %{y:.2%}<extra></extra>", showlegend=False), 2, 1)
    f_cum.add_hline(y=0, line=dict(color=BRAND["text_weak"], width=1, dash="dot"), row=1, col=1)
    if pr.index[0] < pd.Timestamp("2026-10-15"):
        f_cum.add_vrect(x0="2026-07-27", x1="2026-10-15", fillcolor=BRAND["blue"], opacity=0.10, line_width=0,
                        layer="below", row=1, col=1, annotation_text="Europe drawdown",
                        annotation_position="top left", annotation_font=dict(size=10, color=BRAND["blue_light"]))
        f_cum.add_vrect(x0="2026-07-27", x1="2026-10-15", fillcolor=BRAND["blue"], opacity=0.10, line_width=0,
                        layer="below", row=2, col=1)
    f_cum.add_annotation(x=pw.index[-1], y=pw.iloc[-1] - 1, xref="x", yref="y", ax=-46, ay=-30, showarrow=True,
                         arrowcolor=BRAND["amber"], arrowwidth=1,
                         text=f"Active {pct(active)}", font=dict(color=BRAND["amber"], family=MONO, size=11))
    dd_i = p_dd.idxmin()
    if p_dd.min() < -0.001:
        f_cum.add_annotation(x=dd_i, y=p_dd.min(), xref="x2", yref="y2", ax=36, ay=-6, showarrow=True,
                             arrowcolor=BRAND["error"], text=f"Max DD {pct(p_dd.min(), 1)}",
                             font=dict(color=BRAND["error"], family=MONO, size=11))
    f_cum.update_yaxes(tickformat="+.0%", row=1, col=1)
    f_cum.update_yaxes(tickformat=".0%", row=2, col=1, title_text="Drawdown", title_font=dict(size=11))
    f_cum.update_xaxes(showgrid=False, rangeselector=rs_buttons(), row=1, col=1)
    f_cum.update_xaxes(showgrid=False, rangeslider=dict(visible=True, thickness=0.05, bgcolor="#111111",
                                                       bordercolor=BRAND["border"], borderwidth=1), row=2, col=1)
    f_cum.update_layout(hovermode="x unified", margin=dict(t=40, b=8), uirevision=f"cum-{range_key}")

    # --- treemap: share of tracking-error variance (sector > security)
    rs = stats if not sector else stats[stats["GICS_SECTOR_NAME"] == sector]
    rs = rs[rs["te_share"].notna() & (rs["te_share"].abs() > 0.0005)]
    if rs.empty:
        f_risk = empty_fig()
    else:
        secs = rs.groupby("GICS_SECTOR_NAME").agg(v=("te_share", lambda x: x.abs().sum()),
                                                   aw=("active_weight", "sum"), ts=("te_share", "sum"))
        ids = list(secs.index) + [f"{r.GICS_SECTOR_NAME}||{i}" for i, r in rs.iterrows()]
        parents = [""] * len(secs) + list(rs["GICS_SECTOR_NAME"])
        labels = list(secs.index) + list(rs["short"])
        values = list(secs["v"]) + list(rs["te_share"].abs())
        color = [0.0] * len(secs) + list(rs["active_weight"])  # sector frames stay neutral
        cd = ([[s, "", a, t, ""] for s, a, t in zip(secs.index, secs["aw"], secs["ts"])] +
              [[r.NAME, r.asset_class, r.active_weight, r.te_share, r.vol] for r in rs.itertuples()])
        cd = [[c[0], c[1], c[2], c[3], (None if pd.isna(c[4]) or c[4] == "" else c[4])] for c in cd]
        cmax = max(np.nanmax(np.abs(rs["active_weight"])), 0.5)
        f_risk = go.Figure(go.Treemap(
            ids=ids, parents=parents, labels=labels, values=values, branchvalues="total", customdata=cd,
            marker=dict(colors=color, cmid=0, cmin=-cmax, cmax=cmax, line=dict(color="#000", width=1),
                        colorscale=[[0, "#285A9E"], [0.5, "#1A1A1A"], [1, "#A85E14"]],
                        colorbar=dict(title=dict(text="Active wt, pts", side="top"), thickness=8, len=0.6,
                                      outlinewidth=0, tickfont=dict(family=MONO, size=10))),
            texttemplate="<b>%{label}</b><br>%{value:.1%}", textfont=dict(family=MONO, size=12, color="#F2F2F2"),
            textposition="middle center", pathbar=dict(visible=False), tiling=dict(pad=3),
            hovertemplate="<b>%{label}</b><br>%{customdata[0]} %{customdata[1]}<br>|TE share| %{value:.1%} "
                          "(signed %{customdata[3]:+.1%})<br>Active weight %{customdata[2]:+.2f} pts<extra></extra>",
        ))
        f_risk.update_layout(margin=dict(l=0, r=0, t=4, b=0), uirevision=f"risk-{sector}")

    # --- active weight by sector (diverging bars, click to filter)
    sec_agg = stats.groupby("GICS_SECTOR_NAME").agg(aw=("active_weight", "sum"), te=("te_share", "sum"),
                                                     pw=("port_weight", "sum"), bw=("bench_weight", "sum"))
    sec_agg = sec_agg.sort_values("aw")
    op = [1 if (not sector or s == sector) else 0.3 for s in sec_agg.index]
    f_active = go.Figure(go.Bar(
        y=sec_agg.index, x=sec_agg["aw"], orientation="h",
        marker=dict(color=[BRAND["amber"] if v >= 0 else BRAND["blue_light"] for v in sec_agg["aw"]], opacity=op,
                    line=dict(color=BRAND["black"], width=1)),
        text=[f"{v:+.1f}" for v in sec_agg["aw"]], textposition="outside", cliponaxis=False,
        textfont=dict(family=MONO, size=11),
        customdata=sec_agg[["pw", "bw", "te"]].to_numpy(),
        hovertemplate="<b>%{y}</b><br>Active %{x:+.2f} pts (port %{customdata[0]:.1f}% · bench "
                      "%{customdata[1]:.1f}%)<br>%{customdata[2]:.0%} of TE variance<extra></extra>",
    ))
    rng_ = max(abs(sec_agg["aw"]).max() * 1.3, 1)
    f_active.update_xaxes(range=[-rng_, rng_], showgrid=False, zeroline=True, zerolinecolor=BRAND["text_weak"],
                          showticklabels=False)
    f_active.update_yaxes(showgrid=False)
    f_active.add_annotation(x=0.99, y=1.0, xref="paper", yref="paper", text="Overweight →", showarrow=False,
                            xanchor="right", yanchor="bottom", font=dict(size=10, color=BRAND["amber"]))
    f_active.add_annotation(x=0.01, y=1.0, xref="paper", yref="paper", text="← Underweight", showarrow=False,
                            xanchor="left", yanchor="bottom", font=dict(size=10, color=BRAND["blue_light"]))
    top_sec = sec_agg["aw"].abs().idxmax()
    # label sits just under the bar's end so it never covers the bar or its value
    top_aw = sec_agg.loc[top_sec, "aw"]
    f_active.add_annotation(x=top_aw, y=top_sec, text="▲ LARGEST BET", showarrow=False, yshift=-15,
                            xanchor="right" if top_aw > 0 else "left",
                            font=dict(size=9, color=BRAND["amber"]))
    f_active.update_layout(margin=dict(r=40, l=8, t=24), clickmode="event")

    # --- attribution bridge: benchmark -> sector active contributions -> portfolio
    act_c = ((stats["active_weight"] / 100) * stats["period_ret"]).groupby(stats["GICS_SECTOR_NAME"]).sum()
    act_c = act_c.reindex(act_c.abs().sort_values(ascending=False).index)
    other = (p_ret - b_ret) - act_c.sum()
    names = ["Benchmark"] + list(act_c.index) + ["Other / rebalancing", "Portfolio"]
    vals = [b_ret] + list(act_c) + [other, p_ret]
    f_water = go.Figure(go.Waterfall(
        orientation="h", y=names, x=vals, measure=["absolute"] + ["relative"] * (len(act_c) + 1) + ["total"],
        text=[pct(v, 2) for v in vals], textposition="outside", cliponaxis=False,
        textfont=dict(family=MONO, size=11),
        increasing=dict(marker=dict(color=BRAND["success"])), decreasing=dict(marker=dict(color=BRAND["error"])),
        totals=dict(marker=dict(color=BRAND["amber"])),
        connector=dict(line=dict(color=BRAND["text_weak"], width=1, dash="dot")),
        hovertemplate="<b>%{y}</b><br>%{x:+.2%}<extra></extra>",
    ))
    f_water.update_yaxes(autorange="reversed", showgrid=False)
    f_water.update_xaxes(tickformat="+.1%", showgrid=True, zeroline=True, zerolinecolor=BRAND["text_weak"])
    if sector in names:
        i = names.index(sector)
        f_water.add_shape(type="rect", xref="paper", yref="y", x0=0, x1=1, y0=i - 0.5, y1=i + 0.5,
                          line=dict(color=BRAND["amber"], width=2))
    f_water.update_layout(margin=dict(l=8, r=60, t=8), showlegend=False)

    # --- sector × region contribution heatmap (bps)
    heat = (stats.assign(c=stats["contrib"] * 1e4)
            .pivot_table(index="GICS_SECTOR_NAME", columns="region", values="c", aggfunc="sum")
            .reindex(index=sec_agg.index, columns=REGIONS))
    held_mask = (stats.assign(h=stats["port_weight"] > 0)
                 .pivot_table(index="GICS_SECTOR_NAME", columns="region", values="h", aggfunc="any")
                 .reindex(index=sec_agg.index, columns=REGIONS)).fillna(False).astype(bool)
    heat = heat.where(held_mask)
    zmax = max(np.nanmax(np.abs(heat.to_numpy())) if heat.notna().any().any() else 1, 1)
    text = heat.map(lambda v: "" if pd.isna(v) else f"{v:+.0f}")
    f_heat = go.Figure(go.Heatmap(
        z=heat.to_numpy(), x=REGIONS, y=heat.index, zmid=0, zmin=-zmax, zmax=zmax,
        colorscale=[[0, "#C8302B"], [0.5, "#1A1A1A"], [1, "#1E9E78"]],
        text=text.to_numpy(), texttemplate="%{text}", textfont=dict(family=MONO, size=12),
        xgap=2, ygap=2, hoverongaps=False,
        colorbar=dict(title=dict(text="bps", side="top"), thickness=10, outlinewidth=0,
                      tickfont=dict(family=MONO, size=10)),
        hovertemplate="<b>%{y}</b> · %{x}<br>Contribution %{z:+.0f} bps<extra></extra>",
    ))
    if sector in heat.index:
        i = list(heat.index).index(sector)
        f_heat.add_shape(type="rect", xref="paper", yref="y", x0=0, x1=1, y0=i - 0.5, y1=i + 0.5,
                         line=dict(color=BRAND["amber"], width=2))
    f_heat.update_xaxes(showgrid=False, side="top")
    f_heat.update_yaxes(showgrid=False)
    f_heat.update_layout(margin=dict(t=8, l=8, r=8))

    # --- risk / return scatter (held, sector-filtered) with quadrant lines
    sc = held if not sector else held[held["GICS_SECTOR_NAME"] == sector]
    sc = sc[sc["vol"].notna()]
    if sc.empty:
        f_sc = empty_fig()
    else:
        f_sc = go.Figure()
        for ac, color in [("Equity", BRAND["amber"]), ("Fixed Income", BRAND["blue_light"])]:
            g = sc[sc["asset_class"] == ac]
            if g.empty:
                continue
            f_sc.add_trace(go.Scatter(
                x=g["vol"], y=g["period_ret"], mode="markers", name=ac,
                marker=dict(size=np.sqrt(g["port_weight"]) * 11 + 4, color=color, opacity=0.8,
                            line=dict(color=BRAND["black"], width=1)),
                customdata=np.column_stack([g.index, g["port_weight"], g["GICS_SECTOR_NAME"],
                                            g["te_share"].fillna(0)]),
                hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[2]}<br>Vol %{x:.1%} · Return %{y:+.1%}"
                              "<br>Weight %{customdata[1]:.2f}% · %{customdata[3]:.1%} of TE<extra></extra>",
            ))
        mvol = float(sc["vol"].median())
        f_sc.add_vline(x=mvol, line=dict(color=BRAND["text_weak"], width=1, dash="dash"))
        f_sc.add_hline(y=b_ret, line=dict(color=BRAND["text_weak"], width=1, dash="dash"))
        for x_, y_, t_, xa, ya in [(0.99, 0.99, "High vol · beating benchmark", "right", "top"),
                                   (0.01, 0.99, "Low vol · beating benchmark", "left", "top"),
                                   (0.99, 0.01, "High vol · lagging", "right", "bottom"),
                                   (0.01, 0.01, "Low vol · lagging", "left", "bottom")]:
            f_sc.add_annotation(x=x_, y=y_, xref="paper", yref="paper", text=t_, showarrow=False, xanchor=xa,
                                yanchor=ya, font=dict(size=10, color=BRAND["text_weak"]))
        for sec_id, row in sc[sc["port_weight"] >= 5].iterrows():
            f_sc.add_annotation(x=row["vol"], y=row["period_ret"], text=row["short"].split()[0], showarrow=True,
                                arrowcolor=BRAND["amber"], ax=-30, ay=-24,
                                font=dict(color=BRAND["amber"], family=MONO, size=12))
        f_sc.update_xaxes(tickformat=".0%", title_text="Annualised volatility", title_font=dict(size=11))
        f_sc.update_yaxes(tickformat="+.0%", title_text="Window return", title_font=dict(size=11))
        f_sc.update_layout(margin=dict(t=24), uirevision=f"sc-{sector}-{range_key}")

    # --- correlation heatmap of the ten largest positions
    cpool = held if not sector else held[held["GICS_SECTOR_NAME"] == sector]
    cids = list(cpool.sort_values("port_weight", ascending=False).head(10).index)
    if len(cids) < 3:
        f_corr = empty_fig("Need at least 3 positions")
    else:
        cr = RET.iloc[-max(int((RET.index > pr.index[0]).sum()), ROLL):][cids]
        cm = cr.corr()
        labs = [stats.loc[c, "short"] for c in cids]
        f_corr = go.Figure(go.Heatmap(
            z=cm.to_numpy(), x=labs, y=labs, zmin=min(float(cm.to_numpy().min()), 0), zmax=1,
            colorscale=[[0, "#161616"], [1, BRAND["amber"]]], xgap=2, ygap=2,
            texttemplate="%{z:.2f}", textfont=dict(family=MONO, size=10),
            colorbar=dict(title=dict(text="ρ", side="top"), thickness=10, outlinewidth=0,
                          tickfont=dict(family=MONO, size=10)),
            hovertemplate="<b>%{y}</b> vs <b>%{x}</b><br>Correlation %{z:.2f}<extra></extra>",
        ))
        f_corr.update_xaxes(showgrid=False, side="top", tickangle=-40, tickfont=dict(size=10, family=MONO))
        f_corr.update_yaxes(showgrid=False, autorange="reversed", tickfont=dict(size=10, family=MONO))
        f_corr.update_layout(margin=dict(t=8, l=8, r=8))

    # --- rolling vol & TE (same units, single axis)
    roll = ROLLING.loc[ROLLING.index >= pr.index[0]].dropna()
    if roll.empty:
        f_roll = empty_fig()
    else:
        f_roll = go.Figure([
            go.Scatter(x=roll.index, y=roll["bench"], name="Benchmark vol",
                       line=dict(color=BRAND["blue_light"], width=1.6),
                       hovertemplate="Benchmark vol %{y:.1%}<extra></extra>"),
            go.Scatter(x=roll.index, y=roll["port"], name="Portfolio vol", line=dict(color=BRAND["amber"], width=2),
                       fill="tonexty", fillcolor="rgba(251,139,30,0.10)",
                       hovertemplate="Portfolio vol %{y:.1%}<extra></extra>"),
            go.Scatter(x=roll.index, y=roll["te"], name="Tracking error",
                       line=dict(color=BRAND["text"], width=1.6, dash="dot"),
                       hovertemplate="Tracking error %{y:.2%}<extra></extra>"),
        ])
        f_roll.add_hline(y=0.04, line=dict(color=BRAND["error"], width=1, dash="dash"), annotation_text="TE budget 4%",
                         annotation_position="top left", annotation_font=dict(size=10, color=BRAND["error"]))
        f_roll.add_annotation(x=roll.index[-1], y=roll["te"].iloc[-1], text=f"{roll['te'].iloc[-1]:.1%}",
                              showarrow=True, ax=24, ay=-18, font=dict(size=11, family=MONO),
                              arrowcolor=BRAND["text_weak"])
        f_roll.update_yaxes(tickformat=".0%", rangemode="tozero")
        f_roll.update_xaxes(showgrid=False, ticks="outside", ticklen=8, tickcolor="rgba(0,0,0,0)",
                            tickformatstops=[dict(dtickrange=[None, "M1"], value="%d %b"),
                                             dict(dtickrange=["M1", None], value="%b %y")])
        f_roll.update_layout(hovermode="x unified", margin=dict(t=24), uirevision=f"roll-{range_key}")

    # --- grid
    g = held if not sector else held[held["GICS_SECTOR_NAME"] == sector]
    rows = (g.reset_index()
            .assign(period_ret=lambda x: (x["period_ret"] * 100).round(2),
                    contrib_bps=lambda x: (x["contrib"] * 1e4).round(1),
                    te_share=lambda x: (x["te_share"] * 100).round(2),
                    active_weight=lambda x: x["active_weight"].round(3))
            .sort_values("port_weight", ascending=False)
            [["security", "NAME", "asset_class", "GICS_SECTOR_NAME", "COUNTRY_ISO", "CRNCY", "PX_LAST", "CHG_PCT_1D",
              "CUR_MKT_CAP", "port_weight", "bench_weight", "active_weight", "period_ret", "contrib_bps", "te_share",
              "VOLATILITY_30D", "BETA_ADJ_OVERRIDABLE", "YLD_YTM_MID", "DUR_ADJ_MID", "bbg_url"]]
            .astype(object).where(lambda x: x.notna(), None).to_dict("records"))
    grid_sub = f"{len(rows)} holdings" + (f" · {sector}" if sector else "") + f" · {range_key} window"

    pos_neg = lambda v: "dimmed" if pd.isna(v) else up_down(v)  # noqa: E731
    dd_min = p_dd.min()
    act_run = (pw - bw)
    roll_te = ROLLING["te"].dropna().iloc[-120:]
    return (
        pct(p_ret), f"Max drawdown {pct(dd_min, 1)}",
        pct(b_ret), f"{BENCH} · DD {pct(b_dd.min(), 1)}",
        pct(active), "Portfolio − benchmark",
        pct(te, 2, sign=False), "Realised, daily active returns",
        top.split()[0] if top else "—",
        f"{stats.loc[top, 'te_share']:.0%} of TE · {stats.loc[top, 'port_weight']:.1f}% wt" if top else "—",
        pos_neg(p_ret), pos_neg(b_ret), pos_neg(active),
        spark(pw - 1, BRAND["amber"]), spark(bw - 1, BRAND["blue_light"]),
        spark(act_run, up_down(active)), spark(roll_te, BRAND["text"]),
        float(max(stats.loc[top, "te_share"], 0) * 100) if top else 0,
        f_cum, f_risk, f_active, f_heat, f_sc, f_roll, f_water, f_corr, rows, grid_sub,
        sector.upper() if sector else "ALL SECTORS",
    )


# ----------------------------------------------------------------------------- security detail modal
def tile(label, value, sub=None, color=None):
    return dmc.Card(withBorder=True, radius=0, padding="xs", className="bb-card", children=dmc.Stack(gap=0, children=[
        dmc.Text(label, size="xs", c="dimmed", tt="uppercase", fw=600, lts=0.5),
        dmc.Text(value, fz=20, fw=600, ff=MONO, c=color or BRAND["text"]),
        dmc.Text(sub or " ", size="xs", c="dimmed", ff=MONO),
    ]))


def cmd_chip(cmd):
    return dmc.Group(gap=2, wrap="nowrap", className="bb-cmd", children=[
        dmc.Code(cmd, style={"background": "#141414", "color": BRAND["amber"], "fontFamily": MONO}),
        dcc.Clipboard(content=cmd, title="Copy Terminal command",
                      style={"fontSize": 14, "color": BRAND["text_weak"], "cursor": "pointer"}),
    ])


def security_detail(sec, range_key):
    """Return (modal title, modal body) for one security; works for any security in the book."""
    if sec not in SECS:
        return dmc.Text("Security detail"), dmc.Text("Select a security.", c="dimmed")
    range_key = range_key if range_key in RANGES else "YTD"
    h = HOLD.set_index("security").loc[sec]
    start = RANGES[range_key]
    base = PX.index[PX.index <= start].max() if (PX.index <= start).any() else PX.index[0]
    px = PX[sec].dropna()
    ret = RET[sec]
    ma20, ma50 = px.rolling(20).mean(), px.rolling(50).mean()
    dd = px / px.cummax() - 1

    f_px = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.72, 0.28], vertical_spacing=0.05)
    f_px.add_trace(go.Scatter(x=px.index, y=px, name="PX_LAST", line=dict(color=BRAND["amber"], width=2),
                              hovertemplate="PX_LAST %{y:,.2f}<extra></extra>"), 1, 1)
    f_px.add_trace(go.Scatter(x=ma20.index, y=ma20, name="20D MA", line=dict(color=BRAND["blue_light"], width=1.2),
                              hovertemplate="20D MA %{y:,.2f}<extra></extra>"), 1, 1)
    f_px.add_trace(go.Scatter(x=ma50.index, y=ma50, name="50D MA",
                              line=dict(color=BRAND["text_weak"], width=1.2, dash="dash"),
                              hovertemplate="50D MA %{y:,.2f}<extra></extra>"), 1, 1)
    f_px.add_trace(go.Scatter(x=dd.index, y=dd, name="Drawdown", fill="tozeroy", showlegend=False,
                              line=dict(color=BRAND["error"], width=1), fillcolor="rgba(255,67,61,0.25)",
                              hovertemplate="Drawdown %{y:.1%}<extra></extra>"), 2, 1)
    f_px.update_yaxes(tickformat=",.0f", row=1, col=1)
    f_px.update_yaxes(tickformat=".0%", row=2, col=1)
    f_px.update_xaxes(showgrid=False, range=[base, px.index[-1]])
    f_px.update_xaxes(rangeselector=rs_buttons(), row=1, col=1)
    # legend above the range buttons so the two never overlap
    f_px.update_layout(hovermode="x unified", margin=dict(t=64, b=8), uirevision=sec,
                       legend=dict(y=1.13, yanchor="bottom", x=1, xanchor="right"))

    w_ = PX.loc[base:, [sec, BENCH]].dropna()
    reb = w_ / w_.iloc[0] * 100
    f_rel = go.Figure([
        go.Scatter(x=reb.index, y=reb[BENCH], name=BENCH, line=dict(color=BRAND["blue_light"], width=1.6),
                   hovertemplate=f"{BENCH} %{{y:.1f}}<extra></extra>"),
        go.Scatter(x=reb.index, y=reb[sec], name=h["short"], line=dict(color=BRAND["amber"], width=2),
                   fill="tonexty", fillcolor="rgba(251,139,30,0.10)", hovertemplate="Security %{y:.1f}<extra></extra>"),
    ])
    f_rel.add_hline(y=100, line=dict(color=BRAND["text_weak"], width=1, dash="dot"))
    s_ret, b_ret_ = reb[sec].iloc[-1] / 100 - 1, reb[BENCH].iloc[-1] / 100 - 1
    f_rel.add_annotation(x=reb.index[-1], y=reb[sec].iloc[-1], text=f"{pct(s_ret, 1)} vs {pct(b_ret_, 1)}",
                         showarrow=True, ax=-40, ay=-26, arrowcolor=BRAND["amber"],
                         font=dict(color=BRAND["amber"], family=MONO, size=11))
    f_rel.update_xaxes(showgrid=False)
    f_rel.update_yaxes(title_text="Rebased to 100", title_font=dict(size=11))
    f_rel.update_layout(hovermode="x unified", margin=dict(t=24, b=8))

    rw = RET.loc[RET.index > base]
    vol = rw[sec].std() * np.sqrt(252) if len(rw) > 2 else np.nan
    var_b = rw[BENCH].var() if len(rw) > 2 else np.nan
    beta = rw[sec].cov(rw[BENCH]) / var_b if var_b and var_b > 0 else np.nan
    corr_p = rw[sec].corr(PORT_R.loc[rw.index]) if len(rw) > 2 else np.nan
    stats, _, _ = compute(range_key)
    te_sh = stats.loc[sec, "te_share"]
    day = h["CHG_PCT_1D"] / 100
    bond = h["asset_class"] != "Equity"
    sub = f"{h['short']}"
    tiles = [
        tile("PX_LAST", f"{h['PX_LAST']:,.2f}", f"{pct(day)} 1D · {h['CRNCY']}", up_down(day)),
        tile(f"Return · {range_key}", pct(s_ret, 1), f"{pct(s_ret - b_ret_, 1)} vs benchmark", up_down(s_ret - b_ret_)),
        tile("Port / bench wt", f"{h['port_weight']:.2f}%", f"bench {h['bench_weight']:.2f}% · active "
             f"{h['active_weight']:+.2f}"),
        tile("Share of TE", "—" if pd.isna(te_sh) else f"{te_sh:.1%}", "ex-ante variance share"),
        tile("Realised vol", "—" if pd.isna(vol) else f"{vol:.1%}", f"VOLATILITY_30D {h['VOLATILITY_30D']:.1f}"),
        tile("Beta vs benchmark", "—" if pd.isna(beta) else f"{beta:.2f}",
             "—" if pd.isna(h["BETA_ADJ_OVERRIDABLE"]) else f"BETA_ADJ {h['BETA_ADJ_OVERRIDABLE']:.2f}"),
        tile("Max drawdown", pct(dd[dd.index > base].min(), 1) if (dd.index > base).any() else "—",
             f"window {range_key}", BRAND["error"]),
        tile("Corr to portfolio", "—" if pd.isna(corr_p) else f"{corr_p:.2f}", "daily returns"),
    ]
    if bond:
        tiles[3] = tile("YTM / mod dur", f"{h['YLD_YTM_MID']:.2f}% / {h['DUR_ADJ_MID']:.1f}",
                        "YLD_YTM_MID / DUR_ADJ_MID")
    quote = (dmc.Anchor("Open public Bloomberg quote page ↗", href=h["bbg_url"], target="_blank", size="sm",
                        c=BRAND["blue_light"])
             if isinstance(h["bbg_url"], str) else
             dmc.Text("Bonds have no public Bloomberg quote page. Use the Terminal commands.", size="xs", c="dimmed"))
    title = dmc.Group(gap="sm", children=[
        dmc.Text(sec, fw=700, ff=MONO, c=BRAND["amber"]),
        dmc.Text(h["NAME"], fw=600),
        dmc.Badge(h["asset_class"], variant="outline", color="bbamber", radius=0),
        dmc.Badge(h["GICS_SECTOR_NAME"], variant="outline", color="gray", radius=0),
        dmc.Badge(f"{h['COUNTRY_ISO']} · {h['CRNCY']}", variant="outline", color="gray", radius=0),
        dmc.Badge("Not held" if h["port_weight"] == 0 else "Held", variant="light",
                  color="gray" if h["port_weight"] == 0 else "bbamber", radius=0),
    ])
    body = dmc.Stack(gap="md", children=[
        dmc.SimpleGrid(cols={"base": 2, "sm": 4}, spacing="xs", children=tiles),
        dmc.Grid(gutter="md", children=[
            dmc.GridCol(span={"base": 12, "md": 7}, children=card(
                "Price history", dcc.Graph(figure=f_px, config={"displayModeBar": False}, style={"height": 360}),
                "20D / 50D moving averages · drawdown below", fn="GP")),
            dmc.GridCol(span={"base": 12, "md": 5}, children=card(
                "Return vs benchmark", dcc.Graph(figure=f_rel, config={"displayModeBar": False},
                                                 style={"height": 360}), f"Rebased from {base:%d %b %y}", fn="COMP")),
        ]),
        card("Open in Terminal", dmc.Stack(gap="xs", children=[
            dmc.Group(gap="sm", children=[cmd_chip(c) for c in terminal_cmds(sec, h["asset_class"])]),
            quote,
        ]), "Copy a command, paste it into the Terminal command line", fn="DES"),
    ])
    return title, body


@callback(
    Output("sec-modal", "opened"), Output("sec-modal", "title"), Output("sec-body", "children"),
    Input("holdings-grid", "cellClicked"), Input("g-risk", "clickData"), Input("g-scatter", "clickData"),
    Input("g-corr", "clickData"),
    State("f-range", "value"), prevent_initial_call=True,
)
def open_detail(cell, risk_click, sc_click, corr_click, range_key):
    trig = ctx.triggered_id
    sec = None
    if trig == "holdings-grid" and cell:
        if cell.get("colId") in ("bbg_url",):
            return no_update, no_update, no_update
        sec = cell.get("rowId") or (cell.get("data") or {}).get("security")
    elif trig == "g-risk":
        pid = _click_label(risk_click, "id") or ""
        sec = pid.split("||", 1)[1] if "||" in pid else None
    elif trig == "g-scatter" and sc_click and sc_click.get("points"):
        cd = sc_click["points"][0].get("customdata")
        sec = cd[0] if cd else None
    elif trig == "g-corr":
        lab = _click_label(corr_click, "y")
        sec = next((s for s, sh in zip(HOLD["security"], HOLD["short"]) if sh == lab), None)
    if sec not in SECS:
        return no_update, no_update, no_update
    title, body = security_detail(sec, range_key)
    return True, title, body


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 8091)))  # 8050 + app number
