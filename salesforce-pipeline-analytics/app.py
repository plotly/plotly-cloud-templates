"""Pipeline Analytics for Salesforce — a Plotly Dash demo on synthetic data.

Run:  python app.py  →  http://127.0.0.1:8051
"""

import os
from pathlib import Path

import dash_ag_grid as dag
import dash_mantine_components as dmc
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from dash import Dash, Input, Output, State, callback, ctx, dcc, html, no_update
from dash_iconify import DashIconify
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
# Base URL of your Salesforce org (Lightning). Record links are built as
# {SF_INSTANCE_URL}/lightning/r/<Object>/<Id>/view -- the synthetic Ids won't resolve in a real org.
SF_INSTANCE_URL = os.environ.get("SF_INSTANCE_URL", "https://yourcompany.lightning.force.com").rstrip("/")

# ----------------------------------------------------------------------------- brand
BRAND = {
    "blue": "#0176D3",       # SLDS brand
    "blue_dark": "#014486",
    "navy": "#032D60",       # global header
    "bg": "#F3F3F3",
    "border": "#E5E5E5",
    "text": "#181818",
    "text_weak": "#5C5C5C",
    "orange": "#FE9339",
    "grey": "#C9C7C5",
    "success": "#2E844A",
    "error": "#BA0517",
}
FONT = 'Inter, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif'

_AX = dict(zeroline=False, automargin=True, ticks="", tickfont=dict(size=11, color="#706E6B"),
           title=dict(font=dict(size=11, color="#706E6B")))
pio.templates["salesforce"] = go.layout.Template(
    layout=dict(
        font=dict(family=FONT, size=11, color=BRAND["text"]),
        colorway=[BRAND["blue"], BRAND["orange"], "#06A59A", "#9050E9"],
        paper_bgcolor="white",
        plot_bgcolor="white",
        margin=dict(l=4, r=12, t=6, b=4),
        xaxis=dict(showgrid=False, showline=True, linecolor="#C9C9C9", **_AX),
        yaxis=dict(showgrid=True, gridcolor="#EAEAEA", gridwidth=1, showline=False, **_AX),
        hoverlabel=dict(bgcolor="#032D60", bordercolor="#032D60", font=dict(family=FONT, size=11, color="white"),
                        align="left"),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="right", x=1, title=None,
                    font=dict(size=11, color="#444")),
        bargap=0.3,
    )
)
pio.templates.default = "plotly_white+salesforce"


# ----------------------------------------------------------------------------- data
def sf_url(obj: str, rec_id: str) -> str:
    return f"{SF_INSTANCE_URL}/lightning/r/{obj}/{rec_id}/view"


def load_data():
    """Return (opportunities joined to Account/Owner, users, OpportunityHistory).

    Today this reads the synthetic CSVs in ./data. To go live, replace the read_csv calls
    with SOQL -- the column names already match the Salesforce API:

        from simple_salesforce import Salesforce
        sf = Salesforce(username=os.environ["SF_USERNAME"],
                        password=os.environ["SF_PASSWORD"],
                        security_token=os.environ["SF_TOKEN"])
        q = lambda soql: pd.DataFrame(sf.query_all(soql)["records"]).drop(columns="attributes")
        opps = q("SELECT Id, Name, AccountId, OwnerId, StageName, Amount, Probability, CloseDate, "
                 "CreatedDate, Type, LeadSource, ForecastCategoryName, IsClosed, IsWon FROM Opportunity")
        accounts = q("SELECT Id, Name, Industry, BillingCountry, Region__c FROM Account")
        users = q("SELECT Id, Name, Region__c, Quota__c FROM User WHERE IsActive = true")
        hist = q("SELECT Id, OpportunityId, StageName, Amount, CloseDate, CreatedDate, Probability, "
                 "ForecastCategory FROM OpportunityHistory")
    """
    opps = pd.read_csv(DATA_DIR / "opportunities.csv", parse_dates=["CloseDate"])
    accounts = pd.read_csv(DATA_DIR / "accounts.csv")
    users = pd.read_csv(DATA_DIR / "users.csv")
    hist = pd.read_csv(DATA_DIR / "opportunity_history.csv", parse_dates=["CloseDate"])
    hist["CreatedDate"] = pd.to_datetime(hist["CreatedDate"], utc=True).dt.tz_localize(None)
    opps["Created"] = pd.to_datetime(opps["CreatedDate"], utc=True).dt.tz_localize(None).dt.normalize()

    df = opps.merge(
        accounts[["Id", "Name", "Industry", "Region__c"]].rename(
            columns={"Id": "AccountId", "Name": "AccountName", "Region__c": "Region"}),
        on="AccountId",
    ).merge(
        users[["Id", "Name"]].rename(columns={"Id": "OwnerId", "Name": "OwnerName"}),
        on="OwnerId",
    )
    df["Quarter"] = df["CloseDate"].dt.to_period("Q")
    df["Month"] = df["CloseDate"].dt.to_period("M").dt.to_timestamp()

    # derived from OpportunityHistory: how far the close date has slipped since creation
    first = hist.sort_values("CreatedDate").groupby("OpportunityId").agg(
        FirstClose=("CloseDate", "first"), Closes=("CloseDate", "nunique"))
    df = df.merge(first, left_on="Id", right_index=True, how="left")
    df["SlipDays"] = (df["CloseDate"] - df["FirstClose"]).dt.days.clip(lower=0).fillna(0).astype(int)
    df["PushCount"] = (df["Closes"] - 1).clip(lower=0).fillna(0).astype(int)
    df["Weighted"] = df["Amount"] * df["Probability"] / 100
    df["DaysToClose"] = (df["CloseDate"] - TODAY).dt.days
    df["AgeDays"] = (TODAY - df["Created"]).dt.days.clip(lower=0)
    df["OppUrl"] = [sf_url("Opportunity", i) for i in df["Id"]]
    df["AccountUrl"] = [sf_url("Account", i) for i in df["AccountId"]]
    df["OwnerUrl"] = [sf_url("User", i) for i in df["OwnerId"]]
    return df, users, hist


DF, USERS, HIST = load_data()
STAGE_ORDER = ["Prospecting", "Qualification", "Needs Analysis", "Value Proposition",
               "Id. Decision Makers", "Perception Analysis", "Proposal/Price Quote", "Negotiation/Review"]
STAGE_SHORT = ["Prospect", "Qualify", "Needs<br>analysis", "Value<br>prop", "Decision<br>makers",
               "Perception", "Proposal", "Negotiate", "Closed<br>won"]
QUARTERS = [q for q in sorted(DF["Quarter"].unique()) if q.start_time <= TODAY]
CURRENT_Q = TODAY.to_period("Q")
MAX_OPEN_AMT = float(DF.loc[~DF["IsClosed"], "Amount"].max())
OPP_BY_ID = DF.set_index("Id")

# pill colours: value -> (background, text)
STAGE_COLORS = {
    **{s: ("#E4EAF2", "#2B4A73") for s in STAGE_ORDER[:3]},
    **{s: ("#D8E6FE", "#014486") for s in STAGE_ORDER[3:6]},
    **{s: ("#BFD7F7", "#032D60") for s in STAGE_ORDER[6:]},
    "Closed Won": ("#CDEFC4", "#1B5E20"), "Closed Lost": ("#FEDED8", "#8E030F"),
}
FORECAST_COLORS = {"Commit": ("#CDEFC4", "#1B5E20"), "Best Case": ("#D8E6FE", "#014486"),
                   "Pipeline": ("#ECEBEA", "#444444"), "Omitted": ("#FEDED8", "#8E030F"),
                   "Closed": ("#CDEFC4", "#1B5E20")}


def q_label(q: pd.Period) -> str:
    return f"FY{q.year} Q{q.quarter}"


def money(v: float) -> str:
    if abs(v) >= 1e6:
        return f"${v / 1e6:,.1f}M"
    if abs(v) >= 1e3:
        return f"${v / 1e3:,.0f}K"
    return f"${v:,.0f}"


def fdate(ts) -> str:
    return pd.Timestamp(ts).strftime("%b %d, %Y")


# ----------------------------------------------------------------------------- UI pieces
def info(text):
    return dmc.Tooltip(
        label=text, multiline=True, w=280, withArrow=True, position="bottom", radius=0,
        children=DashIconify(icon="tabler:help-circle", width=13, color="#939393",
                             style={"cursor": "help", "flexShrink": 0, "marginLeft": 4}),
    )


