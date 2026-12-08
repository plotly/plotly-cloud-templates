"""Renewal Risk Radar for Gainsight CS — a Plotly Dash demo on synthetic data.

Business question: which accounts are at risk at renewal in the next 2 quarters, and what is driving the risk?

Run:  python app.py  →  http://127.0.0.1:8067
"""

import os
from pathlib import Path

import dash_ag_grid as dag
import dash_mantine_components as dmc
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots
from dash import Dash, Input, Output, Patch, State, callback, ctx, dcc, html, no_update
from dash.exceptions import MissingCallbackContextException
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

# ----------------------------------------------------------------------------- brand
BRAND = {
    "blue": "#2468ED",        # Gainsight primary blue (gainsight.com --gs-primary-blue)
    "blue_dark": "#1C55C4",
    "navy": "#153D5E",        # Gainsight deep blue (wordmark color)
    "bg": "#F6F4F3",          # warm light grey page background
    "border": "#E1E1E1",
    "text": "#2F3338",        # dark charcoal
    "text_weak": "#5B6D86",
    "pink": "#EC246D",        # secondary accent
    "success": "#38A978",
    "warning": "#F2B630",
    "error": "#E5484D",
}
FONT = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
HFONT = "'Plus Jakarta Sans', Inter, -apple-system, 'Segoe UI', sans-serif"
SIDEBAR_NAVY = "#0B1E3F"
CANVAS = "#F3F5FB"
GRID_LINE = "#E8ECF6"

# Gainsight scorecards use red / yellow / green bands; fixed order, always these three colors
BANDS = ["At risk (<50)", "Neutral (50–69)", "Healthy (70+)"]
BAND_COLOR = dict(zip(BANDS, [BRAND["error"], BRAND["warning"], BRAND["success"]]))
RISK_STACK = "At risk (health < 50 or High-risk CTA)"
MEASURES = ["Product Usage", "Support", "NPS", "Engagement", "Sponsor"]
WEIGHTS = dict(zip(MEASURES, [0.30, 0.15, 0.15, 0.20, 0.20]))  # scorecard measure weights
SEGMENTS = ["Enterprise", "Mid-Market", "SMB"]
OPEN_STATUSES = ["New", "Work In Progress"]
REASON_MEASURE = {"Product Usage Drop": "Product Usage", "Support Escalation": "Support", "Champion Left": "Sponsor"}

pio.templates["gainsight"] = go.layout.Template(
    layout=dict(
        font=dict(family=FONT, size=12, color=BRAND["text"]),
        colorway=[BRAND["blue"], BRAND["pink"], "#7C8DB5", BRAND["warning"]],
        paper_bgcolor="white",
        plot_bgcolor="white",
        margin=dict(l=8, r=16, t=8, b=8),
        # soft look: no axis lines or ticks, very faint dotted gridlines
        xaxis=dict(gridcolor=GRID_LINE, griddash="dot", gridwidth=1, showline=False, zeroline=False, ticks="",
                   automargin=True, tickfont=dict(color=BRAND["text_weak"])),
        yaxis=dict(gridcolor=GRID_LINE, griddash="dot", gridwidth=1, showline=False, zeroline=False, ticks="",
                   automargin=True, tickfont=dict(color=BRAND["text_weak"])),
        # white hover label with a colored border
        hoverlabel=dict(bgcolor="white", bordercolor=BRAND["blue"], font=dict(family=FONT, color=BRAND["text"], size=12)),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="right", x=1, title=None,
                    font=dict(color=BRAND["text_weak"])),
        bargap=0.3,
    ),
    data=dict(scatter=[go.Scatter(line=dict(width=3))]),
)
pio.templates.default = "plotly_white+gainsight"


# ----------------------------------------------------------------------------- data
def load_data():
    """Return (companies, scorecard_history, ctas) DataFrames.

    Today this reads the synthetic CSVs in ./data. To go live, replace the read_csv calls with
    Gainsight REST calls (header "accesskey"); the column names already match Gainsight objects:

        import os, requests
        BASE = os.environ["GAINSIGHT_DOMAIN"]            # https://yourcompany.gainsightcloud.com
        H = {"accesskey": os.environ["GAINSIGHT_ACCESS_KEY"], "Content-Type": "application/json"}

        # Company Read API — max 5,000 records per call, page with offset
        body = {"select": ["Gsid", "Name", "Arr", "RenewalDate", "OriginalContractDate", "Stage",
                           "Status", "Csm", "csm__gr.Name", "Industry", "Employees", "Segment__gc"],
                "limit": 5000, "offset": 0}
        companies = pd.DataFrame(requests.post(f"{BASE}/v1/data/objects/query/Company",
                                               json=body, headers=H).json()["data"])

        # CTA list API — max 1,000 CTAs per page
        body = {"select": ["Gsid", "Name", "CompanyId", "TypeId__gr.Name", "ReasonId__gr.Name",
                           "PriorityId__gr.Name", "StatusId__gr.Name", "CreatedDate", "DueDate",
                           "OwnerId__gr.FirstName", "OwnerId__gr.LastName"],
                "pageSize": 1000, "pageNumber": 1}
        ctas = pd.DataFrame(requests.post(f"{BASE}/v2/cockpit/cta/list", json=body, headers=H).json()["data"])
        # then rename the __gr lookup columns to the CSV names (TypeName, StatusName, ...)

        # Scorecard history lives in your tenant's scorecard history object: export it with the
        # Bulk REST API (POST /v3/exports/data/bulk/{objectName}) or a Rules Engine "Export to S3".
    """
    companies = pd.read_csv(DATA_DIR / "companies.csv", parse_dates=["RenewalDate", "OriginalContractDate"])
    hist = pd.read_csv(DATA_DIR / "scorecard_history.csv", parse_dates=["SnapshotDate"])
    ctas = pd.read_csv(DATA_DIR / "ctas.csv", parse_dates=["CreatedDate", "DueDate"])
    return companies, hist, ctas


COMPANIES, HIST, CTAS = load_data()


def band(score: float) -> str:
    if pd.isna(score):
        return "—"
    return BANDS[0] if score < 50 else BANDS[1] if score < 70 else BANDS[2]


def build_accounts() -> pd.DataFrame:
    """One row per company with current/90-day-ago scores, risk flag and primary risk driver."""
    wide = HIST.pivot_table(index=["CompanyId", "SnapshotDate"], columns="MeasureName", values="Score")
    wide["Health"] = sum(wide[m] * w for m, w in WEIGHTS.items())
    snaps = sorted(HIST["SnapshotDate"].unique())
    now = wide.xs(snaps[-1], level="SnapshotDate")
    prev = wide.xs(snaps[-4], level="SnapshotDate")  # 3 snapshots back = 90 days
    delta = (now[MEASURES] - prev[MEASURES])

    def driver(cid):
        d, s = delta.loc[cid], now.loc[cid, MEASURES]
        if d.min() <= -10:
            return d.idxmin()
        if s.min() < 50:
            return s.idxmin()
        return "—"

    acc = COMPANIES.set_index("Gsid").join(now.add_suffix("_now")).join(prev[["Health"]].add_suffix("_prev"))
    acc = acc.rename(columns={"Health_now": "Health"})
    acc["HealthDelta"] = acc["Health"] - acc["Health_prev"]
    acc["Band"] = acc["Health"].map(band)
    acc["Driver"] = [driver(c) for c in acc.index]

    open_risk = CTAS[(CTAS["TypeName"] == "Risk") & CTAS["StatusName"].isin(OPEN_STATUSES)]
    acc["OpenRiskCtas"] = open_risk.groupby("CompanyId").size().reindex(acc.index, fill_value=0)
    high = open_risk[open_risk["PriorityName"] == "High"].groupby("CompanyId").size()
    acc["AtRisk"] = (acc["Health"] < 50) | (high.reindex(acc.index, fill_value=0) > 0)
    acc["Driver"] = np.where(acc["AtRisk"] & (acc["Driver"] == "—"),
                             open_risk.sort_values("PriorityName").groupby("CompanyId")["ReasonName"].first()
                             .replace(REASON_MEASURE).reindex(acc.index).fillna("—"), acc["Driver"])
    acc["RenewalMonth"] = acc["RenewalDate"].dt.to_period("M").dt.to_timestamp()
    return acc.reset_index().rename(columns={"index": "Gsid"})


ACC = build_accounts()
HEALTH_TS = (HIST.assign(w=HIST["MeasureName"].map(WEIGHTS) * HIST["Score"])
             .groupby(["CompanyId", "SnapshotDate"])["w"].sum().rename("Health").reset_index())
CSMS = ACC.groupby("CsmName")["Segment__gc"].agg(lambda s: s.mode()[0]).sort_index()
CUR_Q = TODAY.to_period("Q")
WINDOWS = {"2q": 2, "4q": 4}  # current quarter + following quarter(s)
MONTHS = pd.date_range(TODAY.to_period("M").to_timestamp(), periods=12, freq="MS")


def window_end(win: str) -> pd.Timestamp:
    return (CUR_Q + WINDOWS.get(win, 2) - 1).end_time.normalize()


def q_label(q: pd.Period) -> str:
    return f"Q{q.quarter} {q.year}"