def card(title, children, subtitle=None, tip=None, icon="tabler:chart-bar"):
    """SLDS card: icon + bold title + 'View report' link in the header, hint text in the footer."""
    return html.Div(className="slds-card", children=[
        html.Div(className="slds-card__header", children=[
            html.Span(DashIconify(icon=icon, width=14), className="slds-card__icon"),
            html.Span(title, className="slds-card__title"),
            info(tip) if tip else None,
            html.Span("View report", className="slds-card__link"),
        ]),
        html.Div(children, className="slds-card__body"),
        html.Div(subtitle, className="slds-card__footer") if subtitle else None,
    ])


def kpi(id_, label, icon, tip):
    """Highlights-panel item: label over value, with a small trend underneath."""
    return html.Div(className="slds-highlight", children=[
        html.Span(DashIconify(icon=icon, width=15), className="slds-highlight__icon"),
        html.Div(className="slds-highlight__main", children=[
            html.Div(className="slds-highlight__label", children=[label, info(tip)]),
            html.Div(id=f"{id_}-value", className="slds-highlight__value"),
            html.Div(id=f"{id_}-delta", className="slds-highlight__delta"),
        ]),
    ])


def graph(id_, height=300):
    return dcc.Loading(
        type="circle", color=BRAND["blue"],
        children=dcc.Graph(id=id_, config={"displayModeBar": False}, style={"height": height}),
    )


def code(snippet, lang="python"):
    return dmc.CodeHighlight(code=snippet.strip(), language=lang, withCopyButton=True, mt="xs")


def section(value, icon, title, *body):
    return dmc.AccordionItem(value=value, children=[
        dmc.AccordionControl(title, icon=DashIconify(icon=icon, width=18, color=BRAND["blue"])),
        dmc.AccordionPanel(list(body)),
    ])


P = lambda text: dmc.Text(text, size="sm", mb=6)  # noqa: E731

CONNECT_DRAWER = dmc.Drawer(
    id="connect-drawer",
    position="right",
    size=560,
    padding="lg",
    title=dmc.Group(gap="xs", children=[
        html.Img(src="/assets/salesforce-logo.svg", alt="Salesforce", height=26),
        dmc.Text("Connect Dash to Salesforce", fw=700, size="lg"),
    ]),
    children=[
        dmc.Text(
            "This demo reads synthetic CSVs whose columns use real Salesforce API field names "
            "(Opportunity, Account, User). Swap load_data() in app.py for any option below and "
            "the rest of the app works unchanged.",
            size="sm", c="dimmed", mb="md",
        ),
        dmc.Accordion(
            multiple=True, value=["prereq", "sdk"], variant="separated", radius="md",
            children=[
                section("prereq", "tabler:list-check", "1 · What you need",
                    dmc.List(size="sm", spacing=4, children=[
                        dmc.ListItem("A Salesforce org with API access (Enterprise, Unlimited, Performance or Developer edition)."),
                        dmc.ListItem("An integration user with the 'API Enabled' permission and read access to the objects you need."),
                        dmc.ListItem("A Connected App or External Client App (Setup → App Manager) for OAuth. It gives you a Consumer Key and Secret."),
                        dmc.ListItem("Your My Domain login URL, e.g. https://yourcompany.my.salesforce.com."),
                    ]),
                ),
                section("sdk", "tabler:brand-python", "2 · Python SDK (simple-salesforce)",
                    P("The quickest route: pip install simple-salesforce. Query with SOQL and load straight into pandas."),
                    code('''
import os
import pandas as pd
from simple_salesforce import Salesforce

# Option A: username + password + security token
sf = Salesforce(
    username=os.environ["SF_USERNAME"],
    password=os.environ["SF_PASSWORD"],
    security_token=os.environ["SF_TOKEN"],
    domain="login",            # "test" for sandboxes
)

# Option B: OAuth 2.0 JWT bearer flow (recommended for servers)
sf = Salesforce(
    username=os.environ["SF_USERNAME"],
    consumer_key=os.environ["SF_CONSUMER_KEY"],
    privatekey_file="server.key",
)

soql = """
SELECT Id, Name, AccountId, OwnerId, StageName, Amount,
       Probability, CloseDate, Type, LeadSource,
       ForecastCategoryName, IsClosed, IsWon
FROM Opportunity
WHERE CloseDate >= LAST_N_QUARTERS:8
"""
records = sf.query_all(soql)["records"]
opps = pd.DataFrame(records).drop(columns="attributes")
'''),
                ),
                section("rest", "tabler:api", "3 · REST & Bulk API 2.0",
                    P("No SDK needed. Use the REST query endpoint for small pulls. Use Bulk API 2.0 for large extracts (millions of rows)."),
                    code('''
import os, requests, pandas as pd

INSTANCE = os.environ["SF_INSTANCE_URL"]   # https://yourco.my.salesforce.com
TOKEN = os.environ["SF_ACCESS_TOKEN"]      # from your OAuth flow
API = f"{INSTANCE}/services/data/v62.0"
H = {"Authorization": f"Bearer {TOKEN}"}

# REST query (follows pagination)
url, rows = f"{API}/query", []
params = {"q": "SELECT Id, StageName, Amount, CloseDate FROM Opportunity"}
while url:
    r = requests.get(url, headers=H, params=params).json()
    rows += r["records"]
    url = INSTANCE + r["nextRecordsUrl"] if not r["done"] else None
    params = None
opps = pd.DataFrame(rows).drop(columns="attributes")

# Bulk API 2.0: POST {API}/jobs/query  →  poll state  →  GET .../results (CSV)
'''),
                ),
                section("warehouse", "tabler:database", "4 · Via a data warehouse",
                    P("Many teams already replicate Salesforce into a warehouse. Dash Enterprise connects to these natively:"),
                    dmc.List(size="sm", spacing=4, mb="xs", children=[
                        dmc.ListItem("Salesforce Data Cloud zero-copy sharing to Snowflake, Databricks or BigQuery."),
                        dmc.ListItem("ELT tools such as Fivetran, Airbyte or Stitch, with a Salesforce source."),
                        dmc.ListItem("CRM Analytics / Tableau exports, or scheduled Bulk API jobs."),
                    ]),
                    code('''
import snowflake.connector, pandas as pd
conn = snowflake.connector.connect(**snowflake_creds)
opps = pd.read_sql("SELECT * FROM SALESFORCE.OPPORTUNITY", conn)
'''),
                ),
                section("secrets", "tabler:key", "5 · Credentials & security",
                    dmc.List(size="sm", spacing=4, children=[
                        dmc.ListItem("Never hard-code credentials. Read them from environment variables."),
                        dmc.ListItem("On Dash Enterprise or Plotly Cloud, store them as app secrets / environment variables."),
                        dmc.ListItem("Prefer the OAuth JWT bearer flow with a certificate over password + token."),
                        dmc.ListItem("Use a least-privilege integration user. Restrict the Connected App by IP and scopes (api, refresh_token)."),
                        dmc.ListItem("Cache query results (e.g. flask-caching) to stay within API daily limits."),
                    ]),
                    code('''
# .env  (local only — add to .gitignore)
SF_USERNAME=integration@yourco.com
SF_CONSUMER_KEY=3MVG9...
SF_INSTANCE_URL=https://yourco.my.salesforce.com
''', lang="bash"),
                ),
                section("embed", "tabler:layout-board-split", "6 · Embed back into Salesforce",
                    P("Users can stay inside Salesforce:"),
                    dmc.List(size="sm", spacing=4, children=[
                        dmc.ListItem("Dash Enterprise Embedded: render the app natively inside a Lightning page or Visualforce."),
                        dmc.ListItem("Canvas app: Salesforce passes a signed request with user context to Dash."),
                        dmc.ListItem("Simple iframe: add the Dash URL to a Lightning App Builder page (allow-list it under CSP Trusted Sites)."),
                    ]),
                ),
                section("docs", "tabler:book", "7 · Docs & references",
                    dmc.Stack(gap=4, children=[
                        dmc.Anchor(t, href=h, target="_blank", size="sm") for t, h in [
                            ("simple-salesforce (PyPI / GitHub)", "https://github.com/simple-salesforce/simple-salesforce"),
                            ("Salesforce REST API Developer Guide", "https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/"),
                            ("Bulk API 2.0 Developer Guide", "https://developer.salesforce.com/docs/atlas.en-us.api_asynch.meta/api_asynch/"),
                            ("OAuth 2.0 JWT Bearer Flow", "https://help.salesforce.com/s/articleView?id=sf.remoteaccess_oauth_jwt_flow.htm"),
                            ("SOQL Reference", "https://developer.salesforce.com/docs/atlas.en-us.soql_sosl.meta/soql_sosl/"),
                            ("Dash Enterprise", "https://plotly.com/dash/"),
                        ]
                    ]),
                ),
            ],
        ),
    ],
)

_src = header_buttons("salesforce-pipeline-analytics", className="sf-btn sf-btn-neutral")[0]  # View source (GitHub)
_why = header_buttons("salesforce-pipeline-analytics", className="sf-btn sf-btn-brand")[1]
_NAV_TABS = ["Pipeline", "Forecasts", "Opportunities", "Accounts", "Reports", "Dashboards"]
HEADER = html.Div(className="sf-shell", children=[
    html.Div(className="sf-global", children=[
        html.Img(src="/assets/salesforce-logo.svg", alt="Salesforce", height=30),
        html.Div(className="sf-gsearch", children=[
            DashIconify(icon="tabler:search", width=14), html.Span("Search Opportunities and more..."),
        ]),
        html.Div(className="sf-gutil", children=[
            html.Span("Synthetic data", className="sf-synth"),
            *[html.Span(DashIconify(icon=i, width=16), className="sf-gutil-icon")
              for i in ["tabler:star", "tabler:plus", "tabler:help-circle", "tabler:settings", "tabler:bell"]],
            html.Span("PA", className="sf-avatar"),
        ]),
    ]),
    html.Div(className="sf-nav", children=[
        html.Span([DashIconify(icon="tabler:grid-dots", width=16)], className="sf-nav-launcher"),
        html.Span("Sales", className="sf-nav-app"),
        *[html.Span(t, className="sf-nav-tab" + (" is-active" if i == 0 else "")) for i, t in enumerate(_NAV_TABS)],
    ]),
    html.Div(className="sf-page-header", children=[
        html.Div(className="sf-ph-left", children=[
            html.Span(DashIconify(icon="tabler:chart-line", width=22), className="sf-icon-tile"),
            html.Div([
                html.Div("Analytics", className="sf-eyebrow"),
                html.H1("Pipeline Analytics", className="sf-title"),
                html.Div(f"Sales Cloud · powered by Plotly Dash · as of {TODAY:%b %d, %Y}", className="sf-meta"),
            ]),
        ]),
        html.Div(className="sf-ph-actions", children=[
            html.Button([DashIconify(icon="tabler:plug-connected", width=14), "Connect to Salesforce"],
                        id="open-drawer", n_clicks=0, className="sf-btn sf-btn-neutral"),
            _src,
            _why,
        ]),
    ]),
])


def opts(values):
    return [{"value": str(v), "label": str(v)} for v in values]


FILTERS = html.Div(className="slds-card", children=[
    html.Div(className="slds-card__header", children=[
        html.Span(DashIconify(icon="tabler:filter", width=14), className="slds-card__icon"),
        html.Span("Filters", className="slds-card__title"),
        html.Span("Applies to all charts", className="slds-card__link"),
    ]),
    html.Div(className="slds-card__body", children=dmc.Stack(gap=8, children=[
        dmc.Select(id="f-quarter", label="Fiscal quarter", value=str(CURRENT_Q), allowDeselect=False, size="xs",
                   data=[{"value": str(q), "label": q_label(q)} for q in reversed(QUARTERS)],
                   leftSection=DashIconify(icon="tabler:calendar", width=14)),
        dmc.MultiSelect(id="f-region", label="Region", placeholder="All regions", clearable=True, size="xs",
                        data=opts(sorted(DF["Region"].unique()))),
        dmc.MultiSelect(id="f-owner", label="Opportunity owner", placeholder="All reps", clearable=True, size="xs",
                        searchable=True, data=opts(sorted(DF["OwnerName"].unique()))),
        dmc.MultiSelect(id="f-type", label="Type", placeholder="All types", clearable=True, size="xs",
                        data=opts(sorted(DF["Type"].unique()))),
    ])),
])

# ----------------------------------------------------------------------------- grid
GRID_OPTIONS = {
    "pagination": True, "paginationPageSize": 10, "animateRows": True, "rowHeight": 32, "headerHeight": 32, "groupHeaderHeight": 28,
    "tooltipShowDelay": 300, "suppressCellFocus": True,
    "rowSelection": {"mode": "singleRow", "checkboxes": False, "enableClickSelection": True},
    "paginationPageSizeSelector": [10, 25, 50],
}
_pill = lambda colors: {"colors": {k: list(v) for k, v in colors.items()}}  # noqa: E731

COLUMN_DEFS = [
    {"headerName": "Opportunity", "children": [
        {"field": "OppUrl", "headerName": "", "width": 52, "pinned": "left", "sortable": False, "filter": False,
         "resizable": False, "cellRenderer": "SfLink", "headerTooltip": "Open the Opportunity in Salesforce",
         "cellStyle": {"display": "flex", "alignItems": "center", "justifyContent": "center"}},
        {"field": "Name", "headerName": "Name", "pinned": "left", "width": 300, "tooltipField": "Name",
         "cellStyle": {"fontWeight": 600, "color": BRAND["blue_dark"]},
         "headerTooltip": "Opportunity.Name · click a row for the full record"},
        {"field": "AccountName", "headerName": "Account", "width": 190, "cellRenderer": "UrlLink",
         "cellRendererParams": {"urlField": "AccountUrl"}, "headerTooltip": "Opportunity.AccountId → Account.Name"},
        {"field": "OwnerName", "headerName": "Owner", "width": 150, "columnGroupShow": "open",
         "cellRenderer": "UrlLink", "cellRendererParams": {"urlField": "OwnerUrl"},
         "headerTooltip": "Opportunity.OwnerId → User.Name"},
    ]},
    {"headerName": "Deal", "children": [
        {"field": "StageName", "headerName": "Stage", "width": 170, "cellRenderer": "Pill",
         "cellRendererParams": _pill(STAGE_COLORS), "headerTooltip": "Opportunity.StageName"},
        {"field": "Amount", "type": "rightAligned", "width": 130, "filter": "agNumberColumnFilter",
         "valueFormatter": {"function": "d3.format('$,.0f')(params.value)"},
         "cellStyle": {"function": f"cellBar(params, {MAX_OPEN_AMT:.0f}, '1,118,211')"},
         "headerTooltip": "Opportunity.Amount · in-cell bar scaled to the largest open deal"},
        {"field": "Probability", "headerName": "Prob.", "type": "rightAligned", "width": 100,
         "columnGroupShow": "open", "filter": "agNumberColumnFilter",
         "valueFormatter": {"function": "params.value + '%'"},
         "cellStyle": {"function": "cellBar(params, 100, '46,132,74')"},
         "headerTooltip": "Opportunity.Probability"},
        {"field": "Weighted", "headerName": "Weighted", "type": "rightAligned", "width": 120,
         "columnGroupShow": "open", "filter": "agNumberColumnFilter",
         "valueFormatter": {"function": "d3.format('$,.0f')(params.value)"},
         "headerTooltip": "Amount x Probability"},
    ]},
    {"headerName": "Timing", "children": [
        {"field": "CloseDate", "headerName": "Close date", "width": 120, "headerTooltip": "Opportunity.CloseDate"},
        {"field": "DaysToClose", "headerName": "To close", "type": "rightAligned", "width": 100,
         "filter": "agNumberColumnFilter", "valueFormatter": {"function": "params.value + 'd'"},
         "cellStyle": {"styleConditions": [
             {"condition": "params.value <= 14", "style": {"color": BRAND["error"], "fontWeight": 700}},
             {"condition": "params.value <= 45", "style": {"color": "#8A4B00", "fontWeight": 600}}]},
         "headerTooltip": "Days from today to CloseDate"},
        {"field": "AgeDays", "headerName": "Age", "type": "rightAligned", "width": 90, "columnGroupShow": "open",
         "filter": "agNumberColumnFilter", "valueFormatter": {"function": "params.value + 'd'"},
         "cellStyle": {"styleConditions": [{"condition": "params.value > 180", "style": {"color": "#8A4B00", "fontWeight": 600}}]},
         "headerTooltip": "Days since Opportunity.CreatedDate"},
        {"field": "SlipDays", "headerName": "Slipped", "width": 130, "filter": "agNumberColumnFilter",
         "cellRenderer": "SlipPill",
         "headerTooltip": "Days the CloseDate has been pushed out since creation (from OpportunityHistory)"},
    ]},
    {"headerName": "Forecast", "children": [
        {"field": "ForecastCategoryName", "headerName": "Category", "width": 130, "cellRenderer": "Pill",
         "cellRendererParams": _pill(FORECAST_COLORS), "headerTooltip": "Opportunity.ForecastCategoryName"},
        {"field": "LeadSource", "headerName": "Lead source", "width": 160, "columnGroupShow": "open",
         "headerTooltip": "Opportunity.LeadSource"},
    ]},
]