def money(v: float) -> str:
    if pd.isna(v):
        return "—"
    if abs(v) >= 1e6:
        return f"${v / 1e6:,.1f}M"
    if abs(v) >= 1e3:
        return f"${v / 1e3:,.0f}K"
    return f"${v:,.0f}"


def filter_accounts(win, segment, csm):
    d = ACC
    if segment and segment != "All":
        d = d[d["Segment__gc"] == segment]
    if csm:
        d = d[d["CsmName"] == csm]
    in_win = d[(d["RenewalDate"] > TODAY) & (d["RenewalDate"] <= window_end(win))]
    return d, in_win



# ----------------------------------------------------------------------------- record links
# Gainsight NXT Customer 360 page and Cockpit. The exact path can vary by tenant / Horizon rollout,
# so adjust these two templates if your tenant routes differently.
GS_TENANT_URL = os.environ.get("GS_TENANT_URL", "https://yourcompany.gainsightcloud.com")
C360_URL = GS_TENANT_URL + "/v1/ui/customersuccess360?cid={gsid}"
COCKPIT_URL = GS_TENANT_URL + "/v1/ui/cockpit"  # generic Cockpit list (no CTA-id param assumed)


def c360_url(gsid: str) -> str:
    return C360_URL.format(gsid=gsid)


PRIO_RANK = {"High": 0, "Medium": 1, "Low": 2}


def enrich_accounts(acc: pd.DataFrame) -> pd.DataFrame:
    """Add grid-ready fields: open CTAs, top reason/priority, worst measure, record link."""
    op = CTAS[CTAS["StatusName"].isin(OPEN_STATUSES)].copy()
    op["_p"] = op["PriorityName"].map(PRIO_RANK)
    op["Overdue"] = op["DueDate"] < TODAY
    top = (op.sort_values(["_p", "DueDate"]).groupby("CompanyId").first()
           .rename(columns={"ReasonName": "TopReason", "PriorityName": "TopPriority"})[["TopReason", "TopPriority"]])
    acc = acc.set_index("Gsid")
    acc["OpenCtas"] = op.groupby("CompanyId").size().reindex(acc.index, fill_value=0)
    acc["OverdueCtas"] = op[op["Overdue"]].groupby("CompanyId").size().reindex(acc.index, fill_value=0)
    acc = acc.join(top)
    acc["TopReason"] = acc["TopReason"].fillna("—")
    acc["TopPriority"] = acc["TopPriority"].fillna("—")
    now = acc[[f"{m}_now" for m in MEASURES]]
    now.columns = MEASURES
    acc["WorstMeasure"] = now.idxmin(axis=1)
    acc["WorstScore"] = now.min(axis=1)
    acc["WorstLabel"] = acc["WorstMeasure"] + " · " + acc["WorstScore"].round().astype(int).astype(str)
    acc["DaysToRenewal"] = (acc["RenewalDate"] - TODAY).dt.days
    lo, hi = np.log10(5_000), np.log10(acc["Arr"].max())
    acc["ArrPct"] = ((np.log10(acc["Arr"]) - lo) / (hi - lo) * 100).clip(4, 100).round(1)
    acc["C360Url"] = [c360_url(g) for g in acc.index]
    return acc.reset_index()


ACC = enrich_accounts(ACC)
SNAPS = sorted(HIST["SnapshotDate"].unique())
HEALTH_TS = HEALTH_TS.merge(ACC[["Gsid", "AtRisk"]], left_on="CompanyId", right_on="Gsid").drop(columns="Gsid")
SCORE_TS = HIST.merge(ACC[["Gsid", "AtRisk", "Segment__gc"]], left_on="CompanyId", right_on="Gsid").drop(columns="Gsid")


def base_accounts(win, segment, csm, month=None):
    """Accounts shown by the grid/quadrant: window accounts, or every account renewing in a clicked month."""
    scope, in_win = filter_accounts(win, segment, csm)
    if month:
        m = pd.Timestamp(month)
        return scope, scope[(scope["RenewalMonth"] == m) & (scope["RenewalDate"] > TODAY)]
    return scope, in_win


def driver_filter(d, driver):
    return d[d["AtRisk"] & (d["Driver"] == driver)] if driver else d


# ----------------------------------------------------------------------------- UI pieces
def info_tip(text):
    return dmc.Tooltip(label=text, multiline=True, w=260, withArrow=True, position="bottom-end",
                       children=DashIconify(icon="tabler:info-circle", width=15, color=BRAND["text_weak"],
                                            style={"cursor": "help", "flexShrink": 0}))


def card(title, children, subtitle=None, info=None, sub_id=None, right=None, **kw):
    """Borderless rounded white card, title written as a question."""
    sub = html.Div(subtitle, className="gs-card-sub", **({"id": sub_id} if sub_id else {})) if (subtitle or sub_id) else None
    cls = kw.pop("className", "gs-card")
    return html.Div(className=cls, **kw, children=[
        html.Div(className="gs-card-head", children=[
            html.Div(children=[
                html.Div([html.Span(title, className="gs-card-title"), info_tip(info) if info else None],
                         className="gs-card-titlerow"),
                sub,
            ]),
            right,
        ]),
        children,
    ])