GRID = dag.AgGrid(
    id="opps-grid",
    className="ag-theme-alpine sf-grid",
    columnDefs=split_pinned(COLUMN_DEFS),
    defaultColDef={"sortable": True, "filter": True, "resizable": True},
    dashGridOptions=GRID_OPTIONS,
    getRowId="params.data.Id",
    csvExportParams={"fileName": "open_opportunities.csv"},
    style={"height": 440},
)

GRID_CARD = html.Div(className="slds-card", children=[
    html.Div(className="slds-card__header", children=[
        html.Span(DashIconify(icon="tabler:table", width=14), className="slds-card__icon"),
        html.Span("Open opportunities", className="slds-card__title"),
        info("Open Opportunity records (IsClosed = false). Click a row to open the record detail; use the arrow "
             "icon to jump to it in Salesforce. Expand the group headers (click the chevron) for more columns."),
        html.Div(className="slds-card__tools", children=[
            dmc.TextInput(id="grid-search", placeholder="Search this list...", size="xs", w=190,
                          leftSection=DashIconify(icon="tabler:search", width=13)),
            dmc.Button("Export CSV", id="grid-export", size="compact-xs", variant="default", radius=0,
                       leftSection=DashIconify(icon="tabler:download", width=13)),
        ]),
    ]),
    html.Div(className="slds-card__body slds-card__body--flush", children=[
        html.Div(className="sf-filterbar", children=[
            html.Div(id="xf-chips"),
            dmc.Button("Clear filters", id="xf-clear", size="compact-xs", variant="subtle", radius=0,
                       leftSection=DashIconify(icon="tabler:filter-off", width=13)),
        ]),
        GRID,
    ]),
    html.Div(id="grid-sub", className="slds-card__footer"),
])

OPP_MODAL = dmc.Modal(
    id="opp-modal", size="xl", centered=True, opened=False, padding="lg",
    title=dmc.Group(gap="xs", children=[
        DashIconify(icon="tabler:briefcase", width=20, color=BRAND["blue"]),
        dmc.Text("Opportunity record", fw=700)]),
    children=dcc.Loading(type="dot", color=BRAND["blue"], children=html.Div(id="opp-modal-body")),
)

THEME = {
    "primaryColor": "sfblue",
    "primaryShade": 6,
    "fontFamily": FONT,
    "headings": {"fontFamily": FONT},
    "defaultRadius": "xs",
    "colors": {
        "sfblue": ["#EEF4FF", "#D8E6FE", "#AACBFF", "#78B0FD", "#57A3FD", "#1B96FF",
                   "#0176D3", "#0B5CAB", "#014486", "#032D60"],
    },
}

app = Dash(__name__, title="Pipeline Analytics · Salesforce", external_stylesheets=[
    "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap"])
server = app.server

app.layout = dmc.MantineProvider(theme=THEME, forceColorScheme="light", children=[
    HEADER,
    CONNECT_DRAWER,
    OPP_MODAL,
    dcc.Store(id="xf", data={}),
    html.Div(className="sf-body", children=[
        html.Div(className="sf-main", children=[
            card("Bookings vs quota", graph("g-bookings", 330),
                 "Cumulative closed-won per quarter vs. a linear quota ramp",
                 "Daily cumulative closed-won Amount, resetting each fiscal quarter, against the pro-rata sum of "
                 "User.Quota__c. The dashed forecast adds probability-weighted open pipeline for the current quarter. "
                 "Use the range buttons to zoom.", icon="tabler:chart-area-line"),
            html.Div(className="sf-two", children=[
                card("Pipeline funnel", graph("g-stage", 370), "Click a stage to filter the list below",
                     "Open pipeline Amount by StageName. Percentages between stages are historical stage-to-stage "
                     "conversion, computed from OpportunityHistory for the opportunities in scope.",
                     icon="tabler:filter-dollar"),
                card("Win rate by rep", graph("g-rep", 370), "Trailing 4 quarters. Click a rep to filter the list below",
                     "Closed-won ÷ closed deals per Opportunity.OwnerId over the four quarters ending at the selected "
                     "quarter. Dot size = number of closed deals. Reps with fewer than 3 closed deals are hidden.",
                     icon="tabler:target-arrow"),
            ]),
            card("Lead source: open vs won", graph("g-source", 290), "Click a source to filter the list below",
                 "Open pipeline Amount vs closed-won Amount (trailing 4 quarters) by Opportunity.LeadSource.",
                 icon="tabler:speakerphone"),
            GRID_CARD,
        ]),
        html.Div(className="sf-side", children=[
            html.Div(className="slds-card", children=[
                html.Div(className="slds-card__header", children=[
                    html.Span(DashIconify(icon="tabler:layout-list", width=14), className="slds-card__icon"),
                    html.Span("Pipeline highlights", className="slds-card__title"),
                ]),
                html.Div(className="slds-highlights", children=[
                    kpi("k-att", "Quota attainment", "tabler:gauge",
                        "Closed-won Amount in the selected quarter ÷ the sum of User.Quota__c for the reps in scope."),
                    kpi("k-won", "Closed won", "tabler:trophy",
                        "Sum of Opportunity.Amount where IsWon = true and CloseDate falls in the selected quarter."),
                    kpi("k-pipe", "Open pipeline", "tabler:filter-dollar",
                        "Sum of Amount for all open opportunities (IsClosed = false)."),
                    kpi("k-wr", "Win rate", "tabler:target-arrow",
                        "Closed-won ÷ all closed opportunities with CloseDate in the selected quarter."),
                    kpi("k-avg", "Avg deal size", "tabler:receipt",
                        "Average Amount of closed-won opportunities in the selected quarter."),
                ]),
            ]),
            FILTERS,
        ]),
    ]),
    html.Div("Synthetic demo data · not affiliated with or endorsed by Salesforce, Inc.", className="sf-footer"),
])
add_why_plotly(app, "salesforce-pipeline-analytics", floating=False)


# ----------------------------------------------------------------------------- helpers
GREEN, RED = BRAND["success"], BRAND["error"]
BLUE_FADE = "rgba(1,118,211,0.28)"
BLUE_AREA = "rgba(1,118,211,0.10)"


def empty_fig(msg="No data for this selection"):
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(color=BRAND["text_weak"]))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def spark(x, y, ref=None, zero=True):
    """Tiny trend line for a KPI tile (no axes, last point highlighted)."""
    y = [None if (v is None or pd.isna(v)) else v for v in y]
    if sum(v is not None for v in y) < 2:
        return empty_fig("")
    fig = go.Figure()
    if ref is not None:
        fig.add_trace(go.Scatter(x=x, y=ref, mode="lines", line=dict(color=BRAND["grey"], width=1.5, dash="dot"),
                                 hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=x, y=y, mode="lines", line=dict(color=BRAND["blue"], width=2, shape="spline"),
                             fill="tozeroy", fillcolor=BLUE_AREA, hoverinfo="skip"))
    last = max(i for i, v in enumerate(y) if v is not None)
    fig.add_trace(go.Scatter(x=[x[last]], y=[y[last]], mode="markers", hoverinfo="skip",
                             marker=dict(color=BRAND["blue"], size=7, line=dict(color="white", width=1.5))))
    vals = [v for v in y if v is not None]
    fig.update_layout(margin=dict(l=2, r=6, t=4, b=2), showlegend=False, paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)")
    fig.update_xaxes(visible=False)
    lo, hi = min(vals), max(vals)
    rng_ = [min(0, lo), hi * 1.15 or 1] if zero else [lo - 0.8 * ((hi - lo) or abs(hi) * 0.1 or 1), hi + 0.15 * ((hi - lo) or 1)]
    fig.update_yaxes(visible=False, range=rng_)
    return fig


def delta_text(cur, prev, fmt, pts=False):
    if prev in (0, None) or pd.isna(prev) or pd.isna(cur):
        return dmc.Text("No prior-quarter data", size="xs", c="dimmed")
    diff = (cur - prev) if pts else (cur - prev) / abs(prev)
    up = diff >= 0
    label = f"{diff * 100:+.1f} pts" if pts else f"{diff:+.0%}"
    return dmc.Group(gap=4, children=[
        DashIconify(icon="tabler:arrow-up-right" if up else "tabler:arrow-down-right", width=14,
                    color=GREEN if up else RED),
        dmc.Text(label, size="xs", fw=600, c=GREEN if up else RED),
        dmc.Text(f"vs prior quarter ({fmt(prev)})", size="xs", c="dimmed"),
    ])


def apply_filters(regions, owners, types):
    d = DF
    reps = USERS
    if regions:
        d = d[d["Region"].isin(regions)]
        reps = reps[reps["Region__c"].isin(regions)]
    if owners:
        d = d[d["OwnerName"].isin(owners)]
        reps = reps[reps["Name"].isin(owners)]
    if types:
        d = d[d["Type"].isin(types)]
    return d, reps


def quarter_cum(won_daily, q, quota):
    """Daily cumulative closed-won (up to TODAY) and linear quota ramp for fiscal quarter q."""
    start, end = q.start_time.normalize(), q.end_time.normalize()
    full = pd.date_range(start, end)
    days = full[full <= TODAY]
    cum = won_daily.reindex(days, fill_value=0).cumsum()
    ramp = pd.Series(quota * (pd.Series(range(1, len(full) + 1), index=full) / len(full)))
    return cum, ramp


def toggle_xf(xf, trig, click):
    """Cross-filter state: clicking a chart element sets/clears {stage|rep|source}."""
    xf = dict(xf or {})
    if trig == "xf-clear":
        return {}
    key = {"g-stage": "stage", "g-rep": "rep", "g-source": "source"}.get(trig)
    try:
        val = click["points"][0]["y"]
    except (TypeError, KeyError, IndexError):
        return xf
    xf[key] = None if xf.get(key) == val else val
    return {k: v for k, v in xf.items() if v}


# ----------------------------------------------------------------------------- callbacks
@callback(Output("connect-drawer", "opened"), Input("open-drawer", "n_clicks"),
          State("connect-drawer", "opened"), prevent_initial_call=True)
def toggle_drawer(_, opened):
    return not opened


@callback(Output("xf", "data"),
          Input("g-stage", "clickData"), Input("g-rep", "clickData"), Input("g-source", "clickData"),
          Input("xf-clear", "n_clicks"), State("xf", "data"), prevent_initial_call=True)
def set_xf(c_stage, c_rep, c_src, _clear, xf):
    trig = ctx.triggered_id
    click = {"g-stage": c_stage, "g-rep": c_rep, "g-source": c_src}.get(trig)
    return toggle_xf(xf, trig, click)


@callback(Output("xf-chips", "children"), Input("xf", "data"))
def show_chips(xf):
    labels = {"stage": "Stage", "rep": "Rep", "source": "Lead source"}
    chips = [dmc.Badge(f"{labels[k]}: {v}", variant="light", size="lg", radius="sm",
                       leftSection=DashIconify(icon="tabler:filter", width=12))
             for k, v in (xf or {}).items() if k in labels]
    return dmc.Group(gap=6, children=chips) if chips else dmc.Text(
        "Click a stage, rep or lead source in the charts to filter this table.", size="xs", c="dimmed")