def graph(id_, height=300):
    return dcc.Loading(color=BRAND["blue"], type="circle", delay_show=250, children=dcc.Graph(
        id=id_, config={"displayModeBar": False}, style={"height": height}))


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
        html.Img(src="/assets/gainsight-logo.svg", alt="Gainsight", height=20),
        dmc.Text("Connect Dash to Gainsight CS", fw=700, size="lg"),
    ]),
    children=[
        dmc.Text(
            "This demo reads synthetic CSVs whose columns follow Gainsight CS objects (Company, "
            "Call To Action, scorecard history). Swap load_data() in app.py for any option below and "
            "the rest of the app works unchanged.",
            size="sm", c="dimmed", mb="md",
        ),
        dmc.Accordion(
            multiple=True, value=["prereq", "rest"], variant="separated", radius="md",
            children=[
                section("prereq", "tabler:list-check", "1 · What you need",
                    dmc.List(size="sm", spacing=4, children=[
                        dmc.ListItem("A Gainsight CS (NXT) tenant and a Super Admin who is active in User Management."),
                        dmc.ListItem("A REST API access key: Administration → Connectors 2.0 → Create Connection → "
                                     "Gainsight API, authentication type Access Key → Generate Access Key. "
                                     "(Tenants not yet on the Horizon Experience use the Gainsight API widget "
                                     "on the Connectors tab.) Treat the key like a password; regenerating it "
                                     "invalidates the old one."),
                        dmc.ListItem("Horizon tenants can also create OAuth machine-to-machine credentials instead of an access key."),
                        dmc.ListItem("Your API domain: your Gainsight subdomain or custom domain, "
                                     "e.g. https://yourcompany.gainsightcloud.com."),
                    ]),
                ),
                section("sdk", "tabler:brand-python", "2 · Python SDK",
                    P("Gainsight does not publish an official Python SDK for Gainsight CS. Use plain "
                      "requests against the REST APIs (next section). Every call sends the key in an "
                      "'accesskey' request header."),
                    code("pip install requests pandas", lang="bash"),
                ),
                section("rest", "tabler:api", "3 · REST APIs (Company, CTA, Bulk)",
                    P("Company Read API: POST a select/where/orderBy body, up to 5,000 records per call; "
                      "page with offset. Lookup fields use the __gr syntax (e.g. csm__gr.email)."),
                    code('''
import os, requests, pandas as pd

BASE = os.environ["GAINSIGHT_DOMAIN"]   # https://yourcompany.gainsightcloud.com
H = {"accesskey": os.environ["GAINSIGHT_ACCESS_KEY"],
     "Content-Type": "application/json"}

def read_companies(page=5000):
    rows, offset = [], 0
    while True:
        body = {
            "select": ["Gsid", "Name", "Arr", "RenewalDate", "Stage",
                       "Csm", "csm__gr.Name", "Industry"],
            "where": {"conditions": [{"name": "RenewalDate", "alias": "A",
                                      "value": ["2026-11-10", "2027-03-31"],
                                      "operator": "BTW"}],
                      "expression": "A"},
            "limit": page, "offset": offset,
        }
        r = requests.post(f"{BASE}/v1/data/objects/query/Company",
                          json=body, headers=H, timeout=60)
        r.raise_for_status()
        batch = r.json()["data"]              # list of record dicts
        rows += batch
        if len(batch) < page:
            return pd.DataFrame(rows)
        offset += page

companies = read_companies()
'''),
                    P("Cockpit CTA API: POST /v2/cockpit/cta/list (fetch, up to 1,000 per page), "
                      "POST /v2/cockpit/cta/ (create) and PUT /v2/cockpit/cta/ (update)."),
                    code('''
body = {
    "select": ["Gsid", "Name", "DueDate", "CompanyId__gr.Name",
               "StatusId__gr.Name", "TypeId__gr.Name", "PriorityId__gr.Name",
               "ReasonId__gr.Name", "OwnerId__gr.FirstName", "OwnerId__gr.LastName"],
    "where": {"conditions": [{"fieldName": "DueDate", "alias": "A",
                              "value": ["2026-11-10"], "operator": "GTE"}],
              "expression": "A"},
    "pageSize": 1000, "pageNumber": 1,
}
r = requests.post(f"{BASE}/v2/cockpit/cta/list", json=body, headers=H, timeout=60)
ctas = pd.DataFrame(r.json()["data"])
'''),
                    P("Bulk REST API for large extracts (e.g. scorecard history): submit a job, poll the "
                      "status URL it returns, then download each chunk URL. Limited to 10 calls per hour "
                      "and 100 per day; synchronous APIs allow 100 calls per minute and 50,000 per day."),
                    code('''
job = requests.post(f"{BASE}/v3/exports/data/bulk/{object_name}",
                    json={}, headers=H).json()
# → GET {BASE}/{statusURL}  until complete  →  GET {BASE}/{chunkURL} for each chunk
'''),
                    dmc.Text("The docs show sample bodies only. Confirm field API names (e.g. Segment__gc) "
                             "and response shapes in Data Management for your tenant.",
                             size="xs", c="dimmed", mt=6),
                ),
                section("warehouse", "tabler:database", "4 · Via S3 or a data warehouse",
                    dmc.List(size="sm", spacing=4, mb="xs", children=[
                        dmc.ListItem("Rules Engine and Data Designer can export a task or dataset to an S3 bucket "
                                     "(Gainsight-managed or your own). Load it into Snowflake or another warehouse "
                                     "with an external stage, then point Dash at the warehouse."),
                        dmc.ListItem("Gainsight's Snowflake connector (Connectors 2.0) loads data into Gainsight "
                                     "(e.g. usage data that feeds the Product Usage measure). It is an inbound "
                                     "connector and does not export Gainsight data out."),
                        dmc.ListItem("ELT tools such as Fivetran list a Gainsight CS source; check which objects your plan covers."),
                    ]),
                    code('''
import snowflake.connector, pandas as pd
conn = snowflake.connector.connect(**snowflake_creds)
companies = pd.read_sql("SELECT * FROM GAINSIGHT.COMPANY", conn)  # your schema/table names
'''),
                ),
                section("secrets", "tabler:key", "5 · Credentials & security",
                    dmc.List(size="sm", spacing=4, children=[
                        dmc.ListItem("Never hard-code the access key. Read it from environment variables."),
                        dmc.ListItem("On Dash Enterprise or Plotly Cloud, store it as an app secret / environment variable."),
                        dmc.ListItem("There is one access key per connection and it does not expire, so rotate it deliberately "
                                     "and update every consumer when you do."),
                        dmc.ListItem("Respect the rate limits (100 calls/min, 50,000/day synchronous). Cache results with "
                                     "flask-caching and refresh on a schedule; scorecards usually change daily at most."),
                    ]),
                    code('''
# .env  (local only — add to .gitignore)
GAINSIGHT_DOMAIN=https://yourcompany.gainsightcloud.com
GAINSIGHT_ACCESS_KEY=...
''', lang="bash"),
                ),
                section("push", "tabler:bolt", "6 · Push updates from Gainsight",
                    P("Gainsight's outbound option is an External Action that calls an HTTP endpoint you define:"),
                    dmc.List(size="sm", spacing=4, children=[
                        dmc.ListItem("Configure the request once under External Actions (Connectors), with your endpoint, "
                                     "method, headers and payload."),
                        dmc.ListItem("Trigger it from Rules Engine with the 'Call External API' action type, or from a "
                                     "Journey Orchestrator program with a 'Call API' step."),
                        dmc.ListItem("Example: when a Risk CTA opens, POST the company Gsid to a small Flask route on the "
                                     "Dash server that clears the cache for that account."),
                    ]),
                ),
                section("docs", "tabler:book", "7 · Docs & references",
                    dmc.Stack(gap=4, children=[
                        dmc.Anchor(t, href=h, target="_blank", size="sm") for t, h in [
                            ("Gainsight API and developer docs", "https://support.gainsight.com/gainsight_nxt/API_and_Developer_Docs"),
                            ("Generate REST API access key", "https://support.gainsight.com/gainsight_nxt/API_and_Developer_Docs/Generate_REST_API/Generate_REST_API_Access_Key"),
                            ("Gainsight Bulk REST APIs", "https://support.gainsight.com/gainsight_nxt/API_and_Developer_Docs/Bulk_API/Gainsight_Bulk_REST_APIs"),
                            ("Snowflake connector", "https://support.gainsight.com/gainsight_nxt/Connectors/DB_Based_Connectors/Snowflake_Connector"),
                            ("Call External API action type (Rules Engine)", "https://support.gainsight.com/gainsight_nxt/03Rules_Engine/Rules_Engine_(Horizon_Experience)/Set_Up_Rules_Action_Types/Call_External_API_Action_Type"),
                            ("Dash Enterprise", "https://plotly.com/dash/"),
                        ]
                    ]),
                ),
            ],
        ),
    ],
)

SIDEBAR = html.Aside(className="gs-sidebar", children=[
    html.Div(className="gs-sb-brand", children=[
        html.Img(src="/assets/gainsight-logo-white.svg", alt="Gainsight", height=22),
        html.Div("Renewal Risk Radar", className="gs-sb-title"),
        html.Div("Gainsight CS \u00b7 powered by Plotly Dash", className="gs-sb-tag"),
    ]),
    html.Div(className="gs-sb-filters", children=[
        html.Div("FILTERS", className="gs-sb-label gs-sb-section"),
        html.Div(className="gs-sb-field", children=[
            html.Div("Renewal window", className="gs-sb-label"),
            dmc.SegmentedControl(id="f-window", value="2q", orientation="vertical", fullWidth=True, radius="xl",
                                 color="gsblue", data=[
                {"value": "2q", "label": f"Next 2 quarters \u00b7 {q_label(CUR_Q)[:2]}\u2013{q_label(CUR_Q + 1)[:2]}"},
                {"value": "4q", "label": "Next 4 quarters"},
            ]),
        ]),
        html.Div(className="gs-sb-field", children=[
            html.Div("Segment", className="gs-sb-label"),
            dmc.Select(id="f-segment", value="All", data=["All"] + SEGMENTS, allowDeselect=False, radius="xl",
                       leftSection=DashIconify(icon="tabler:layers-subtract", width=16)),
        ]),
        html.Div(className="gs-sb-field", children=[
            html.Div("CSM", className="gs-sb-label"),
            dmc.Select(id="f-csm", placeholder="All CSMs", clearable=True, searchable=True, radius="xl",
                       data=[{"value": n, "label": f"{n} \u00b7 {s}"} for n, s in CSMS.items()],
                       leftSection=DashIconify(icon="tabler:user", width=16)),
        ]),
        html.Div(f"As of {TODAY:%b %d, %Y}. Health = weighted scorecard: Usage 30%, Engagement 20%, "
                 "Sponsor 20%, Support 15%, NPS 15%.", className="gs-sb-note"),
    ]),
    html.Div(className="gs-sb-bottom", children=[
        dmc.Button("Connect to Gainsight", id="open-drawer", color="gsblue", radius="xl", fullWidth=True,
                   leftSection=DashIconify(icon="tabler:plug-connected", width=18)),
        *header_buttons("gainsight-renewal-risk-radar", className="gs-sb-btn"),
        html.Div("Synthetic data \u00b7 last synced Nov 10, 2026", className="gs-sb-synth"),
    ]),
])

GRID_COLS = [
    {"colId": "link", "headerName": "", "field": "C360Url", "width": 46, "pinned": "left", "lockPinned": True,
     "cellRenderer": "GsLink", "sortable": False, "filter": False, "resizable": False, "suppressMovable": True,
     "headerTooltip": "Open the account's Customer 360 page in Gainsight (new tab)"},
    {"headerName": "Company", "openByDefault": True, "children": [
        {"field": "Name", "headerName": "Account", "pinned": "left", "minWidth": 210, "width": 220,
         "filter": True, "tooltipField": "Industry", "cellStyle": {"fontWeight": 600, "color": BRAND["navy"]}},
        {"field": "Segment__gc", "headerName": "Segment", "width": 118, "columnGroupShow": "open", "filter": True},
        {"field": "CsmName", "headerName": "CSM", "width": 150, "columnGroupShow": "open", "filter": True},
    ]},
    {"headerName": "Renewal", "openByDefault": True, "children": [
        {"field": "Arr", "headerName": "ARR", "width": 140, "type": "rightAligned",
         "valueFormatter": {"function": "d3.format('$,.0f')(params.value)"},
         "cellStyle": {"function": "arrBar(params)"},
         "headerTooltip": "Annual recurring revenue (Company.Arr). Bar length is log-scaled."},
        {"field": "RenewalDate", "headerName": "Renews", "width": 112},
        {"field": "DaysToRenewal", "headerName": "Days", "width": 84, "type": "rightAligned",
         "columnGroupShow": "open",
         "cellStyle": {"styleConditions": [
             {"condition": "params.value <= 30", "style": {"color": BRAND["error"], "fontWeight": 700}},
             {"condition": "params.value <= 60", "style": {"color": "#B7860B", "fontWeight": 600}}]}},
    ]},
    {"headerName": "Health", "openByDefault": True, "children": [
        {"field": "Health", "headerName": "Score", "width": 92, "type": "rightAligned", "cellRenderer": "ScorePill",
         "headerTooltip": "Weighted scorecard: Usage 30%, Engagement 20%, Sponsor 20%, Support 15%, NPS 15%"},
        {"field": "HealthDelta", "headerName": "90d", "width": 82, "type": "rightAligned",
         "valueFormatter": {"function": "(params.value >= 0 ? '▲ +' : '▼ ') + d3.format('.0f')(params.value)"},
         "cellStyle": {"styleConditions": [
             {"condition": "params.value <= -5", "style": {"color": BRAND["error"], "fontWeight": 700}},
             {"condition": "params.value >= 5", "style": {"color": BRAND["success"], "fontWeight": 700}}]},
         "headerTooltip": "Change in overall health vs 90 days ago"},
        {"field": "WorstLabel", "headerName": "Weakest measure", "width": 170, "columnGroupShow": "open",
         "filter": True},
    ]},
    {"headerName": "CTAs", "openByDefault": True, "children": [
        {"field": "OpenCtas", "headerName": "Open", "width": 80, "type": "rightAligned",
         "cellStyle": {"styleConditions": [
             {"condition": "params.data.OverdueCtas > 0", "style": {"color": BRAND["error"], "fontWeight": 700}}]},
         "headerTooltip": "Open Cockpit CTAs (red = at least one overdue)"},
        {"field": "TopReason", "headerName": "Top reason", "width": 170, "columnGroupShow": "open", "filter": True},
        {"field": "TopPriority", "headerName": "Priority", "width": 104, "cellRenderer": "PriorityPill",
         "columnGroupShow": "open"},
    ]},
]