@callback(
    Output("k-att-value", "children"), Output("k-att-delta", "children"),
    Output("k-won-value", "children"), Output("k-won-delta", "children"),
    Output("k-pipe-value", "children"), Output("k-pipe-delta", "children"),
    Output("k-wr-value", "children"), Output("k-wr-delta", "children"),
    Output("k-avg-value", "children"), Output("k-avg-delta", "children"),
    Output("g-bookings", "figure"), Output("g-stage", "figure"),
    Output("g-rep", "figure"), Output("g-source", "figure"),
    Input("f-quarter", "value"), Input("f-region", "value"),
    Input("f-owner", "value"), Input("f-type", "value"), Input("xf", "data"),
)
def update(quarter, regions, owners, types, xf):
    xf = xf or {}
    q = pd.Period(quarter, freq="Q")
    d, reps = apply_filters(regions, owners, types)
    open_ = d[~d["IsClosed"]]
    closed = d[d["IsClosed"]]
    quota = float(reps["Quota__c"].sum())
    won_daily = closed[closed["IsWon"]].groupby("CloseDate")["Amount"].sum()

    def q_stats(period):
        c = closed[closed["Quarter"] == period]
        won = c[c["IsWon"]]
        return won["Amount"].sum(), (won.shape[0] / c.shape[0] if len(c) else float("nan")), \
            (won["Amount"].mean() if len(won) else float("nan"))

    won_cur, wr_cur, avg_cur = q_stats(q)
    won_prev, wr_prev, avg_prev = q_stats(q - 1)
    trend_q = [p for p in pd.period_range(q - 5, q, freq="Q") if p >= QUARTERS[0]]
    trend = [q_stats(p) for p in trend_q]
    tx = [q_label(p) for p in trend_q]

    # ---- KPI: attainment
    in_progress = q == CURRENT_Q
    pct_att = won_cur / quota if quota else float("nan")
    cum_q, ramp_q = quarter_cum(won_daily, q, quota)
    fc_weighted = open_.loc[(open_["Quarter"] == q) & (open_["CloseDate"] >= TODAY), "Weighted"].sum() if in_progress else 0
    att_sub = f"{money(won_cur)} / {money(quota)}"
    if in_progress and quota:
        att_sub += f" · fcst {(won_cur + fc_weighted) / quota:.0%}"
    att_delta = dmc.Stack(gap=3, children=[
        dmc.Text(att_sub, size="xs", c="dimmed"),
        dmc.Progress(value=0 if pd.isna(pct_att) else min(pct_att * 100, 100), size="sm", radius="xl",
                     color="green" if (not pd.isna(pct_att) and pct_att >= 1) else "sfblue"),
    ])

    # ---- KPI: pipeline
    pipe_total = open_["Amount"].sum()
    commit = open_.loc[open_["ForecastCategoryName"] == "Commit", "Amount"].sum()
    pipe_delta = dmc.Text(f"{len(open_):,} opps · {money(commit)} in Commit", size="xs", c="dimmed")
    pm = open_.groupby("Month")["Amount"].sum()
    pm_idx = pd.date_range(TODAY.to_period("M").to_timestamp(), periods=7, freq="MS")
    pm = pm.reindex(pm_idx, fill_value=0)

    won_delta = delta_text(won_cur, won_prev, money)
    if in_progress:
        won_delta = dmc.Stack(gap=0, children=[won_delta, dmc.Text("Quarter in progress", size="xs", c="dimmed")])

    pct = lambda v: "—" if pd.isna(v) else f"{v:.0%}"  # noqa: E731
    mny = lambda v: "—" if pd.isna(v) else money(v)  # noqa: E731

    # ---- Bookings vs quota (cumulative per quarter)
    f_book = go.Figure()
    sel_start, sel_end = q.start_time.normalize(), q.end_time.normalize()
    for i, p in enumerate(QUARTERS):
        cum, ramp = quarter_cum(won_daily, p, quota)
        is_sel = p == q
        first = i == 0
        f_book.add_trace(go.Scatter(
            x=ramp.index, y=ramp.values, mode="lines", name="Quota (pro-rata)", legendgroup="quota",
            showlegend=first, line=dict(color=BRAND["orange"], width=2.5 if is_sel else 1.5, dash="dash"),
            opacity=1 if is_sel else 0.55, hovertemplate="%{y:$,.0f}<extra>Quota</extra>"))
        f_book.add_trace(go.Scatter(
            x=cum.index, y=cum.values, mode="lines", name="Cumulative bookings", legendgroup="cum",
            showlegend=first, line=dict(color=BRAND["blue"], width=3 if is_sel else 1.8),
            fill="tozeroy", fillcolor=BLUE_AREA if is_sel else "rgba(1,118,211,0.04)",
            opacity=1 if is_sel else 0.6, hovertemplate="%{y:$,.0f}<extra>Bookings</extra>"))
        if quota and len(cum):
            end_pct = cum.iloc[-1] / quota
            full_end = p.end_time.normalize()
            label = f"QTD {end_pct:.0%}" if cum.index[-1] < full_end else f"{end_pct:.0%}"
            f_book.add_trace(go.Scatter(
                x=[cum.index[-1]], y=[cum.iloc[-1]], mode="markers+text", text=[label], textposition="top center",
                textfont=dict(size=11, color=GREEN if end_pct >= 1 and cum.index[-1] >= full_end else BRAND["text_weak"]),
                marker=dict(color=BRAND["blue"], size=8, line=dict(color="white", width=1.5)),
                showlegend=False, hoverinfo="skip", cliponaxis=False))
    if quota and CURRENT_Q in QUARTERS:
        rem = open_[(open_["Quarter"] == CURRENT_Q) & (open_["CloseDate"] >= TODAY)] \
            .groupby("CloseDate")["Weighted"].sum()
        fdays = pd.date_range(TODAY, CURRENT_Q.end_time.normalize())
        base_cum = won_daily.reindex(pd.date_range(CURRENT_Q.start_time.normalize(), TODAY), fill_value=0).sum()
        fc = base_cum + rem.reindex(fdays, fill_value=0).cumsum()
        f_book.add_trace(go.Scatter(
            x=fdays, y=fc.values, mode="lines", name="Forecast (weighted pipeline)",
            line=dict(color=BRAND["blue"], width=2.5, dash="dot"),
            hovertemplate="%{y:$,.0f}<extra>Forecast</extra>"))
        f_book.add_trace(go.Scatter(
            x=[fdays[-1]], y=[fc.iloc[-1]], mode="markers+text", text=[f"Fcst {fc.iloc[-1] / quota:.0%}"],
            textposition="top center", textfont=dict(size=11, color=BRAND["blue_dark"]), showlegend=False,
            marker=dict(color="white", size=8, line=dict(color=BRAND["blue"], width=2)), hoverinfo="skip",
            cliponaxis=False))
        f_book.add_vrect(x0=TODAY, x1=CURRENT_Q.end_time.normalize(), fillcolor="#8A8A8A", opacity=0.07,
                         line_width=0, layer="below")
        f_book.add_annotation(x=CURRENT_Q.end_time.normalize(), yref="paper", text="Forecast", showarrow=False,
                              xanchor="right", yanchor="bottom", y=0.01, font=dict(size=10, color=BRAND["text_weak"]))
    f_book.add_vrect(x0=sel_start, x1=sel_end, fillcolor=BRAND["blue"], opacity=0.05, line_width=0, layer="below")
    f_book.add_annotation(x=sel_start, y=1, yref="paper", text=f"<b>{q_label(q)}</b>", showarrow=False,
                          xanchor="left", yanchor="top", font=dict(size=11, color=BRAND["blue_dark"]))
    f_book.add_shape(type="line", x0=TODAY, x1=TODAY, y0=0, y1=1, yref="paper",
                     line=dict(color=BRAND["text"], width=1.2, dash="dot"))
    f_book.add_annotation(x=TODAY, y=1.0, yref="paper", text="Today", showarrow=False, yanchor="bottom",
                          font=dict(size=10, color=BRAND["text"]))
    f_book.update_xaxes(
        range=[(q - 3).start_time if (q - 3) >= QUARTERS[0] else QUARTERS[0].start_time, sel_end + pd.Timedelta(days=4)],
        showgrid=False, tickformat="%b", ticklabelmode="period", dtick="M1",
        rangeselector=dict(
            buttons=[dict(count=3, label="1Q", step="month", stepmode="backward"),
                     dict(count=6, label="2Q", step="month", stepmode="backward"),
                     dict(count=12, label="4Q", step="month", stepmode="backward"),
                     dict(step="all", label="All")],
            x=0, y=1.13, yanchor="bottom", bgcolor="#F3F3F3", activecolor="#D8E6FE", font=dict(size=11)))
    f_book.update_yaxes(tickprefix="$", tickformat="~s", rangemode="tozero")
    ymax = max([t.y.max() for t in f_book.data if t.y is not None and len(t.y) and t.mode != "markers+text"] + [1])
    f_book.update_yaxes(range=[0, ymax * 1.14])
    f_book.update_layout(hovermode="x unified", margin=dict(t=60, r=24), uirevision=str(q),
                         legend=dict(y=1.13, yanchor="bottom"),
                         hoverlabel=dict(font=dict(size=12)))

    # ---- Funnel: open pipeline by stage + historical stage-to-stage conversion
    by_stage = open_.groupby("StageName")["Amount"].agg(["sum", "count"]).reindex(STAGE_ORDER).fillna(0)
    if by_stage["sum"].sum() == 0:
        f_stage = empty_fig()
    else:
        h = HIST[HIST["OpportunityId"].isin(d["Id"])]
        reached = h.groupby("StageName")["OpportunityId"].nunique().reindex(STAGE_ORDER).fillna(0)
        conv = [(reached.iloc[i + 1] / reached.iloc[i]) if reached.iloc[i] else float("nan")
                for i in range(len(STAGE_ORDER) - 1)]
        sel = xf.get("stage")
        colors = [BRAND["blue"] if (not sel or s == sel) else BLUE_FADE for s in STAGE_ORDER]
        f_stage = go.Figure(go.Funnel(
            y=STAGE_ORDER, x=by_stage["sum"], textposition="auto",
            text=[f"{money(v)} · {int(c)}" for v, c in zip(by_stage["sum"], by_stage["count"])],
            texttemplate="%{text}", marker=dict(color=colors, line=dict(color="white", width=1)),
            connector=dict(fillcolor="rgba(1,118,211,0.07)", line=dict(width=0)),
            insidetextfont=dict(color=["white" if c == BRAND["blue"] else BRAND["blue_dark"] for c in colors], size=11), outsidetextfont=dict(color=BRAND["text"], size=11),
            customdata=list(zip(by_stage["count"], reached.values)),
            hovertemplate="<b>%{y}</b><br>Open: %{x:$,.0f} · %{customdata[0]:.0f} opps"
                          "<br>Ever reached this stage: %{customdata[1]:.0f}<extra></extra>"))
        for i, c in enumerate(conv):
            if pd.isna(c):
                continue
            f_stage.add_annotation(
                x=1, xref="paper", y=i + 0.5, yref="y", xanchor="right", showarrow=False,
                text=f"↓ {c:.0%}", font=dict(size=10, color=GREEN if c >= 0.75 else BRAND["text_weak"]),
                bgcolor="#F3F3F3", borderpad=2, bordercolor=BRAND["border"], borderwidth=1)
        f_stage.update_layout(margin=dict(l=8, r=50, t=8, b=8), funnelmode="stack")

    # ---- Win rate by rep (lollipop), trailing 4 quarters
    t4 = closed[(closed["Quarter"] <= q) & (closed["Quarter"] > q - 4)]
    rep = t4.groupby("OwnerName").agg(won=("IsWon", "sum"), n=("IsWon", "size"))
    rep["amt"] = t4[t4["IsWon"]].groupby("OwnerName")["Amount"].sum()
    rep["amt"] = rep["amt"].fillna(0)
    rep = rep[rep["n"] >= 3]
    if rep.empty:
        f_rep = empty_fig()
    else:
        rep["wr"] = rep["won"] / rep["n"]
        rep = rep.sort_values("wr")
        team = t4["IsWon"].mean()
        sel = xf.get("rep")
        colors = [BRAND["blue"] if (not sel or r == sel) else BLUE_FADE for r in rep.index]
        sizes = 10 + 16 * (rep["n"] - rep["n"].min()) / max(rep["n"].max() - rep["n"].min(), 1)
        cd = rep[["won", "n", "amt"]].values
        hover = ("<b>%{y}</b><br>Win rate %{x:.0%} (%{customdata[0]:.0f} of %{customdata[1]:.0f} deals)"
                 "<br>Won %{customdata[2]:$,.0f}<extra></extra>")
        f_rep = go.Figure([
            go.Bar(y=rep.index, x=rep["wr"], orientation="h", width=0.07, marker_color=colors,
                   customdata=cd, hovertemplate=hover),
            go.Scatter(y=rep.index, x=rep["wr"], mode="markers+text", customdata=cd, hovertemplate=hover,
                       marker=dict(color=colors, size=sizes, line=dict(color="white", width=1.5)),
                       text=[f"{v:.0%} · n={int(n)}" for v, n in zip(rep["wr"], rep["n"])],
                       textposition="middle right", textfont=dict(size=10, color=BRAND["text_weak"]),
                       cliponaxis=False),
        ])
        f_rep.add_shape(type="line", x0=team, x1=team, y0=0, y1=1, yref="paper",
                        line=dict(color=BRAND["orange"], width=2, dash="dash"))
        f_rep.add_annotation(x=team, y=1, yref="paper", text=f"Team avg {team:.0%}", showarrow=False,
                             yanchor="bottom", font=dict(size=10, color="#8A4B00"))
        f_rep.update_xaxes(tickformat=".0%", range=[0, max(rep["wr"].max() * 1.35, 0.1)], showgrid=True)
        f_rep.update_yaxes(showgrid=False)
        f_rep.update_layout(showlegend=False, margin=dict(r=16, t=22), bargap=0)

    # ---- Lead source: open vs won
    src_open = open_.groupby("LeadSource")["Amount"].agg(["sum", "count"])
    won4 = t4[t4["IsWon"]]
    src_won = won4.groupby("LeadSource")["Amount"].agg(["sum", "count"])
    srcs = src_open.index.union(src_won.index)
    if len(srcs) == 0:
        f_src = empty_fig()
    else:
        so = src_open.reindex(srcs).fillna(0)
        sw = src_won.reindex(srcs).fillna(0)
        order = (so["sum"] + sw["sum"]).sort_values().index
        so, sw = so.loc[order], sw.loc[order]
        sel = xf.get("source")

        def cols(base):
            return [base if (not sel or s == sel) else ("rgba(1,118,211,0.25)" if base == BRAND["blue"]
                                                      else "rgba(254,147,57,0.3)") for s in order]
        f_src = go.Figure([
            go.Bar(y=order, x=so["sum"], orientation="h", name="Open pipeline", marker_color=cols(BRAND["blue"]),
                   customdata=so["count"], text=[money(v) for v in so["sum"]], textposition="outside",
                   cliponaxis=False, hovertemplate="<b>%{y}</b><br>Open: %{x:$,.0f} · %{customdata:.0f} opps<extra></extra>"),
            go.Bar(y=order, x=sw["sum"], orientation="h", name="Closed won (trailing 4Q)",
                   marker_color=cols(BRAND["orange"]), customdata=sw["count"],
                   text=[money(v) for v in sw["sum"]], textposition="outside", cliponaxis=False,
                   hovertemplate="<b>%{y}</b><br>Won: %{x:$,.0f} · %{customdata:.0f} deals<extra></extra>"),
        ])
        f_src.update_layout(barmode="group", bargap=0.3, bargroupgap=0.05, margin=dict(r=60, t=24))
        f_src.update_xaxes(showticklabels=False, showgrid=False,
                           range=[0, max(so["sum"].max(), sw["sum"].max()) * 1.2])
        f_src.update_yaxes(showgrid=False)

    return (
        pct(pct_att), att_delta,
        money(won_cur), won_delta,
        money(pipe_total), pipe_delta,
        pct(wr_cur), delta_text(wr_cur, wr_prev, pct, pts=True),
        mny(avg_cur), delta_text(avg_cur, avg_prev, mny),
        f_book, f_stage, f_rep, f_src,
    )


@callback(
    Output("opps-grid", "rowData"), Output("grid-sub", "children"),
    Input("f-region", "value"), Input("f-owner", "value"), Input("f-type", "value"), Input("xf", "data"),
)
def update_grid(regions, owners, types, xf):
    xf = xf or {}
    d, _ = apply_filters(regions, owners, types)
    d = d[~d["IsClosed"]]
    if xf.get("stage"):
        d = d[d["StageName"] == xf["stage"]]
    if xf.get("rep"):
        d = d[d["OwnerName"] == xf["rep"]]
    if xf.get("source"):
        d = d[d["LeadSource"] == xf["source"]]
    top = d.sort_values("Amount", ascending=False).head(500)
    rows = (top.assign(CloseDate=top["CloseDate"].dt.strftime("%Y-%m-%d"))
            [["Id", "Name", "AccountName", "OwnerName", "StageName", "Amount", "Probability", "Weighted",
              "CloseDate", "DaysToClose", "AgeDays", "SlipDays", "PushCount", "ForecastCategoryName",
              "LeadSource", "OppUrl", "AccountUrl", "OwnerUrl"]].to_dict("records"))
    sub = f"{len(d):,} open opportunities · {money(d['Amount'].sum())}" + (
        f" · showing top {len(rows)} by amount" if len(d) > len(rows) else "")
    return rows, sub


@callback(Output("opps-grid", "dashGridOptions"), Input("grid-search", "value"))
def quick_filter(text):
    return {**GRID_OPTIONS, "quickFilterText": text or ""}


@callback(Output("opps-grid", "exportDataAsCsv"), Input("grid-export", "n_clicks"), prevent_initial_call=True)
def export_csv(_):
    return True


# ----------------------------------------------------------------------------- opportunity detail
def stat(label, value, sub=None):
    return dmc.Paper(withBorder=True, radius="md", p="sm", children=dmc.Stack(gap=0, children=[
        dmc.Text(label, size="xs", c="dimmed", tt="uppercase", fw=600, lts=0.3),
        dmc.Text(value, fz=20, fw=700),
        dmc.Text(sub or " ", size="xs", c="dimmed"),
    ]))


def stage_track(r, h):
    won, lost = r["StageName"] == "Closed Won", r["StageName"] == "Closed Lost"
    seen = [s for s in h["StageName"] if s in STAGE_ORDER]
    idx = 8 if won else (STAGE_ORDER.index(seen[-1]) if seen else 0) if lost else STAGE_ORDER.index(r["StageName"])
    first_seen = h.groupby("StageName")["CreatedDate"].min()
    xs = list(range(9))
    dates = [fdate(first_seen[s]) if s in first_seen.index else "skipped / not reached"
             for s in STAGE_ORDER] + [fdate(first_seen["Closed Won"]) if won else "not yet won"]
    done = [BRAND["blue"] if i <= idx else "white" for i in xs]
    fig = go.Figure([
        go.Scatter(x=xs, y=[0] * 9, mode="lines", line=dict(color=BRAND["border"], width=4), hoverinfo="skip"),
        go.Scatter(x=xs[:idx + 1], y=[0] * (idx + 1), mode="lines", line=dict(color=BRAND["blue"], width=4),
                   hoverinfo="skip"),
        go.Scatter(x=xs, y=[0] * 9, mode="markers+text", text=STAGE_SHORT, textposition="bottom center",
                   textfont=dict(size=10, color=BRAND["text_weak"]), cliponaxis=False,
                   marker=dict(color=done, size=[26 if i == idx else 14 for i in xs],
                               line=dict(color=[(RED if lost else GREEN if won else BRAND["blue_dark"]) if i == idx
                                                else BRAND["blue"] if i < idx else BRAND["grey"] for i in xs], width=3)),
                   customdata=dates, hovertemplate="<b>%{text}</b><br>Entered: %{customdata}<extra></extra>"),
    ])
    if lost:
        fig.add_annotation(x=idx, y=0, text="✕ Closed lost", showarrow=True, ax=0, ay=-34, arrowcolor=RED,
                           font=dict(size=11, color=RED))
    fig.update_xaxes(visible=False, range=[-0.5, 8.5])
    fig.update_yaxes(visible=False, range=[-1.2, 0.6])
    fig.update_layout(showlegend=False, margin=dict(l=8, r=8, t=4, b=0))
    return fig


def days_in_stage(r, h):
    h = h.sort_values("CreatedDate").reset_index(drop=True)
    ends = list(h["CreatedDate"].iloc[1:]) + [TODAY if not r["IsClosed"] else h["CreatedDate"].iloc[-1]]
    dur = pd.DataFrame({"s": h["StageName"], "d": [(e - s).total_seconds() / 86400
                                                   for s, e in zip(h["CreatedDate"], ends)]})
    dur = dur[dur["s"].isin(STAGE_ORDER)].groupby("s")["d"].sum().reindex(STAGE_ORDER).dropna()
    if dur.empty:
        return empty_fig("No stage history")
    cur = r["StageName"] if not r["IsClosed"] else None
    fig = go.Figure(go.Bar(
        y=dur.index, x=dur.values, orientation="h",
        marker_color=[BRAND["orange"] if s == cur else BRAND["blue"] for s in dur.index],
        text=[f"{v:.0f}d" for v in dur.values], textposition="outside", cliponaxis=False,
        hovertemplate="<b>%{y}</b><br>%{x:.0f} days in stage<extra></extra>"))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False, showticklabels=False, range=[0, dur.max() * 1.25])
    fig.update_layout(margin=dict(l=8, r=30, t=4, b=4))
    return fig