GRID = dag.AgGrid(
    id="acct-grid",
    className="ag-theme-quartz gs-grid",
    columnDefs=split_pinned(GRID_COLS),
    defaultColDef={"sortable": True, "resizable": True},
    getRowId="params.data.Gsid",
    rowClassRules={"gs-row-risk": "params.data.AtRisk"},
    dashGridOptions={"rowHeight": 48, "headerHeight": 44, "pagination": True, "paginationPageSize": 12, "animateRows": True,
                     "rowSelection": {"mode": "singleRow", "checkboxes": False, "enableClickSelection": True},
                     "suppressCellFocus": True, "tooltipShowDelay": 300,
                     "paginationPageSizeSelector": False},
    csvExportParams={"fileName": "renewal_risk_accounts.csv", "columnKeys": [
        "Name", "Segment__gc", "CsmName", "Arr", "RenewalDate", "DaysToRenewal", "Health", "HealthDelta",
        "WorstLabel", "OpenCtas", "TopReason", "TopPriority", "Driver", "C360Url"]},
    style={"height": 48 * 12 + 44 * 2 + 64},
)

THEME = {
    "primaryColor": "gsblue",
    "primaryShade": 6,
    "fontFamily": FONT,
    "headings": {"fontFamily": HFONT},
    "defaultRadius": "lg",
    "colors": {
        "gsblue": ["#EAF1FE", "#D4E2FC", "#A9C5F9", "#7DA7F5", "#5A90F2", "#3F7FEF",
                   "#2468ED", "#1C55C4", "#16439B", "#153D5E"],
        "gspink": ["#FDE9F0", "#FBD0DF", "#F7A1BF", "#F3729F", "#F04D86", "#EE3778",
                   "#EC246D", "#C81B5A", "#A21649", "#7C1138"],
    },
}

app = Dash(__name__, title="Renewal Risk Radar · Gainsight",
           external_stylesheets=["https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap"])
server = app.server

DETAIL_MODAL = dmc.Modal(
    id="detail-modal", size="xl", centered=True, padding="xl", radius=20, zIndex=300,
    title=dmc.Group(gap="xs", children=[
        DashIconify(icon="tabler:building-skyscraper", width=20, color=BRAND["blue"]),
        dmc.Text("Account 360", fw=700, size="lg")]),
    children=html.Div(id="detail-body"),
)

XF_CHIP = html.Div(id="xf-chip", style={"display": "none"}, children=dmc.Group(gap="xs", children=[
    DashIconify(icon="tabler:filter", width=16, color=BRAND["blue"]),
    dmc.Text("Filtered by", size="xs", c="dimmed"),
    dmc.Badge(id="xf-text", variant="light", size="lg", tt="none"),
    dmc.Button("clear", id="xf-clear", variant="subtle", size="compact-xs",
               leftSection=DashIconify(icon="tabler:x", width=12)),
]))

app.layout = dmc.MantineProvider(theme=THEME, forceColorScheme="light", children=[
    SIDEBAR,
    CONNECT_DRAWER,
    DETAIL_MODAL,
    dcc.Store(id="sel-company"),
    dcc.Store(id="xf", data={}),
    html.Main(className="gs-main", children=[
        html.Div(className="gs-hero", children=[
            html.Div("RENEWAL OUTLOOK", className="gs-eyebrow"),
            html.H1(id="headline", className="gs-headline"),
            html.Div(id="headline-sub", className="gs-headline-sub"),
            XF_CHIP,
        ]),
        html.Div(className="gs-bento", children=[
            card("When do the risky renewals land?", graph("g-calendar", 340),
                 "Click a month to filter the account table. Labels call out the largest at-risk renewals.",
                 info="Stacked by at-risk rule first (health < 50 or an open High-priority Risk CTA), then by scorecard "
                      "health band. Shaded = selected renewal window. Source: Company.Arr, RenewalDate, scorecard history.",
                 className="gs-card span-8"),
            card("What is driving the risk?", graph("g-drivers", 340),
                 "ARR at risk by primary driver. Click a bar to filter the table.",
                 info="Primary driver = the measure with the largest 90-day drop (10+ pts), else the lowest measure "
                      "below 50, else the reason on the open Risk CTA.",
                 className="gs-card span-4"),
            card("Which accounts are exposed, and how big are they?", graph("g-quadrant", 440),
                 "Dot size = open CTAs. Navy outline = at risk. Click a dot for the account 360.",
                 info="Every account in the current view. Log ARR axis. Dots outside a driver / month filter are faded.",
                 className="gs-card span-7"),
            card("Is health slipping?", graph("g-trend", 440),
                 "Median and middle 50% across monthly snapshots.",
                 info="Overall health = weighted scorecard (Usage 30%, Engagement 20%, Sponsor 20%, Support 15%, NPS 15%) "
                      "for accounts renewing in the window.",
                 className="gs-card span-5"),
            card("Whose books carry the load?", graph("g-csm", 320),
                 "Accounts by health. Overdue CTAs at bar end. Dotted = median.",
                 className="gs-card span-4"),
            card("Where are scores falling fastest?", graph("g-heatmap", 320),
                 "Average measure score by segment, with change vs 90 days ago.",
                 className="gs-card span-8"),
            card("How have the scorecard measures moved?", graph("g-hist-heat", 300),
                 "Average score of renewing accounts per measure and month.",
                 info="Each cell averages one scorecard measure across the accounts renewing in the window. "
                      "Darker = healthier. Box = weakest measure now.",
                 className="gs-card span-12"),
            card("Which renewing accounts need a conversation?", html.Div(className="gs-grid-wrap", children=[
                html.Div(className="gs-grid-tools", children=[
                    dmc.TextInput(id="grid-search", placeholder="Quick filter accounts, CSMs, reasons...", w=320,
                                  leftSection=DashIconify(icon="tabler:search", width=16), radius="xl"),
                    dmc.Button("Export CSV", id="grid-export", variant="light", radius="xl",
                               leftSection=DashIconify(icon="tabler:download", width=16)),
                    html.Span("Expand or collapse column groups from the header arrows", className="gs-card-sub"),
                ]),
                GRID,
            ]), sub_id="grid-sub",
                 info="One row per renewing account. The arrow icon opens the account's Customer 360 page in Gainsight; "
                      "clicking anywhere else on the row opens the account 360 here. Red edge = renewal at risk.",
                 className="gs-card span-12"),
        ]),
        html.Div("Synthetic demo data \u00b7 not affiliated with or endorsed by Gainsight, Inc.", className="gs-footer"),
    ]),
])
add_why_plotly(app, "gainsight-renewal-risk-radar", floating=False)