def owner_attainment(owner_id, q):
    quota = float(USERS.loc[USERS["Id"] == owner_id, "Quota__c"].iloc[0])
    mine = DF[(DF["OwnerId"] == owner_id) & (DF["Quarter"] == q) & DF["IsWon"]]
    booked = float(mine["Amount"].sum())
    fig = go.Figure([
        go.Bar(y=[""], x=[quota], orientation="h", name="Quota", marker_color="#E5E5E5", width=0.7,
               hovertemplate="Quota %{x:$,.0f}<extra></extra>"),
        go.Bar(y=[""], x=[booked], orientation="h", name="Closed won", marker_color=BRAND["blue"], width=0.32,
               hovertemplate="Closed won %{x:$,.0f}<extra></extra>"),
    ])
    pct = booked / quota if quota else 0
    fig.add_annotation(x=max(quota, booked), y=0, text=f" <b>{pct:.0%}</b> of quota", showarrow=False,
                       xanchor="left", font=dict(size=12, color=GREEN if pct >= 1 else BRAND["text"]))
    fig.update_layout(barmode="overlay", margin=dict(l=8, r=80, t=4, b=4), legend=dict(y=1.25))
    fig.update_xaxes(tickprefix="$", tickformat="~s", showgrid=False, range=[0, max(quota, booked) * 1.02])
    fig.update_yaxes(visible=False)
    return fig, booked, quota


def build_detail(opp_id, quarter):
    r = OPP_BY_ID.loc[opp_id].to_dict()
    r["Id"] = opp_id
    q = pd.Period(quarter, freq="Q") if quarter else CURRENT_Q
    h = HIST[HIST["OpportunityId"] == opp_id].sort_values("CreatedDate").reset_index(drop=True)
    stage_color = "green" if r["StageName"] == "Closed Won" else "red" if r["StageName"] == "Closed Lost" else "sfblue"

    # owner context
    att_fig, booked, quota = owner_attainment(r["OwnerId"], q)
    owner_won = DF[(DF["OwnerId"] == r["OwnerId"]) & DF["IsWon"]]["Amount"]
    ratio = r["Amount"] / owner_won.mean() if len(owner_won) else float("nan")

    # header
    badges = [dmc.Badge(r["StageName"], color=stage_color, variant="filled"),
              dmc.Badge(r["ForecastCategoryName"], variant="light", color="gray"),
              dmc.Badge(r["Type"], variant="outline", color="gray"),
              dmc.Badge(f"Source: {r['LeadSource']}", variant="outline", color="gray")]
    if r["SlipDays"] > 0:
        badges.append(dmc.Badge(f"Close date pushed +{r['SlipDays']}d ({r['PushCount']}x)", color="orange", variant="light"))
    link = lambda text, url: dmc.Anchor(text, href=url, target="_blank", size="sm", fw=600)  # noqa: E731
    facts = dmc.Group(gap="lg", children=[
        dmc.Text(["Account ", link(r["AccountName"], r["AccountUrl"])], size="sm", c="dimmed"),
        dmc.Text(["Owner ", link(r["OwnerName"], r["OwnerUrl"])], size="sm", c="dimmed"),
        dmc.Text(f"Created {fdate(r['Created'])}", size="sm", c="dimmed"),
        dmc.Text(f"Close date {fdate(r['CloseDate'])}", size="sm", c="dimmed"),
    ])
    header = dmc.Group(justify="space-between", align="flex-start", wrap="nowrap", children=[
        dmc.Stack(gap=6, children=[dmc.Text(r["Name"], fz=20, fw=700), dmc.Group(gap=6, children=badges), facts]),
        html.A(href=r["OppUrl"], target="_blank", rel="noopener noreferrer", style={"textDecoration": "none"},
               children=dmc.Button("Open in Salesforce", size="md",
                                   leftSection=DashIconify(icon="tabler:brand-salesforce", width=18),
                                   rightSection=DashIconify(icon="tabler:external-link", width=16))),
    ])

    closed = bool(r["IsClosed"])
    tiles = dmc.SimpleGrid(cols={"base": 2, "sm": 4}, spacing="sm", children=[
        stat("Amount", f"${r['Amount']:,.0f}", f"{ratio:.1f}x owner's avg won deal" if not pd.isna(ratio) else None),
        stat("Weighted", f"${r['Weighted']:,.0f}", f"{r['Probability']}% probability"),
        stat("Days to close" if not closed else "Cycle length",
             f"{r['DaysToClose']}d" if not closed else f"{(r['CloseDate'] - r['Created']).days}d",
             f"Age {r['AgeDays']}d since created" if not closed else f"Closed {fdate(r['CloseDate'])}"),
        stat(f"{r['OwnerName'].split()[0]}'s attainment", f"{booked / quota:.0%}" if quota else "—",
             f"{money(booked)} of {money(quota)} · {q_label(q)}"),
    ])

    # stage history timeline
    items, prev = [], None
    for _, x in h.iterrows():
        notes = []
        if prev is not None:
            if x["Amount"] != prev["Amount"]:
                notes.append(f"Amount {money(prev['Amount'])} → {money(x['Amount'])}")
            if x["CloseDate"] != prev["CloseDate"]:
                dd = (x["CloseDate"] - prev["CloseDate"]).days
                notes.append(f"Close date {'pushed' if dd > 0 else 'pulled in'} {abs(dd)}d → {fdate(x['CloseDate'])}")
        else:
            notes.append(f"Created at {money(x['Amount'])}, close {fdate(x['CloseDate'])}")
        items.append(dmc.TimelineItem(
            title=x["StageName"], children=[
                dmc.Text(f"{fdate(x['CreatedDate'])} · {x['Probability']}% · {x['ForecastCategory']}", size="xs", c="dimmed"),
                *[dmc.Text(n, size="xs") for n in notes]]))
        prev = x
    timeline = dmc.ScrollArea(h=270, children=dmc.Timeline(
        active=len(items) - 1, bulletSize=16, lineWidth=2, color="sfblue", children=items)) if items else \
        dmc.Text("No history", size="sm", c="dimmed")

    # account's other opportunities
    others = DF[(DF["AccountId"] == r["AccountId"]) & (DF["Id"] != opp_id)].sort_values("Amount", ascending=False).head(6)
    if others.empty:
        other_tbl = dmc.Text("No other opportunities on this account.", size="sm", c="dimmed")
    else:
        other_tbl = dmc.Table(striped=True, highlightOnHover=True, verticalSpacing=4, fz="xs", children=[
            dmc.TableThead(dmc.TableTr([dmc.TableTh(t) for t in ["Opportunity", "Stage", "Amount", "Close"]])),
            dmc.TableTbody([dmc.TableTr([
                dmc.TableTd(dmc.Anchor(o["Name"].split(" - ")[-1], href=o["OppUrl"], target="_blank", size="xs")),
                dmc.TableTd(o["StageName"]), dmc.TableTd(money(o["Amount"])), dmc.TableTd(fdate(o["CloseDate"]))])
                for _, o in others.iterrows()]),
        ])

    def block(title, child, sub=None):
        return dmc.Stack(gap=4, children=[dmc.Text(title, fw=700, size="sm"),
                                          dmc.Text(sub, size="xs", c="dimmed") if sub else None, child])

    cfg = {"displayModeBar": False}
    return dmc.Stack(gap="md", children=[
        header, tiles,
        block("Stage progress", dcc.Graph(figure=stage_track(r, h), config=cfg, style={"height": 120}),
              "Hover a stage to see when the deal entered it"),
        dmc.SimpleGrid(cols={"base": 1, "md": 2}, spacing="lg", children=[
            block("Stage history", timeline, "From OpportunityHistory"),
            block("Time in each stage", dcc.Graph(figure=days_in_stage(r, h), config=cfg, style={"height": 270}),
                  "Orange = current stage"),
        ]),
        dmc.SimpleGrid(cols={"base": 1, "md": 2}, spacing="lg", children=[
            block(f"Other opportunities at {r['AccountName']}", other_tbl),
            block(f"{r['OwnerName']} · quota attainment", dcc.Graph(figure=att_fig, config=cfg, style={"height": 120}),
                  f"Closed-won vs User.Quota__c, {q_label(q)}"),
        ]),
    ])


@callback(Output("opp-modal", "opened"), Output("opp-modal-body", "children"),
          Input("opps-grid", "cellClicked"), State("f-quarter", "value"), prevent_initial_call=True)
def open_detail(cell, quarter):
    if not cell:
        return no_update, no_update
    opp_id = (cell.get("data") or {}).get("Id") or cell.get("rowId")
    if opp_id not in OPP_BY_ID.index:
        return no_update, no_update
    return True, build_detail(opp_id, quarter)


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 8051)))  # 8050 + app number