# ----------------------------------------------------------------------------- figures
def empty_fig(msg="No accounts match this selection"):
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(color=BRAND["text_weak"]))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def spark_fig(x, y, color=None):
    color = color or BRAND["blue"]
    if x is None or len(x) == 0:
        fig = go.Figure()
    else:
        fig = go.Figure(go.Scatter(x=list(x), y=list(y), mode="lines", line=dict(color=color, width=2, shape="spline"),
                                   fill="tozeroy", fillcolor="rgba(36,104,237,0.10)" if color == BRAND["blue"]
                                   else "rgba(229,72,77,0.10)"))
        fig.add_scatter(x=[list(x)[-1]], y=[list(y)[-1]], mode="markers", marker=dict(color=color, size=6))
        fig.update_yaxes(rangemode="tozero")
    fig.update_layout(margin=dict(l=0, r=4, t=2, b=0), showlegend=False)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def calendar_fig(scope, win, month=None):
    future = scope[scope["RenewalDate"] > TODAY]
    if future.empty:
        return empty_fig()
    end = window_end(win)
    # Stack by the same at-risk rule as the KPIs and the "$X at risk" label (health < 50 OR an open
    # High-priority Risk CTA), so the red segment always equals the label. Remaining accounts split by health.
    stack = future.assign(Stack=np.where(future["AtRisk"], RISK_STACK, future["Band"]))
    order = [RISK_STACK, BANDS[1], BANDS[2]]
    piv = stack.pivot_table(index="RenewalMonth", columns="Stack", values="Arr", aggfunc="sum") \
        .reindex(index=MONTHS, columns=order).fillna(0)
    cnt = stack.pivot_table(index="RenewalMonth", columns="Stack", values="Gsid", aggfunc="count") \
        .reindex(index=MONTHS, columns=order).fillna(0).astype(int)
    risk = piv[RISK_STACK]
    labels = [m.strftime("%b '%y") for m in MONTHS]
    iso = [m.strftime("%Y-%m-%d") for m in MONTHS]
    in_win = [m <= end for m in MONTHS]
    sel = pd.Timestamp(month) if month else None
    op = [(1 if m == sel else 0.28) if sel is not None else (1 if w else 0.35) for m, w in zip(MONTHS, in_win)]
    colors = {RISK_STACK: BAND_COLOR[BANDS[0]], BANDS[1]: BAND_COLOR[BANDS[1]], BANDS[2]: BAND_COLOR[BANDS[2]]}
    fig = go.Figure()
    for b in reversed(order):  # healthy at the bottom, at-risk on top
        fig.add_bar(x=labels, y=piv[b], name=b, marker=dict(color=colors[b], opacity=op, line=dict(color="white", width=1)),
                    customdata=np.c_[cnt[b].values, iso],
                    hovertemplate=f"{b}<br>%{{y:$,.0f}} · %{{customdata[0]}} accounts<extra></extra>")
    totals = piv.sum(axis=1)
    fig.add_scatter(x=labels, y=totals, mode="text", showlegend=False, hoverinfo="skip",
                    text=[money(r) if r else "" for r in risk], textposition="top center",
                    textfont=dict(size=10, color=BRAND["error"]))  # red = ARR at risk (see legend)
    n_in = sum(in_win)
    if n_in:
        fig.add_vrect(x0=-0.5, x1=n_in - 0.5, fillcolor=BRAND["blue"], opacity=0.06, line_width=0, layer="below",
                      annotation_text=f"Selected window · through {end:%b %d}", annotation_position="top left",
                      annotation_font=dict(size=10, color=BRAND["text_weak"]))
    # call out the three biggest at-risk renewals in the window
    top = (future[future["AtRisk"] & (future["RenewalDate"] <= end)].nlargest(3, "Arr")
           .sort_values("RenewalDate"))  # left→right, staggered heights so callouts never collide
    # Numbered markers above the bars + one tidy key, instead of three overlapping callout boxes.
    marks = ["①", "②", "③"]
    stacked = {}
    key = []
    for i, (_, r) in enumerate(top.iterrows()):
        m = r["RenewalMonth"]
        k = stacked.get(m, 0)
        stacked[m] = k + 1
        fig.add_annotation(x=m.strftime("%b '%y"), y=totals[m], xref="x", yref="y", text=marks[i],
                           showarrow=False, yshift=30 + 16 * k, font=dict(size=14, color=BRAND["error"]),
                           hovertext=f"{r['Name']} · {money(r['Arr'])} · {r['Driver']}")
        key.append(f"<span style='color:{BRAND['error']}'>{marks[i]}</span> <b>{r['Name']}</b> · "
                   f"{money(r['Arr'])} · {r['RenewalDate']:%b %d} · {r['Driver']}")
    if key:
        fig.add_annotation(x=0.99, y=0.97, xref="paper", yref="paper", xanchor="right", yanchor="top",
                           align="left", showarrow=False, text="<br>".join(["<b>Largest at-risk renewals</b>"] + key),
                           font=dict(size=10.5, color=BRAND["text"]), bgcolor="rgba(255,255,255,0.94)",
                           bordercolor="#F1D4D4", borderwidth=1, borderpad=8)
    fig.update_layout(barmode="stack", hovermode="x unified", legend=dict(traceorder="reversed"),
                      margin=dict(t=30), bargap=0.22, uirevision="calendar",
                      hoverlabel=dict(namelength=-1))
    fig.update_yaxes(tickprefix="$", tickformat="~s", range=[0, totals.max() * 2.1 if totals.max() else 1])
    fig.update_xaxes(showgrid=False, fixedrange=True)
    return fig


def trend_fig(in_win):
    ts = HEALTH_TS[HEALTH_TS["CompanyId"].isin(in_win["Gsid"])]
    if ts.empty:
        return empty_fig()
    g = ts.groupby("SnapshotDate")["Health"]
    q1, med, q3 = g.quantile(0.25), g.median(), g.quantile(0.75)
    fig = go.Figure()
    for y0, y1, c, lab in [(0, 50, BRAND["error"], "At risk"), (50, 70, BRAND["warning"], "Neutral"),
                           (70, 100, BRAND["success"], "Healthy")]:
        fig.add_hrect(y0=max(y0, 20), y1=y1, fillcolor=c, opacity=0.08, line_width=0, layer="below",
                      annotation_text=lab, annotation_position="top left",
                      annotation_font=dict(size=10, color=c))
    fig.add_scatter(x=q3.index, y=q3, mode="lines", line=dict(width=0), showlegend=False, legendgroup="band",
                    hovertemplate="75th percentile %{y:.0f}<extra></extra>")
    fig.add_scatter(x=q1.index, y=q1, mode="lines", line=dict(width=0), fill="tonexty", fillcolor="rgba(36,104,237,0.16)",
                    name="Middle 50% of accounts", legendgroup="band", hovertemplate="25th percentile %{y:.0f}<extra></extra>")
    fig.add_scatter(x=med.index, y=med, mode="lines+markers", name="Median, all renewing",
                    line=dict(color=BRAND["blue"], width=3), marker=dict(size=7, line=dict(color="white", width=1.5)),
                    hovertemplate="Median %{y:.0f}<extra></extra>")
    risk_ts = ts[ts["AtRisk"]]
    if not risk_ts.empty:
        rm = risk_ts.groupby("SnapshotDate")["Health"].median()
        fig.add_scatter(x=rm.index, y=rm, mode="lines+markers", name=f"Median, at risk ({risk_ts['CompanyId'].nunique()})",
                        line=dict(color=BRAND["pink"], width=2.5, dash="dot"), marker=dict(size=6),
                        hovertemplate="At-risk median %{y:.0f}<extra></extra>")
    last = med.index[-1]
    fig.add_annotation(x=last, y=med.iloc[-1], text=f"<b>{med.iloc[-1]:.0f}</b> today", showarrow=True, ax=34, ay=-30,
                       arrowcolor=BRAND["blue"], font=dict(size=11, color=BRAND["blue"]))
    aug = "2026-08-01"
    if med.index.min() <= pd.Timestamp(aug) <= med.index.max():
        fig.add_shape(type="line", x0=aug, x1=aug, y0=0, y1=1, yref="paper", line=dict(color=BRAND["navy"], dash="dash", width=1))
        fig.add_annotation(x=aug, y=1, yref="paper", text="Mid-Market forced migration", showarrow=False,
                           xanchor="left", yanchor="top", font=dict(size=10, color=BRAND["navy"]), xshift=4, yshift=-14)
    fig.update_layout(hovermode="x unified", margin=dict(t=70), uirevision="trend",
                      legend=dict(orientation="h", y=1.1, yanchor="bottom", x=0, xanchor="left"))
    fig.update_yaxes(range=[20, 100], title="Health score", dtick=10)
    fig.update_xaxes(tickformat="%b '%y", dtick="M2", tickangle=-45, showgrid=False, rangeselector=dict(
        buttons=[dict(count=3, label="3M", step="month", stepmode="backward"),
                 dict(count=6, label="6M", step="month", stepmode="backward"), dict(step="all", label="12M")],
        x=0, y=1.02, yanchor="bottom", bgcolor="#F3F3F3", activecolor="#D4E2FC", font=dict(size=10)))
    return fig


def drivers_fig(base, driver):
    risk = base[base["AtRisk"] & (base["Driver"] != "—")]
    if risk.empty:
        return empty_fig("No at-risk accounts in this view")
    g = risk.groupby("Driver").agg(arr=("Arr", "sum"), n=("Gsid", "count"), dh=("HealthDelta", "mean"),
                                   health=("Health", "mean")).sort_values("arr")
    op = [1 if (not driver or d == driver) else 0.25 for d in g.index]
    fig = go.Figure(go.Bar(
        y=g.index, x=g["arr"], orientation="h", marker=dict(color=BRAND["blue"], opacity=op, line=dict(color="white", width=1)),
        text=[f"{money(a)} · {n} accts" for a, n in zip(g["arr"], g["n"])], textposition="outside", cliponaxis=False,
        textfont=dict(size=11, color=BRAND["text"]),
        customdata=np.c_[g["n"], g["health"], g["dh"]],
        hovertemplate="<b>%{y}</b><br>ARR at risk %{x:$,.0f}<br>%{customdata[0]} accounts · avg health %{customdata[1]:.0f}"
                      "<br>Avg 90-day change %{customdata[2]:+.1f} pts<extra></extra>"))
    top = g.index[-1]
    fig.add_annotation(x=g["arr"].iloc[-1], y=top, text="largest driver", showarrow=False, xanchor="right",
                       xshift=-6, font=dict(size=10, color="white"))
    fig.update_xaxes(range=[0, g["arr"].max() * 2.0], tickprefix="$", tickformat="~s", showgrid=True, title="ARR at risk")
    fig.update_yaxes(showgrid=False)
    fig.update_layout(bargap=0.3, margin=dict(r=10), uirevision="drivers")
    return fig


def quadrant_fig(base, sel, driver=None):
    if base.empty:
        return empty_fig()
    med = base["Arr"].median()
    fig = go.Figure()
    fig.add_vrect(x0=0, x1=50, fillcolor=BRAND["error"], opacity=0.04, line_width=0, layer="below")
    for b in BANDS:
        d = base[base["Band"] == b]
        if d.empty:
            continue
        match = (d["AtRisk"] & (d["Driver"] == driver)) if driver else pd.Series(True, index=d.index)
        fig.add_scatter(
            x=d["Health"], y=d["Arr"], mode="markers", name=b,
            marker=dict(color=BAND_COLOR[b], size=8 + 3 * d["OpenCtas"].clip(upper=4), sizemode="diameter",
                        opacity=np.where(match, 0.85, 0.15),
                        line=dict(width=[2 if r else 0.5 for r in d["AtRisk"]],
                                  color=[BRAND["navy"] if r else "white" for r in d["AtRisk"]])),
            customdata=np.c_[d["Gsid"], d["Name"], d["RenewalDate"].dt.strftime("%b %d, %Y"),
                             d["Driver"], d["CsmName"], d["OpenCtas"]],
            hovertemplate="<b>%{customdata[1]}</b><br>Health %{x:.0f} · ARR %{y:$,.0f}"
                          "<br>Renews %{customdata[2]} · CSM %{customdata[4]}"
                          "<br>Open CTAs %{customdata[5]} · Driver: %{customdata[3]}<extra></extra>",
        )
    if sel is not None and sel in set(base["Gsid"]):
        s = base[base["Gsid"] == sel].iloc[0]
        fig.add_scatter(x=[s["Health"]], y=[s["Arr"]], mode="markers", showlegend=False, hoverinfo="skip",
                        marker=dict(size=26, color="rgba(0,0,0,0)", line=dict(width=2.5, color=BRAND["blue"])))
    fig.add_vline(x=50, line=dict(color=BRAND["text_weak"], dash="dot", width=1))
    fig.add_hline(y=med, line=dict(color=BRAND["text_weak"], dash="dot", width=1))
    ymax = base["Arr"].max() * 1.6
    for x, y, t, c in [(4, ymax, "PROTECT NOW · low health, high ARR", BRAND["error"]),
                       (96, ymax, "HEALTHY CORE", BRAND["success"]),
                       (4, base["Arr"].min() * 0.75, "FIX AT SCALE · low health, low ARR", BRAND["text_weak"])]:
        fig.add_annotation(x=x, y=np.log10(y), text=t, showarrow=False, font=dict(size=10, color=c),
                           xanchor="left" if x < 50 else "right", yanchor="top" if y == ymax else "bottom")
    # label the biggest at-risk accounts
    offsets = [(46, -26), (-70, -34), (56, 28)]  # fan the labels out so neighbours don't overlap
    for (ax, ay), (_, r) in zip(offsets, base[base["AtRisk"]].nlargest(3, "Arr").iterrows()):
        fig.add_annotation(x=r["Health"], y=np.log10(r["Arr"]), text=r["Name"], showarrow=True, arrowhead=0,
                           arrowwidth=1, arrowcolor=BRAND["text_weak"], ax=ax, ay=ay,
                           font=dict(size=10, color=BRAND["navy"]), bgcolor="rgba(255,255,255,0.85)")
    fig.update_xaxes(title="Health score (scorecard)", range=[0, 100], dtick=10)
    fig.update_yaxes(title="ARR", type="log", tickprefix="$", tickformat="~s",
                     tickvals=[5e3, 1e4, 2e4, 5e4, 1e5, 2e5, 5e5, 1e6, 2e6, 5e6], minor=dict(showgrid=False),
                     range=[np.log10(base["Arr"].min() * 0.6), np.log10(ymax * 1.05)])
    fig.update_layout(margin=dict(t=30), legend=dict(itemclick=False, itemdoubleclick=False), uirevision="quadrant")
    return fig


def hist_heat_fig(in_win):
    d = SCORE_TS[SCORE_TS["CompanyId"].isin(in_win["Gsid"])]
    if d.empty:
        return empty_fig()
    piv = d.pivot_table(index="MeasureName", columns="SnapshotDate", values="Score", aggfunc="mean").reindex(MEASURES)
    xs = [pd.Timestamp(c).strftime("%b '%y") for c in piv.columns]
    ys = [f"{m} · {WEIGHTS[m]:.0%}" for m in MEASURES]
    fig = go.Figure(go.Heatmap(
        z=piv.values, x=xs, y=ys, texttemplate="%{z:.0f}", textfont=dict(size=11), xgap=2, ygap=2,
        zmin=40, zmax=90, colorscale=[[0, "#F4F7FE"], [0.5, "#7DA7F5"], [1, BRAND["navy"]]],
        colorbar=dict(title=dict(text="Avg score", side="right"), thickness=10, len=0.9),
        hovertemplate="<b>%{y}</b><br>%{x}: avg score %{z:.1f}<extra></extra>"))
    wi = int(np.nanargmin(piv.iloc[:, -1].values))
    fig.add_shape(type="rect", x0=len(xs) - 1.5, x1=len(xs) - 0.5, y0=wi - 0.5, y1=wi + 0.5, line=dict(color=BRAND["pink"], width=3))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False, side="top", tickangle=-45)
    fig.update_layout(margin=dict(t=56))
    return fig


def heatmap_fig(in_win):
    if in_win.empty:
        return empty_fig()
    rows = [s for s in SEGMENTS if s in set(in_win["Segment__gc"])]
    g = in_win.groupby("Segment__gc")
    now = g[[f"{m}_now" for m in MEASURES]].mean().reindex(rows)
    hist_prev = HIST[(HIST["SnapshotDate"] == SNAPS[-4]) & HIST["CompanyId"].isin(in_win["Gsid"])] \
        .merge(in_win[["Gsid", "Segment__gc"]], left_on="CompanyId", right_on="Gsid")
    prev = hist_prev.pivot_table(index="Segment__gc", columns="MeasureName", values="Score").reindex(
        index=rows, columns=MEASURES)
    now.columns = MEASURES
    delta = now - prev
    drop = (-delta).clip(lower=0)
    text = [[f"{now.iloc[i, j]:.0f}<br>({delta.iloc[i, j]:+.0f})" for j in range(len(MEASURES))]
            for i in range(len(rows))]
    n = g.size().reindex(rows)
    fig = go.Figure(go.Heatmap(
        z=drop.values, x=MEASURES, y=[f"{r} ({n[r]})" for r in rows], text=text, texttemplate="%{text}",
        textfont=dict(size=12), xgap=3, ygap=3, zmin=0, zmax=max(20, float(np.nanmax(drop.values))),
        colorscale=[[0, "#F4F7FE"], [0.5, BRAND["blue"]], [1, BRAND["navy"]]],
        colorbar=dict(title=dict(text="Pts lost", side="right"), thickness=10, len=0.9),
        customdata=delta.values,
        hovertemplate="<b>%{y}</b> · %{x}<br>Avg now %{text}<br>Change %{customdata:+.1f} pts<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False, side="top")
    return fig


def csm_fig(scope):
    if scope.empty:
        return empty_fig()
    piv = scope.pivot_table(index="CsmName", columns="Band", values="Gsid", aggfunc="count") \
        .reindex(columns=BANDS).fillna(0)
    piv["n"] = piv.sum(axis=1)
    piv = piv.sort_values("n")
    owners = set(piv.index)
    overdue = CTAS[CTAS["StatusName"].isin(OPEN_STATUSES) & (CTAS["DueDate"] < TODAY)
                   & CTAS["OwnerName"].isin(owners) & CTAS["CompanyId"].isin(scope["Gsid"])] \
        .groupby("OwnerName").size().reindex(piv.index, fill_value=0)
    arr = scope.groupby("CsmName")["Arr"].sum().reindex(piv.index)
    fig = go.Figure()
    for b in reversed(BANDS):
        fig.add_bar(y=piv.index, x=piv[b], name=b, orientation="h", marker_color=BAND_COLOR[b],
                    customdata=np.c_[arr.values],
                    hovertemplate=f"<b>%{{y}}</b><br>{b}: %{{x:.0f}} accounts<br>Book ARR %{{customdata[0]:$,.0f}}<extra></extra>")
    fig.add_scatter(y=piv.index, x=piv["n"], mode="text", showlegend=False, hoverinfo="skip",
                    text=[f" {int(n)} · {o} overdue" for n, o in zip(piv["n"], overdue)],
                    textposition="middle right",
                    textfont=dict(size=11, color=[BRAND["error"] if o >= 5 else BRAND["text_weak"] for o in overdue]))
    if len(piv) > 1:
        fig.add_vline(x=piv["n"].median(), line=dict(color=BRAND["text_weak"], dash="dot", width=1), layer="below")
    fig.update_layout(barmode="stack", legend=dict(traceorder="reversed"), margin=dict(t=30, r=10))
    fig.update_xaxes(range=[0, piv["n"].max() * 1.9], showgrid=False, title="Accounts in book")
    fig.update_yaxes(showgrid=False)
    return fig


# ----------------------------------------------------------------------------- callbacks
def _trig():
    try:
        return ctx.triggered_id
    except MissingCallbackContextException:  # called directly (tests)
        return None


@callback(Output("connect-drawer", "opened"), Input("open-drawer", "n_clicks"),
          State("connect-drawer", "opened"), prevent_initial_call=True)
def toggle_drawer(_, opened):
    return not opened


ARR_MAP = ACC.set_index("Gsid")["Arr"]


def _span(text, color):
    return html.Span(text, style={"color": color})


@callback(
    Output("headline", "children"), Output("headline-sub", "children"),
    Output("g-trend", "figure"), Output("g-hist-heat", "figure"), Output("g-heatmap", "figure"),
    Output("g-csm", "figure"),
    Input("f-window", "value"), Input("f-segment", "value"), Input("f-csm", "value"),
)
def update(win, segment, csm):
    scope, in_win = filter_accounts(win, segment, csm)
    end = window_end(win)
    risk = in_win[in_win["AtRisk"]]
    renew_arr, risk_arr = in_win["Arr"].sum(), risk["Arr"].sum()
    drivers = risk.loc[risk["Driver"] != "—", "Driver"].value_counts()

    if in_win.empty:
        head = ["No renewals fall in this window for the current filters"]
        sub = "Try widening the renewal window or clearing the segment / CSM filter."
    else:
        head = [_span(money(risk_arr), BRAND["error"]), " of ", _span(money(renew_arr), BRAND["blue"]),
                " renewing ARR is at risk across ", _span(f"{len(risk)} accounts", BRAND["pink"])]
        if len(drivers):
            head += [" \u2014 ", _span(drivers.index[0], "#6D4AFF"), " is the top driver"]
        sub = (f"{len(in_win)} accounts renew by {end:%b %d, %Y}, {risk_arr / renew_arr:.0%} of renewing ARR is exposed. "
               "At risk = health below 50 or an open High-priority Risk CTA."
               + (f" {drivers.iloc[0]} accounts are driven by {drivers.index[0]} "
                  f"({money(risk.loc[risk['Driver'] == drivers.index[0], 'Arr'].sum())})." if len(drivers) else ""))
    return head, sub, trend_fig(in_win), hist_heat_fig(in_win), heatmap_fig(in_win), csm_fig(scope)


@callback(
    Output("xf", "data"),
    Input("g-calendar", "clickData"), Input("g-drivers", "clickData"), Input("xf-clear", "n_clicks"),
    Input("f-window", "value"), Input("f-segment", "value"), Input("f-csm", "value"),
    State("xf", "data"),
)
def set_xf(cal, drv, _clear, _w, _s, _c, xf):
    xf = dict(xf or {})
    trig = _trig()
    if trig == "g-calendar" and cal:
        cd = cal["points"][0].get("customdata")
        if cd:
            xf["month"] = None if xf.get("month") == cd[1] else cd[1]
        return xf
    if trig == "g-drivers" and drv:
        name = drv["points"][0].get("y")
        xf["driver"] = None if xf.get("driver") == name else name
        return xf
    if trig is None:
        return xf
    return {}  # clear button or any control change resets cross-filters


@callback(
    Output("g-calendar", "figure"), Output("g-drivers", "figure"), Output("acct-grid", "rowData"),
    Output("xf-chip", "style"), Output("xf-text", "children"), Output("grid-sub", "children"),
    Input("f-window", "value"), Input("f-segment", "value"), Input("f-csm", "value"), Input("xf", "data"),
)
def update_xf(win, segment, csm, xf):
    xf = xf or {}
    month, driver = xf.get("month"), xf.get("driver")
    scope, base = base_accounts(win, segment, csm, month)
    shown = driver_filter(base, driver)

    g = shown.assign(
        RenewalDate=shown["RenewalDate"].dt.strftime("%Y-%m-%d"),
        Health=shown["Health"].round(1), HealthDelta=shown["HealthDelta"].round(1),
        _r=(~shown["AtRisk"]).astype(int),
    ).sort_values(["_r", "Arr"], ascending=[True, False])
    rows = g[["Gsid", "C360Url", "Name", "Industry", "Segment__gc", "CsmName", "Arr", "ArrPct", "RenewalDate",
              "DaysToRenewal", "Health", "HealthDelta", "WorstLabel", "OpenCtas", "OverdueCtas", "TopReason",
              "TopPriority", "Driver", "AtRisk"]].to_dict("records")

    chips = []
    if month:
        chips.append(f"Renews {pd.Timestamp(month):%b %Y}")
    if driver:
        chips.append(f"Driver: {driver}")
    style = {"display": "block"} if chips else {"display": "none"}
    n_risk = int(shown["AtRisk"].sum())
    sub = f"{len(shown)} accounts · {n_risk} at risk · click a row to dig in" if len(shown) else "No accounts match"
    return (calendar_fig(scope, win, month), drivers_fig(base, driver), rows, style, " · ".join(chips), sub)


@callback(Output("g-quadrant", "figure"),
          Input("f-window", "value"), Input("f-segment", "value"), Input("f-csm", "value"),
          Input("xf", "data"), Input("sel-company", "data"))
def update_quadrant(win, segment, csm, xf, sel):
    xf = xf or {}
    _, base = base_accounts(win, segment, csm, xf.get("month"))
    return quadrant_fig(base, sel, xf.get("driver"))


@callback(
    Output("sel-company", "data"), Output("detail-modal", "opened"),
    Input("g-quadrant", "clickData"), Input("acct-grid", "cellClicked"),
    prevent_initial_call=True,
)
def select_company(click, cell):
    trig = _trig()
    if trig == "g-quadrant" and click:
        cd = click["points"][0].get("customdata")
        return (cd[0], True) if cd else (no_update, no_update)
    if trig == "acct-grid" and cell and cell.get("colId") != "link":
        rid = cell.get("rowId")
        return (rid, True) if rid in set(ACC["Gsid"]) else (no_update, no_update)
    return no_update, no_update


@callback(Output("acct-grid", "dashGridOptions"), Input("grid-search", "value"))
def quick_filter(q):
    patch = Patch()
    patch["quickFilterText"] = q or ""
    return patch


@callback(Output("acct-grid", "exportDataAsCsv"), Input("grid-export", "n_clicks"), prevent_initial_call=True)
def export_csv(n):
    return True


def stat(label, value, sub=None, color=None):
    return dmc.Paper(radius="lg", p="sm", bg="#F3F5FB", children=dmc.Stack(gap=0, children=[
        dmc.Text(label, size="xs", c="dimmed", tt="uppercase", fw=600),
        dmc.Text(value, size="lg", fw=700, c=color or BRAND["navy"]),
        dmc.Text(sub or " ", size="xs", c="dimmed"),
    ]))


def small_multiples(gsid):
    h = HIST[HIST["CompanyId"] == gsid].pivot_table(index="SnapshotDate", columns="MeasureName", values="Score")
    health = HEALTH_TS[HEALTH_TS["CompanyId"] == gsid].set_index("SnapshotDate")["Health"]
    series = [("Overall health", health)] + [(f"{m} · {WEIGHTS[m]:.0%}", h[m]) for m in MEASURES]
    fig = make_subplots(rows=2, cols=3, subplot_titles=[s[0] for s in series], shared_yaxes=True,
                        horizontal_spacing=0.04, vertical_spacing=0.2)
    fig.update_annotations(font=dict(size=11, color=BRAND["text"]))
    for i, (name, s) in enumerate(series):
        r, c = i // 3 + 1, i % 3 + 1
        for y0, y1, col in [(0, 50, BRAND["error"]), (50, 70, BRAND["warning"]), (70, 100, BRAND["success"])]:
            fig.add_hrect(y0=y0, y1=y1, fillcolor=col, opacity=0.08, line_width=0, layer="below", row=r, col=c)
        line_col = BRAND["navy"] if i == 0 else BRAND["blue"]
        fig.add_scatter(x=s.index, y=s.values, mode="lines+markers", showlegend=False, row=r, col=c,
                        line=dict(color=line_col, width=2.5 if i == 0 else 2), marker=dict(size=4),
                        hovertemplate=f"{name.split(' · ')[0]}<br>%{{x|%b %Y}}: %{{y:.0f}}<extra></extra>")
        v = float(s.iloc[-1])
        fig.add_scatter(x=[s.index[-1]], y=[v], mode="markers+text", showlegend=False, hoverinfo="skip", row=r, col=c,
                        text=[f"{v:.0f}"], textposition="top center" if v < 80 else "bottom center",
                        textfont=dict(size=11, color=BAND_COLOR[band(v)]),
                        marker=dict(size=9, color=BAND_COLOR[band(v)], line=dict(color="white", width=1.5)))
    fig.update_yaxes(range=[0, 100], tickvals=[0, 50, 100], showgrid=False)
    fig.update_xaxes(tickformat="%b", nticks=4, showgrid=False)
    fig.update_layout(margin=dict(l=8, r=8, t=24, b=8), hovermode="closest")
    return fig


def breakdown_fig(a):
    now = np.array([a[f"{m}_now"] for m in MEASURES])
    prev_rows = HIST[(HIST["CompanyId"] == a["Gsid"]) & (HIST["SnapshotDate"] == SNAPS[-4])]
    prev = prev_rows.set_index("MeasureName")["Score"].reindex(MEASURES).values
    peers = ACC[ACC["Segment__gc"] == a["Segment__gc"]][[f"{m}_now" for m in MEASURES]].median().values
    ys = [f"{m} · {WEIGHTS[m]:.0%}" for m in MEASURES]
    fig = go.Figure()
    fig.add_bar(y=ys, x=now, orientation="h", name="Now", marker_color=[BAND_COLOR[band(v)] for v in now],
                text=[f"{v:.0f} ({v - p:+.0f})" for v, p in zip(now, prev)], textposition="outside", cliponaxis=False,
                textfont=dict(color=BRAND["text"], size=11), customdata=np.c_[prev, now - prev, peers],
                hovertemplate="<b>%{y}</b><br>Now %{x:.0f} · 90 days ago %{customdata[0]:.0f} (%{customdata[1]:+.0f})"
                              "<br>Segment median %{customdata[2]:.0f}<extra></extra>")
    fig.add_scatter(y=ys, x=prev, mode="markers", name="90 days ago",
                    marker=dict(symbol="line-ns", size=16, line=dict(width=3, color=BRAND["navy"])), hoverinfo="skip")
    fig.add_scatter(y=ys, x=peers, mode="markers", name="Segment median",
                    marker=dict(symbol="diamond-open", size=9, line=dict(width=2, color=BRAND["pink"])), hoverinfo="skip")
    fig.update_xaxes(range=[0, 118], tickvals=[0, 25, 50, 75, 100])
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_layout(bargap=0.35, margin=dict(l=8, r=8, t=30, b=8), showlegend=True,
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0, xanchor="left", font=dict(size=10)))
    return fig


@callback(Output("detail-body", "children"), Input("sel-company", "data"))
def account_detail(gsid):
    hit = ACC[ACC["Gsid"] == gsid] if gsid else ACC.iloc[0:0]
    if hit.empty:
        return dmc.Stack(justify="center", align="center", mih=200, children=[
            DashIconify(icon="tabler:click", width=36, color=BRAND["text_weak"]),
            dmc.Text("— no account selected —", size="sm", c="dimmed")])
    a = hit.iloc[0]
    days = int(a["DaysToRenewal"])
    seg = ACC[ACC["Segment__gc"] == a["Segment__gc"]]
    seg_med = seg["Health"].median()
    arr_pct = (seg["Arr"] <= a["Arr"]).mean()
    tenure = (TODAY - a["OriginalContractDate"]).days / 365.25
    band_s = a["Band"].split(" (")[0]
    band_col = {"At risk": "red", "Neutral": "yellow"}.get(band_s, "green")

    all_ctas = CTAS[CTAS["CompanyId"] == gsid].sort_values("CreatedDate", ascending=False)
    open_c = all_ctas[all_ctas["StatusName"].isin(OPEN_STATUSES)]
    overdue_n = int((open_c["DueDate"] < TODAY).sum())

    items = []
    for _, r in all_ctas.head(6).iterrows():
        is_open = r["StatusName"] in OPEN_STATUSES
        late = is_open and r["DueDate"] < TODAY
        color = "red" if late else "gsblue" if is_open else "green" if r["StatusName"] == "Closed Success" else "gray"
        icon = "tabler:alert-triangle" if r["TypeName"] == "Risk" else "tabler:trending-up" \
            if r["TypeName"] == "Expansion" else "tabler:refresh"
        items.append(dmc.TimelineItem(
            title=dmc.Group(gap=6, children=[
                dmc.Text(f"{r['ReasonName']}", size="sm", fw=600),
                dmc.Badge(r["PriorityName"], size="xs", variant="light",
                          color={"High": "red", "Medium": "yellow"}.get(r["PriorityName"], "gray")),
                dmc.Badge(r["StatusName"] + (" · overdue" if late else ""), size="xs", variant="outline",
                          color="red" if late else "gray")]),
            bullet=dmc.ThemeIcon(DashIconify(icon=icon, width=12), size=22, radius="xl", color=color, variant="filled"),
            children=dmc.Text(f"{r['Name']} · created {r['CreatedDate']:%b %d, %Y} · due {r['DueDate']:%b %d, %Y} "
                              f"· {r['OwnerName']}", size="xs", c="dimmed")))
    timeline = dmc.Timeline(active=len(items) - 1, bulletSize=22, lineWidth=2, color="gsblue", children=items) \
        if items else dmc.Text("No CTAs on record", size="sm", c="dimmed")

    open_btn = html.A(href=a["C360Url"], target="_blank", rel="noopener noreferrer", children=dmc.Button(
        "Open in Gainsight C360", color="gsblue", leftSection=DashIconify(icon="tabler:external-link", width=18)))
    cockpit_btn = html.A(href=COCKPIT_URL, target="_blank", rel="noopener noreferrer", children=dmc.Button(
        "Cockpit", variant="light", color="gsblue", leftSection=DashIconify(icon="tabler:list-check", width=18)))

    return dmc.Stack(gap="md", children=[
        dmc.Group(justify="space-between", align="flex-start", wrap="wrap", children=[
            dmc.Stack(gap=6, children=[
                dmc.Text(a["Name"], fw=700, fz=22, c=BRAND["navy"]),
                dmc.Group(gap=6, children=[
                    dmc.Badge(band_s, color=band_col, variant="filled"),
                    dmc.Badge("Renewal at risk", color="red", variant="light") if a["AtRisk"]
                    else dmc.Badge("Renewal on track", color="green", variant="light"),
                    dmc.Badge(a["Segment__gc"], variant="light"),
                    dmc.Badge(a["Stage"], variant="outline", color="gray"),
                    dmc.Badge(a["Industry"], variant="outline", color="gray"),
                    dmc.Text(f"CSM {a['CsmName']} · renews {a['RenewalDate']:%b %d, %Y}", size="xs", c="dimmed"),
                ]),
            ]),
            dmc.Group(gap="xs", children=[cockpit_btn, open_btn]),
        ]),
        dmc.SimpleGrid(cols={"base": 2, "sm": 5}, spacing="xs", children=[
            stat("ARR", money(a["Arr"]), f"top {1 - arr_pct + 1 / len(seg):.0%} of {a['Segment__gc']}"),
            stat("Renews in", f"{days} days", f"{a['RenewalDate']:%b %d, %Y}",
                 BRAND["error"] if days <= 60 else None),
            stat("Health", f"{a['Health']:.0f}", f"{a['HealthDelta']:+.0f} vs 90d · segment median {seg_med:.0f}",
                 BAND_COLOR[a["Band"]] if a["Band"] != BANDS[1] else "#B7860B"),
            stat("Customer for", f"{tenure:.1f} yrs", f"since {a['OriginalContractDate']:%b %Y}"),
            stat("Open CTAs", f"{len(open_c)}", f"{overdue_n} overdue" if overdue_n else "none overdue",
                 BRAND["error"] if overdue_n else None),
        ]),
        dmc.Text(["Primary driver: ", html.B(a["Driver"]), f" · weakest measure {a['WorstLabel'].replace(' · ', ' at ')}"],
                 size="sm", c=BRAND["error"] if a["AtRisk"] else BRAND["text"]),
        dmc.Grid(gutter="md", children=[
            dmc.GridCol(span={"base": 12, "md": 7}, children=[
                dmc.Text("Scorecard history · 12 monthly snapshots (green / yellow / red zones)", size="xs", c="dimmed", fw=600),
                dcc.Graph(figure=small_multiples(gsid), config={"displayModeBar": False}, style={"height": 300}),
            ]),
            dmc.GridCol(span={"base": 12, "md": 5}, children=[
                dmc.Text("Measure breakdown · weight, now vs 90 days ago vs segment", size="xs", c="dimmed", fw=600),
                dcc.Graph(figure=breakdown_fig(a), config={"displayModeBar": False}, style={"height": 300}),
            ]),
        ]),
        dmc.Text("CTA timeline · most recent first", size="xs", c="dimmed", fw=600),
        timeline,
        dmc.Group(justify="flex-end", children=[cockpit_btn, open_btn]),
    ])


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 8067)))  # 8050 + app number
