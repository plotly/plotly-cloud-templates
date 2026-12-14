"""Marketing ROI & Email Health for HubSpot Marketing Hub — a Plotly Dash demo on synthetic data.

Business question: which campaigns and channels actually generate pipeline, and is our email
program healthy?

Run:  python app.py  →  http://127.0.0.1:8119
"""

import math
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

# Deep links into HubSpot (real record URL patterns; the portal id is a placeholder)
HUBSPOT_PORTAL_ID = os.environ.get("HUBSPOT_PORTAL_ID", "1234567")
HS_APP = "https://app.hubspot.com"
CONTACT_URL = HS_APP + "/contacts/{portal}/record/0-1/{id}"
DEAL_URL = HS_APP + "/contacts/{portal}/record/0-3/{id}"
CAMPAIGNS_URL = HS_APP + f"/marketing/{HUBSPOT_PORTAL_ID}/campaigns"  # campaigns tool root (no per-record pattern used)


def contact_url(i):
    return CONTACT_URL.format(portal=HUBSPOT_PORTAL_ID, id=i)


def deal_url(i):
    return DEAL_URL.format(portal=HUBSPOT_PORTAL_ID, id=i)


# ----------------------------------------------------------------------------- brand
BRAND = {
    "orange": "#FF5C35",      # HubSpot brand orange
    "orange_dark": "#E04A24",
    "dark": "#213343",        # HubSpot dark navy (global nav)
    "bg": "#F5F8FA",
    "border": "#CBD6E2",
    "text": "#33475B",
    "text_weak": "#516F90",
    "teal": "#00BDA5",
    "blue": "#0091AE",
    "marigold": "#F5C26B",
    "gray": "#B6C7D6",
    "success": "#00A38D",
    "error": "#F2545B",
}
FONT = '"DM Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif'
HFONT = '"Outfit", "DM Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif'

pio.templates["hubspot"] = go.layout.Template(
    layout=dict(
        font=dict(family=FONT, size=12, color="#4A3F45"),
        colorway=[BRAND["orange"], "#7C6CF0", BRAND["teal"], "#FF8FAB", BRAND["marigold"]],
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=8, r=16, t=8, b=8),
        xaxis=dict(showgrid=False, linecolor="rgba(45,62,80,0.18)", linewidth=2, zeroline=False, automargin=True,
                   ticks=""),
        yaxis=dict(gridcolor="rgba(255,92,53,0.12)", gridwidth=1, griddash="dot", zeroline=False,
                   linecolor="rgba(0,0,0,0)", automargin=True),
        hoverlabel=dict(bgcolor="#2D3E50", bordercolor="#2D3E50", font=dict(family=HFONT, size=15, color="white")),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="right", x=1, title=None),
        bargap=0.28,
        barcornerradius=8,
    ),
    data=dict(scatter=[go.Scatter(line=dict(width=3.5))]),
)
pio.templates.default = "plotly_white+hubspot"

# hs_analytics_source → display group (≤ 5 colors + gray for the long tail)
SOURCE_GROUP = {
    "ORGANIC_SEARCH": "Organic search",
    "PAID_SOCIAL": "Paid social",
    "PAID_SEARCH": "Paid search",
    "OFFLINE": "Offline (webinars, events)",
    "EMAIL_MARKETING": "Email marketing",
}
OTHER = "Other (direct, referral, social)"
GROUPS = list(SOURCE_GROUP.values()) + [OTHER]
GROUP_COLOR = dict(zip(GROUPS, [BRAND["teal"], BRAND["orange"], BRAND["blue"], BRAND["dark"],
                                BRAND["marigold"], BRAND["gray"]]))
LIST_COLOR = {
    "Promotions – All Subscribers": BRAND["orange"],
    "Monthly Newsletter": BRAND["dark"],
    "Product Updates": BRAND["blue"],
    "Webinar Invitations": BRAND["teal"],
    "Trial Nurture": BRAND["gray"],
}
STAGES = ["Contacts", "MQL", "SQL", "Deal", "Won"]


# ----------------------------------------------------------------------------- data
def _ts(s: pd.Series) -> pd.Series:
    """HubSpot returns ISO-8601 UTC strings; make them naive UTC timestamps."""
    return pd.to_datetime(s, utc=True).dt.tz_localize(None)


def load_data():
    """Return (campaigns, contacts, deals, emails) DataFrames.

    Today this reads the synthetic CSVs in ./data. To go live, replace the read_csv calls with the
    HubSpot API — the column names already match HubSpot properties:

        from hubspot import HubSpot
        hs = HubSpot(access_token=os.environ["HUBSPOT_ACCESS_TOKEN"])
        props = ["createdate", "hs_analytics_source", "hs_analytics_source_data_1", "lifecyclestage",
                 "hs_lifecyclestage_marketingqualifiedlead_date", "hs_lifecyclestage_salesqualifiedlead_date",
                 "hs_analytics_first_touch_converting_campaign"]
        contacts = pd.DataFrame([{"hs_object_id": c.id, **c.properties}
                                 for c in hs.crm.contacts.get_all(properties=props)])
        deals = hs.crm.deals.get_all(properties=["dealname", "amount", "dealstage", "pipeline",
                                                 "createdate", "closedate", "hs_analytics_source"],
                                     associations=["contacts"])
        # campaigns: GET /marketing/v3/campaigns (+ properties=hs_name,hs_start_date,…)
        # emails:    GET /marketing/v3/emails?includeStats=true  → stats.counters per email
    `campaign_type`/`primary_source` (campaigns) and `contact_list` (emails) are labels you would
    keep in your own mapping or a custom property.
    """
    campaigns = pd.read_csv(DATA_DIR / "campaigns.csv", parse_dates=["hs_start_date", "hs_end_date"])
    contacts = pd.read_csv(DATA_DIR / "contacts.csv", dtype={"hs_analytics_first_touch_converting_campaign": str})
    deals = pd.read_csv(DATA_DIR / "deals.csv")
    emails = pd.read_csv(DATA_DIR / "emails.csv", dtype={"campaign": str})

    for col in ["createdate", "hs_lifecyclestage_marketingqualifiedlead_date",
                "hs_lifecyclestage_salesqualifiedlead_date"]:
        contacts[col] = _ts(contacts[col])
    contacts["campaign_id"] = contacts["hs_analytics_first_touch_converting_campaign"].fillna("")
    contacts["group"] = contacts["hs_analytics_source"].map(SOURCE_GROUP).fillna(OTHER)
    contacts["is_mql"] = contacts["hs_lifecyclestage_marketingqualifiedlead_date"].notna()
    contacts["is_sql"] = contacts["hs_lifecyclestage_salesqualifiedlead_date"].notna()

    deals["createdate"] = _ts(deals["createdate"])
    deals["closedate"] = _ts(deals["closedate"])
    deals["is_won"] = deals["dealstage"].eq("closedwon")
    deals = deals.merge(
        contacts[["hs_object_id", "createdate", "campaign_id", "group"]].rename(
            columns={"hs_object_id": "associated_contact_id", "createdate": "contact_createdate"}),
        on="associated_contact_id", how="left",
    )
    # per-contact deal rollup for the funnel
    per_contact = deals.groupby("associated_contact_id").agg(n_deals=("amount", "size"), won=("is_won", "any"))
    contacts = contacts.merge(per_contact, left_on="hs_object_id", right_index=True, how="left")
    contacts["has_deal"] = contacts["n_deals"].fillna(0) > 0
    contacts["is_won"] = contacts["won"].fillna(False).astype(bool)

    campaigns["group"] = campaigns["primary_source"].map(SOURCE_GROUP).fillna(OTHER)
    emails["publishDate"] = _ts(emails["publishDate"])
    return campaigns, contacts, deals, emails


CAMPAIGNS, CONTACTS, DEALS, EMAILS = load_data()
CAMP_BY_ID = CAMPAIGNS.set_index("hs_object_id")

PERIODS = {
    "all": "Since Jan 2025",
    "12m": "Last 12 months",
    "2026": "2026 YTD",
    "2025": "2025",
}


def period_bounds(period):
    """Return (start, end, prev_start, prev_end); prev_* is None when no comparable period exists."""
    if period == "12m":
        start = TODAY - pd.DateOffset(years=1)
        return start, TODAY, start - pd.DateOffset(years=1), start
    if period == "2026":
        return pd.Timestamp("2026-01-01"), TODAY, pd.Timestamp("2025-01-01"), TODAY - pd.DateOffset(years=1)
    if period == "2025":
        return pd.Timestamp("2025-01-01"), pd.Timestamp("2026-01-01"), None, None
    return pd.Timestamp("2025-01-01"), TODAY, None, None


def money(v: float) -> str:
    if v is None or pd.isna(v):
        return "—"
    if abs(v) >= 1e6:
        return f"${v / 1e6:,.1f}M"
    if abs(v) >= 1e3:
        return f"${v / 1e3:,.0f}K"
    return f"${v:,.0f}"


def filter_contacts(start, end, groups):
    c = CONTACTS[(CONTACTS["createdate"] >= start) & (CONTACTS["createdate"] < end)]
    return c[c["group"].isin(groups)] if groups else c


def filter_deals(contacts):
    return DEALS[DEALS["associated_contact_id"].isin(contacts["hs_object_id"])]


def prorated_spend(start, end) -> pd.Series:
    """Campaign spend (hs_spend_items_sum_amount) spread evenly over the days the campaign has run."""
    s = CAMPAIGNS["hs_start_date"]
    e = CAMPAIGNS["hs_end_date"].clip(upper=TODAY)
    run_days = (e - s).dt.days.clip(lower=1)
    overlap = (np.minimum(e, end) - np.maximum(s, start)).dt.days.clip(lower=0)
    return pd.Series(CAMPAIGNS["hs_spend_items_sum_amount"].to_numpy() * overlap.to_numpy() / run_days.to_numpy(),
                     index=CAMPAIGNS["hs_object_id"])


def campaign_stats(start, end, groups) -> pd.DataFrame:
    c = filter_contacts(start, end, groups)
    c = c[c["campaign_id"] != ""]
    d = filter_deals(c)
    camps = CAMPAIGNS if not groups else CAMPAIGNS[CAMPAIGNS["group"].isin(groups)]
    st = camps.set_index("hs_object_id")[["hs_name", "campaign_type", "group", "hs_campaign_status",
                                         "hs_budget_items_sum_amount", "hs_spend_items_sum_amount"]].copy()
    st["spend"] = prorated_spend(start, end).reindex(st.index)
    st["contacts"] = c.groupby("campaign_id").size().reindex(st.index).fillna(0)
    st["mqls"] = c.groupby("campaign_id")["is_mql"].sum().reindex(st.index).fillna(0)
    st["deals"] = d.groupby("campaign_id").size().reindex(st.index).fillna(0)
    st["pipeline"] = d.groupby("campaign_id")["amount"].sum().reindex(st.index).fillna(0)
    st["won"] = d[d["is_won"]].groupby("campaign_id")["amount"].sum().reindex(st.index).fillna(0)
    st = st[(st["contacts"] > 0) | (st["spend"] > 0)]
    st["roi"] = st["pipeline"] / st["spend"].where(st["spend"] > 0)
    return st


# ----------------------------------------------------------------------------- UI pieces
def info(text):
    return dmc.Tooltip(label=text, multiline=True, w=280, withArrow=True, position="bottom-start",
                       children=DashIconify(icon="tabler:info-circle", width=15, color=BRAND["text_weak"],
                                            className="hs-info"))


def card(title, children, subtitle=None, tip=None, eyebrow="", tone="", **kw):
    return html.Div(className=f"tile {tone}".strip(), children=[
        html.Div(className="tile-head", children=[
            html.Div([
                html.Div([html.Span(className="dot"), eyebrow], className="eyebrow") if eyebrow else None,
                html.Div([html.Span(title, className="tile-title"), info(tip) if tip else None],
                         className="tile-title-row"),
                html.Div(subtitle, className="tile-sub") if subtitle else None,
            ]),
        ]),
        children,
    ])


def kpi(id_, label, icon, tip):
    return html.Div(className="kpi-glass", children=[
        html.Div(className="kpi-top", children=[
            html.Span(label, className="kpi-label"), info(tip),
            html.Span(DashIconify(icon=icon, width=18), className="kpi-chip"),
        ]),
        html.Div(id=f"{id_}-value", className="kpi-value"),
        html.Div(id=f"{id_}-sub"),
        dcc.Graph(id=f"{id_}-spark", config={"displayModeBar": False, "staticPlot": True},
                  style={"height": 34}),
    ])


def graph(id_, height=300):
    return dcc.Loading(color=BRAND["orange"], delay_show=400, type="circle",
                       children=dcc.Graph(id=id_, config={"displayModeBar": False}, style={"height": height}))


def code(snippet, lang="python"):
    return dmc.CodeHighlight(code=snippet.strip(), language=lang, withCopyButton=True, mt="xs")


def section(value, icon, title, *body):
    return dmc.AccordionItem(value=value, children=[
        dmc.AccordionControl(title, icon=DashIconify(icon=icon, width=18, color=BRAND["orange"])),
        dmc.AccordionPanel(list(body)),
    ])


P = lambda text: dmc.Text(text, size="sm", mb=6)  # noqa: E731
LI = lambda *items: dmc.List(size="sm", spacing=4, mb="xs", children=[dmc.ListItem(i) for i in items])  # noqa: E731

CONNECT_DRAWER = dmc.Drawer(
    id="connect-drawer",
    position="right",
    size=560,
    padding="lg",
    title=dmc.Group(gap="xs", children=[
        html.Img(src="/assets/hubspot-logo-color.svg", alt="HubSpot", height=24),
        dmc.Text("Connect Dash to HubSpot", fw=600, size="lg"),
    ]),
    children=[
        dmc.Text(
            "This demo reads synthetic CSVs whose columns use real HubSpot property names (contacts, deals, "
            "campaigns, marketing email statistics). Swap load_data() in app.py for any option below and the "
            "rest of the app works unchanged.",
            size="sm", c="dimmed", mb="md",
        ),
        dmc.Accordion(
            multiple=True, value=["prereq", "sdk"], variant="separated", radius="md",
            children=[
                section("prereq", "tabler:list-check", "1 · What you need",
                    LI(
                        "A HubSpot account with Marketing Hub. The Campaigns API is documented for Marketing Hub "
                        "Professional and above; contacts, deals and marketing-email reads work on lower tiers.",
                        "An app with private distribution and static auth (an access token for your own account). "
                        "Build it on the developer platform: hs project create --distribution private --auth static.",
                        "Note: as of October 26, 2026, HubSpot no longer allows new legacy private apps. Existing "
                        "legacy private-app tokens keep working, and HubSpot publishes a migration guide.",
                        "Read-only scopes: crm.objects.contacts.read, crm.objects.deals.read, "
                        "marketing.campaigns.read (+ marketing.campaigns.revenue.read for attributed revenue), "
                        "and content (or marketing.email.read) for marketing email statistics.",
                        "Base URL: https://api.hubapi.com. Send the token as Authorization: Bearer <token>.",
                    ),
                ),
                section("sdk", "tabler:brand-python", "2 · Python SDK (hubspot-api-client)",
                    P("HubSpot's official client: pip install hubspot-api-client. get_all() pages through "
                      "every record. Use the CRM search API for filtered pulls."),
                    code('''
import os
import pandas as pd
from hubspot import HubSpot
from hubspot.crm.contacts import PublicObjectSearchRequest

hs = HubSpot(access_token=os.environ["HUBSPOT_ACCESS_TOKEN"])

# Contacts created since Jan 2025, with original source + lifecycle dates
req = PublicObjectSearchRequest(
    filter_groups=[{"filters": [{
        "propertyName": "createdate", "operator": "GTE",
        "value": "2025-01-01T00:00:00Z"}]}],
    properties=["createdate", "hs_analytics_source",
                "hs_analytics_source_data_1", "lifecyclestage",
                "hs_lifecyclestage_marketingqualifiedlead_date",
                "hs_analytics_first_touch_converting_campaign"],
    limit=100,
)
rows, after = [], None
while True:
    req.after = after
    page = hs.crm.contacts.search_api.do_search(
        public_object_search_request=req)
    rows += [{"hs_object_id": r.id, **r.properties} for r in page.results]
    if not page.paging:
        break
    after = page.paging.next.after
contacts = pd.DataFrame(rows)

# Deals + their associated contacts (for source attribution)
deals = hs.crm.deals.get_all(
    properties=["dealname", "amount", "dealstage", "closedate",
                "hs_analytics_source"],
    associations=["contacts"])
'''),
                ),
                section("rest", "tabler:api", "3 · Campaigns & email statistics (REST)",
                    P("The marketing endpoints are plain REST. The SDK can also call them generically, but "
                      "requests is the clearest option:"),
                    code('''
import os, requests, pandas as pd

API = "https://api.hubapi.com"
H = {"Authorization": f"Bearer {os.environ['HUBSPOT_ACCESS_TOKEN']}"}

# Campaigns: name, dates, budget and spend totals
props = ("hs_name,hs_start_date,hs_end_date,hs_campaign_status,"
         "hs_budget_items_sum_amount,hs_spend_items_sum_amount")
r = requests.get(f"{API}/marketing/v3/campaigns",
                 headers=H, params={"properties": props, "limit": 100})
campaigns = pd.json_normalize(r.json()["results"])

# Marketing emails with their statistics (cursor paging via paging.next.after)
params = {"includeStats": "true", "publishedAfter": "2025-01-01T00:00:00Z",
          "limit": 100}
r = requests.get(f"{API}/marketing/v3/emails", headers=H, params=params)
emails = pd.json_normalize(r.json()["results"])   # stats.counters.sent, ...

# Aggregates for a time window, or a weekly histogram
requests.get(f"{API}/marketing/v3/emails/statistics/list", headers=H,
             params={"startTimestamp": "2026-01-01T00:00:00Z",
                     "endTimestamp": "2026-11-10T00:00:00Z"})
requests.get(f"{API}/marketing/v3/emails/statistics/histogram", headers=H,
             params={"interval": "WEEK",
                     "startTimestamp": "2026-01-01T00:00:00Z",
                     "endTimestamp": "2026-11-10T00:00:00Z"})
'''),
                    P("HubSpot now also publishes date-versioned paths (e.g. /marketing/campaigns/2026-09). "
                      "The /v3/ paths above are listed under 'legacy' in the API reference but are still "
                      "documented. Email statistics come back as counters (sent, delivered, open, click…) "
                      "and ratios (openratio, clickratio…). Check the exact counter keys returned in your account."),
                ),
                section("warehouse", "tabler:database", "4 · Via Snowflake or ETL",
                    LI(
                        "HubSpot's Snowflake Data Share (Data Hub Enterprise, formerly Operations Hub Enterprise) "
                        "shares your HubSpot data straight into your Snowflake account, with no pipeline to run.",
                        "Two schemas: V2_LIVE (secure views, refreshed about every 15 min) and V2_DAILY "
                        "(tables, refreshed daily). Objects are keyed by objectTypeId (0-1 contacts, 0-3 deals).",
                        "Alternatives: ELT connectors such as Fivetran or Airbyte with a HubSpot source.",
                    ),
                    code('''
import snowflake.connector, pandas as pd
conn = snowflake.connector.connect(**snowflake_creds)   # from env / secrets
contacts = pd.read_sql("""
    SELECT objectId,
           properties:createdate::timestamp           AS createdate,
           properties:hs_analytics_source::string     AS hs_analytics_source,
           properties:lifecyclestage::string          AS lifecyclestage
    FROM <share_db>.V2_DAILY.OBJECT_WITH_OBJECT_PROPERTIES
    WHERE objectTypeId = '0-1'
""", conn)
'''),
                ),
                section("secrets", "tabler:key", "5 · Credentials, rate limits & caching",
                    LI(
                        "Keep the token out of code: read HUBSPOT_ACCESS_TOKEN from the environment. On Dash "
                        "Enterprise or Plotly Cloud, store it as an app secret.",
                        "Request only read scopes and rotate the token periodically.",
                        "Privately distributed apps get 100 requests / 10 s and 250K / day (Free, Starter), or "
                        "190 / 10 s with 625K / day (Professional) or 1M / day (Enterprise). Going over returns "
                        "HTTP 429. The CRM search endpoints have their own, lower per-second limit.",
                        "Marketing data changes slowly, so cache the pulls (e.g. flask-caching, 15–60 min) "
                        "instead of calling HubSpot from every callback.",
                    ),
                    code('''
# .env  (local only — keep it in .gitignore)
HUBSPOT_ACCESS_TOKEN=pat-na1-...
''', lang="bash"),
                ),
                section("webhooks", "tabler:webhook", "6 · Webhooks & embedding in HubSpot",
                    LI(
                        "Webhooks: subscribe to contact.creation or contact.propertyChange (e.g. lifecyclestage) "
                        "and refresh your cache when HubSpot POSTs an event. Each request carries a signature "
                        "header to verify, and can batch up to 100 events.",
                        "For private/static-auth apps, webhook subscriptions are set in the app's configuration "
                        "rather than through the webhooks API.",
                        "Embedding: build a UI extension (app card) for CRM record pages on the developer "
                        "platform. It is a React component. It can call your Dash backend with hubspot.fetch(), "
                        "or open the Dash app in a modal with the openIframeModal action.",
                    ),
                ),
                section("docs", "tabler:book", "7 · Docs & references",
                    dmc.Stack(gap=4, children=[
                        dmc.Anchor(t, href=h, target="_blank", size="sm") for t, h in [
                            ("hubspot-api-client (GitHub)", "https://github.com/HubSpot/hubspot-api-python"),
                            ("hubspot-api-client (PyPI)", "https://pypi.org/project/hubspot-api-client/"),
                            ("Legacy private apps & migration", "https://developers.hubspot.com/docs/apps/legacy-apps/private-apps/overview"),
                            ("CRM search API", "https://developers.hubspot.com/docs/api/crm/search"),
                            ("Campaigns API", "https://developers.hubspot.com/docs/api/marketing/campaigns"),
                            ("Marketing email statistics", "https://developers.hubspot.com/docs/api-reference/legacy/marketing/marketing-emails/statistics/get-statistics"),
                            ("API usage guidelines & limits", "https://developers.hubspot.com/docs/developer-tooling/platform/usage-guidelines"),
                            ("Query HubSpot data in Snowflake", "https://knowledge.hubspot.com/reports/query-hubspot-data-in-snowflake"),
                            ("Webhooks", "https://developers.hubspot.com/docs/api-reference/latest/webhooks/guide"),
                            ("UI extensions (app cards)", "https://developers.hubspot.com/docs/apps/developer-platform/add-features/ui-extensions/overview"),
                            ("Dash Enterprise", "https://plotly.com/dash/"),
                        ]
                    ]),
                ),
            ],
        ),
    ],
)

HERO = html.Div(className="hero", children=[
    html.Div(className="hero-inner", children=[
        html.Div(className="hero-top", children=[
            html.Img(src="/assets/hubspot-logo.svg", alt="HubSpot", height=34, className="hero-logo"),
            html.Div(className="hero-btns", children=[
                html.Span("Synthetic data", className="hero-badge"),
                dmc.Button("Connect HubSpot", id="open-drawer", className="btn-solid", radius="xl", size="sm",
                           leftSection=DashIconify(icon="tabler:plug-connected", width=18)),
                *header_buttons("hubspot-marketing-roi", className="hero-glass"),
            ]),
        ]),
        html.Div(className="hero-copy", children=[
            html.Div("Marketing ROI & email health", className="hero-eyebrow"),
            html.H1("Which campaigns actually pay off?", className="hero-h1"),
            html.P("Spend, pipeline and inbox health for every HubSpot campaign, in one colorful view. "
                   "Last synced Nov 10, 2026 · 08:00 UTC.", className="hero-sub"),
        ]),
        html.Div(className="hero-filters", children=[
            html.Div(className="chip-group", children=[
                html.Span("Contacts created", className="chip-label"),
                dmc.SegmentedControl(id="f-period", value="all", radius="xl", className="pill-seg",
                                     data=[{"value": k, "label": v} for k, v in PERIODS.items()]),
            ]),
            html.Div(className="chip-group", children=[
                html.Span("Source", className="chip-label"),
                dmc.MultiSelect(id="f-source", placeholder="All sources", clearable=True, radius="xl",
                                className="pill-select",
                                data=[{"value": g, "label": g} for g in GROUPS], w=320, maxDropdownHeight=260),
            ]),
        ]),
        html.Div(className="kpi-row", children=[
            kpi("k-contacts", "New contacts", "tabler:user-plus",
                "Contacts with createdate in the period. Sparkline = contacts per month."),
            kpi("k-mql", "MQLs", "tabler:flame",
                "Contacts with a hs_lifecyclestage_marketingqualifiedlead_date. Sparkline = MQLs per contact-creation month."),
            kpi("k-pipe", "Sourced pipeline", "tabler:chart-funnel",
                "Amount of all deals associated with the contacts created in the period."),
            kpi("k-won", "Closed won", "tabler:trophy",
                "Sourced deals with dealstage = closedwon."),
            kpi("k-unsub", "Email unsubscribe rate", "tabler:mail-off",
                "Unsubscribed / delivered for marketing emails published in the period. Sparkline = monthly rate."),
        ]),
    ]),
])

FOOTER = html.Div(className="footer", children=[
    html.Div("Synthetic demo data · not affiliated with or endorsed by HubSpot, Inc."),
    html.Div("Built with Plotly Dash", className="footer-sub"),
])

# ----------------------------------------------------------------------------- campaign grid
def _money_fmt(field_expr="params.value"):
    return {"function": f"{field_expr} == null ? '' : d3.format('$,.0f')({field_expr})"}


def _num_fmt(field_expr="params.value"):
    return {"function": f"{field_expr} == null ? '' : d3.format(',.0f')({field_expr})"}


CAMPAIGN_COLS = [
    {"headerName": "", "field": "url", "colId": "open", "headerTooltip": "Open the campaigns tool in HubSpot",
     "cellRenderer": "OpenLink", "width": 52, "pinned": "left", "sortable": False, "filter": False,
     "resizable": False, "suppressMovable": True},
    {"headerName": "Campaign", "children": [
        {"headerName": "Name", "field": "hs_name", "pinned": "left", "width": 260, "tooltipField": "hs_name",
         "cellStyle": {"fontWeight": 600, "color": BRAND["dark"]}},
        {"headerName": "Type", "field": "campaign_type", "width": 120},
        {"headerName": "Source", "field": "group_short", "width": 150, "cellRenderer": "SourceDot",
         "columnGroupShow": "open", "headerTooltip": "Original-source group of the campaign (hs_analytics_source)"},
        {"headerName": "Status", "field": "status", "width": 120, "cellRenderer": "StatusPill",
         "headerTooltip": "hs_campaign_status"},
        {"headerName": "Start", "field": "hs_start_date", "width": 115, "columnGroupShow": "open"},
        {"headerName": "End", "field": "hs_end_date", "width": 115, "columnGroupShow": "open"},
    ]},
    {"headerName": "Budget", "children": [
        {"headerName": "Budget", "field": "budget", "type": "rightAligned", "width": 110,
         "valueFormatter": _money_fmt(), "columnGroupShow": "open",
         "headerTooltip": "hs_budget_items_sum_amount"},
        {"headerName": "Spend to date", "field": "spend_total", "type": "rightAligned", "width": 130,
         "valueFormatter": _money_fmt(), "headerTooltip": "hs_spend_items_sum_amount"},
        {"headerName": "% spent", "field": "pct_spent", "type": "rightAligned", "width": 120,
         "valueFormatter": {"function": "params.value == null ? '' : d3.format('.0f')(params.value) + '%'"},
         "cellStyle": {"function": "dagfuncs.pctBar(params, 'rgba(255,92,53,0.28)')"},
         "headerTooltip": "Spend to date as a share of budget"},
    ]},
    {"headerName": "Funnel (first-touch contacts in period)", "children": [
        {"headerName": "Contacts", "field": "contacts", "type": "rightAligned", "width": 105,
         "valueFormatter": _num_fmt()},
        {"headerName": "MQLs", "field": "mqls", "type": "rightAligned", "width": 90, "valueFormatter": _num_fmt(),
         "columnGroupShow": "open"},
        {"headerName": "SQLs", "field": "sqls", "type": "rightAligned", "width": 90, "valueFormatter": _num_fmt(),
         "columnGroupShow": "open"},
        {"headerName": "Deals", "field": "deals", "type": "rightAligned", "width": 90, "valueFormatter": _num_fmt()},
        {"headerName": "Contact → deal", "field": "conv", "type": "rightAligned", "width": 135,
         "valueFormatter": {"function": "params.value == null ? '' : d3.format('.1f')(params.value) + '%'"},
         "cellStyle": {"function": "dagfuncs.pctBar(params, 'rgba(0,189,165,0.30)', 20)"},
         "headerTooltip": "Share of campaign contacts that have an associated deal"},
    ]},
    {"headerName": "Revenue", "children": [
        {"headerName": "Sourced pipeline", "field": "pipeline", "type": "rightAligned", "width": 140,
         "valueFormatter": _money_fmt(), "headerTooltip": "Amount of all deals from the campaign's contacts"},
        {"headerName": "Closed won", "field": "won", "type": "rightAligned", "width": 120,
         "valueFormatter": _money_fmt(), "columnGroupShow": "open"},
        {"headerName": "Pipeline per $1", "field": "roi", "type": "rightAligned", "width": 135,
         "valueFormatter": {"function": "params.value == null ? '—' : d3.format('.1f')(params.value) + '×'"},
         "cellClassRules": {"hs-roi-good": "params.data.roi_flag > 0", "hs-roi-bad": "params.data.roi_flag < 0"},
         "headerTooltip": "Sourced pipeline / prorated spend. Green = 2× the campaign median or better, "
                          "red = under half the median."},
    ]},
]
GRID_OPTS = {
    "animateRows": True, "rowHeight": 44, "tooltipShowDelay": 300, "suppressCellFocus": True,
    "rowClassRules": {"hs-row-sel": "params.data.is_sel"}, "quickFilterText": "",
}

THEME = {
    "primaryColor": "hsorange",
    "primaryShade": 6,
    "fontFamily": FONT,
    "headings": {"fontFamily": HFONT},
    "defaultRadius": "lg",
    "colors": {
        "hsorange": ["#FFF1EC", "#FFE0D6", "#FFC2AD", "#FFA284", "#FF8462", "#FF6E4B",
                     "#FF5C35", "#E04A24", "#B93A1A", "#8F2B11"],
    },
}

app = Dash(__name__, title="Marketing ROI · HubSpot",
           external_stylesheets=["https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Outfit:wght@500;600;700;800&display=swap"])
server = app.server

GRID_CARD = html.Div(className="tile tile-wide", children=[
    html.Div(className="tile-head tile-head-row", children=[
        html.Div([
            html.Div([html.Span(className="dot"), "Every campaign"], className="eyebrow"),
            html.Div([
                html.Span("Campaign performance", className="tile-title"),
                info("One row per HubSpot campaign with first-touch contacts in the period. Expand the group "
                     "headers for more columns. Click a row to dig into the campaign; the arrow opens HubSpot."),
            ], className="tile-title-row"),
            html.Div(id="grid-sub", className="tile-sub"),
        ]),
        dmc.Group(gap="xs", children=[
            dmc.Badge(id="grid-chip", color="hsorange", variant="light", size="lg", style={"display": "none"},
                      rightSection=dmc.ActionIcon(DashIconify(icon="tabler:x", width=12), id="clear-group",
                                                  size="xs", variant="transparent", color="hsorange")),
            dmc.TextInput(id="grid-search", placeholder="Quick filter…", w=200, size="xs", radius="xl",
                          leftSection=DashIconify(icon="tabler:search", width=14)),
            dmc.Button("Export CSV", id="grid-export", size="xs", variant="light", color="hsorange", radius="xl",
                       leftSection=DashIconify(icon="tabler:download", width=14)),
        ]),
    ]),
    dag.AgGrid(
        id="g-camp", columnDefs=split_pinned(CAMPAIGN_COLS), rowData=[], dashGridOptions=GRID_OPTS,
        defaultColDef={"resizable": True, "sortable": True, "filter": True},
        getRowId="params.data.id", className="ag-theme-quartz hs-grid", style={"height": 572},
    ),
])

CAMPAIGN_MODAL = dmc.Modal(id="campaign-modal", size="xl", opened=False, centered=True, padding="lg",
                           title=dmc.Text("Campaign detail", fw=600), children=html.Div(id="campaign-modal-body"))

app.layout = dmc.MantineProvider(theme=THEME, forceColorScheme="light", children=[
    HERO,
    CONNECT_DRAWER,
    CAMPAIGN_MODAL,
    dcc.Store(id="sel-campaign"),
    dcc.Store(id="sel-group"),
    html.Div(className="bento", children=[
        html.Div(className="span-8", children=card(
            "Campaign ROI: spend vs sourced pipeline", graph("g-roi", 440),
            "Bubble size = first-touch contacts · dashed lines = medians · click a campaign for details",
            eyebrow="Return on spend",
            tip="x = hs_spend_items_sum_amount prorated to the period; y = amount of deals from the "
                "campaign's first-touch contacts. Below the diagonal, pipeline is smaller than spend.")),
        html.Div(className="span-4", children=html.Div(className="tile tone-peach", children=[
            html.Div(id="campaign-detail")])),
        html.Div(className="span-12", children=GRID_CARD),
        html.Div(className="span-5", children=card(
            "Funnel by original source", graph("g-funnel", 420),
            "Contacts created in the period → MQL → SQL → deal → won · % of previous stage",
            eyebrow="Funnel", tone="tone-lavender",
            tip="Lifecycle stage dates come from the contact's hs_lifecyclestage_*_date properties; deals "
                "from the contact's associations.")),
        html.Div(className="span-7", children=card(
            "New contacts per month by original source", graph("g-area", 420),
            "Complete months only · stacked · use the range buttons to zoom",
            eyebrow="Growth", tone="tone-mint",
            tip="hs_analytics_source grouped into five channels plus a long tail.")),
        html.Div(className="span-4", children=card(
            "Attribution: pipeline and wins by source", graph("g-attr", 360),
            "Click a bar to filter the campaign table · click again to clear",
            eyebrow="Attribution", tone="tone-peach",
            tip="Sourced pipeline = amount of all deals from contacts whose original source is the channel; "
                "closed won is the dealstage = closedwon part of it.")),
        html.Div(className="span-8", children=card(
            "Email engagement: opens vs clicks per send", graph("g-escatter", 360),
            "One dot per marketing email · bubble size = sends · dashed lines = program average",
            eyebrow="Inbox",
            tip="Open and click rates are open / delivered and click / delivered from the email statistics "
                "counters. Not filtered by source.")),
        html.Div(className="span-8", children=card(
            "Email click rate by send month and list", graph("g-heat", 300),
            "Clicks / delivered · marketing emails published in the period (not filtered by source)",
            eyebrow="Engagement", tone="tone-mint",
            tip="Dotted lines mark when the Promotions list cadence went from 1 to 2 and then 3 sends a week.")),
        html.Div(className="span-4", children=card(
            "Send frequency vs unsubscribes", graph("g-fatigue", 300),
            "One dot per list per month",
            eyebrow="List fatigue", tone="tone-lavender",
            tip="More sends per week on the Promotions list goes with a higher unsubscribe rate.")),
    ]),
    FOOTER,
])
add_why_plotly(app, "hubspot-marketing-roi", floating=False)


# ----------------------------------------------------------------------------- callbacks
@callback(Output("connect-drawer", "opened"), Input("open-drawer", "n_clicks"),
          State("connect-drawer", "opened"), prevent_initial_call=True)
def toggle_drawer(_, opened):
    return not opened


def empty_fig(msg="No data for this selection"):
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(color=BRAND["text_weak"]))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def delta(cur, prev, fmt, pts=False, good_up=True):
    if prev is None or pd.isna(prev) or pd.isna(cur) or (not pts and prev == 0):
        return None
    diff = (cur - prev) if pts else (cur - prev) / abs(prev)
    up = diff >= 0
    good = up == good_up
    color = BRAND["success"] if good else BRAND["error"]
    label = f"{diff * 100:+.2f} pts" if pts else f"{diff:+.0%}"
    return dmc.Group(gap=4, wrap="nowrap", children=[
        DashIconify(icon="tabler:arrow-up-right" if up else "tabler:arrow-down-right", width=14, color=color),
        dmc.Text(label, size="xs", fw=600, c=color),
        dmc.Text(f"vs prior ({fmt(prev)})", size="xs", c="dimmed"),
    ])


def sub(*parts):
    parts = [p for p in parts if p is not None]
    return dmc.Stack(gap=0, children=[p if not isinstance(p, str) else dmc.Text(p, size="xs", c="dimmed")
                                      for p in parts])


FILL = {BRAND["orange"]: "rgba(255,92,53,0.10)", BRAND["teal"]: "rgba(0,189,165,0.12)",
        BRAND["error"]: "rgba(242,84,91,0.10)"}


def spark_fig(series, color, fmt):
    """Tiny filled line for a KPI tile."""
    fig = go.Figure()
    if len(series):
        fig.add_trace(go.Scatter(x=series.index, y=series.values, mode="lines", line=dict(color=color, width=1.8,
                                 shape="spline", smoothing=0.6), fill="tozeroy",
                                 fillcolor=FILL[color],
                                 hovertemplate="%{x|%b %Y}: " + fmt + "<extra></extra>"))
        fig.add_trace(go.Scatter(x=[series.index[-1]], y=[series.values[-1]], mode="markers",
                                 marker=dict(color=color, size=5), hoverinfo="skip"))
    fig.update_layout(margin=dict(l=0, r=4, t=2, b=0), showlegend=False, paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)")
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False, rangemode="tozero")
    return fig


def email_window(start, end):
    return EMAILS[(EMAILS["publishDate"] >= start) & (EMAILS["publishDate"] < end)]


def rate(num, den):
    return num / den if den else float("nan")


@callback(
    Output("k-contacts-value", "children"), Output("k-contacts-sub", "children"),
    Output("k-mql-value", "children"), Output("k-mql-sub", "children"),
    Output("k-pipe-value", "children"), Output("k-pipe-sub", "children"),
    Output("k-won-value", "children"), Output("k-won-sub", "children"),
    Output("k-unsub-value", "children"), Output("k-unsub-sub", "children"),
    Output("k-contacts-spark", "figure"), Output("k-mql-spark", "figure"), Output("k-pipe-spark", "figure"),
    Output("k-won-spark", "figure"), Output("k-unsub-spark", "figure"),
    Output("g-funnel", "figure"), Output("g-area", "figure"),
    Output("g-heat", "figure"), Output("g-fatigue", "figure"),
    Input("f-period", "value"), Input("f-source", "value"),
)
def update(period, groups):
    start, end, pstart, pend = period_bounds(period)
    c = filter_contacts(start, end, groups)
    d = filter_deals(c)
    has_prev = pstart is not None
    if has_prev:
        pc = filter_contacts(pstart, pend, groups)
        pdl = filter_deals(pc)

    # --- KPIs
    n_c, n_mql = len(c), int(c["is_mql"].sum())
    pipe, won = d["amount"].sum(), d.loc[d["is_won"], "amount"].sum()
    spend = prorated_spend(start, end)
    camps = CAMPAIGNS if not groups else CAMPAIGNS[CAMPAIGNS["group"].isin(groups)]
    spend_sel = spend.reindex(camps["hs_object_id"]).sum()
    camp_pipe = d.loc[d["campaign_id"] != "", "amount"].sum()
    k_contacts = (f"{n_c:,}", sub(delta(n_c, len(pc), lambda v: f"{v:,.0f}") if has_prev else None,
                                  f"{(c['campaign_id'] != '').mean():.0%} attributed to a campaign" if n_c else "—"))
    mql_rate = rate(n_mql, n_c)
    k_mql = (f"{n_mql:,}" if n_c else "—",
             sub(f"{mql_rate:.0%} of new contacts" if n_c else "—",
                 delta(n_mql, int(pc["is_mql"].sum()), lambda v: f"{v:,.0f}") if has_prev else None))
    k_pipe = (money(pipe) if len(d) else "—",
              sub(f"{len(d):,} deals · campaigns: {camp_pipe / spend_sel:,.1f}× spend" if spend_sel > 0 and len(d)
                  else f"{len(d):,} deals",
                  delta(pipe, pdl["amount"].sum(), money) if has_prev else None))
    n_won = int(d["is_won"].sum())
    k_won = (money(won) if len(d) else "—",
             sub(f"{n_won:,} deals won", delta(won, pdl.loc[pdl["is_won"], "amount"].sum(), money) if has_prev else None))
    e = email_window(start, end)
    unsub = rate(e["unsubscribed"].sum(), e["delivered"].sum())
    ctr = rate(e["click"].sum(), e["delivered"].sum())
    pct2 = lambda v: "—" if pd.isna(v) else f"{v:.2%}"  # noqa: E731
    if has_prev:
        pe = email_window(pstart, pend)
        unsub_delta = delta(unsub, rate(pe["unsubscribed"].sum(), pe["delivered"].sum()), pct2, pts=True, good_up=False)
    else:
        unsub_delta = None
    k_unsub = (pct2(unsub), sub(f"Click rate {pct2(ctr)} · {len(e):,} sends" if len(e) else "—", unsub_delta))

    # --- Funnel small multiples by source group
    shown = [g for g in GROUPS if (not groups or g in groups) and (c["group"] == g).any()]
    if not shown:
        f_funnel = empty_fig()
    else:
        cols = 3 if len(shown) > 2 else len(shown)
        rows = math.ceil(len(shown) / cols)
        titles = []
        for g in shown:
            gp = d.loc[d["group"] == g, "amount"].sum()
            titles.append(f"<b>{g.split(' (')[0]}</b><br><span style='font-size:11px;color:{BRAND['text_weak']}'>"
                          f"{money(gp)} pipeline</span>")
        f_funnel = make_subplots(rows=rows, cols=cols, subplot_titles=titles, shared_yaxes=True,
                                 horizontal_spacing=0.06, vertical_spacing=0.2)
        for i, g in enumerate(shown):
            cg = c[c["group"] == g]
            vals = [len(cg), int(cg["is_mql"].sum()), int(cg["is_sql"].sum()), int(cg["has_deal"].sum()),
                    int(cg["is_won"].sum())]
            conv = ["" if j == 0 else (f"{vals[j] / vals[j - 1]:.0%}" if vals[j - 1] else "—") for j in range(5)]
            f_funnel.add_trace(go.Funnel(
                y=STAGES, x=vals, marker=dict(color=GROUP_COLOR[g], line=dict(color="white", width=1)),
                connector=dict(line=dict(width=0)),
                text=[f"{v:,}" + (f" · {p}" if p else "") for v, p in zip(vals, conv)],
                textinfo="text", textposition="outside", cliponaxis=False,
                textfont=dict(size=10, color=BRAND["text"]),
                customdata=conv, name=g, showlegend=False,
                hovertemplate=f"<b>{g}</b><br>%{{y}}: %{{x:,}}<br>Conversion from previous: %{{customdata}}<extra></extra>",
            ), row=i // cols + 1, col=i % cols + 1)
            f_funnel.update_xaxes(range=[-vals[0] * 0.55, vals[0] * 0.95], row=i // cols + 1, col=i % cols + 1)
        f_funnel.update_xaxes(visible=False)
        f_funnel.update_yaxes(showgrid=False, tickfont=dict(size=11))
        f_funnel.update_annotations(font=dict(size=12, color=BRAND["dark"]), yshift=4)
        f_funnel.update_layout(margin=dict(l=8, r=8, t=44, b=4), funnelmode="stack")

    # --- Stacked area: new contacts per month by source group (complete months only)
    last_full = TODAY.to_period("M").start_time
    ca = c[c["createdate"] < last_full]
    if ca.empty:
        f_area = empty_fig()
    else:
        m = ca.assign(month=ca["createdate"].dt.to_period("M").dt.start_time).groupby(["month", "group"]).size()
        m = m.unstack(fill_value=0)
        months = pd.date_range(max(start, ca["createdate"].min()).to_period("M").start_time,
                               min(end, last_full) - pd.Timedelta(days=1), freq="MS")
        m = m.reindex(months, fill_value=0)
        f_area = go.Figure()
        for g in GROUPS:
            if g in m.columns and m[g].sum() > 0:
                f_area.add_trace(go.Scatter(
                    x=m.index, y=m[g], name=g.split(" (")[0], stackgroup="one", mode="lines",
                    line=dict(width=0.6, color=GROUP_COLOR[g]), fillcolor=GROUP_COLOR[g],
                    hovertemplate=f"{g}: %{{y:,}}<extra></extra>",
                ))
        tot = m.sum(axis=1)
        pk = tot.idxmax()
        f_area.add_annotation(x=pk, y=tot.max(), text=f"Peak: {tot.max():,} in {pk:%b %Y}", showarrow=True,
                              arrowhead=2, arrowcolor=BRAND["text_weak"], ax=-50, ay=-24,
                              font=dict(size=11, color=BRAND["dark"]), bgcolor="rgba(255,255,255,0.85)")
        f_area.update_layout(hovermode="x unified", legend=dict(y=1.02, x=0, xanchor="left", font=dict(size=11)),
                             margin=dict(t=64), uirevision="area")
        f_area.update_xaxes(showgrid=False, tickformat="%b\n%Y", dtick="M3", rangeselector=dict(
            buttons=[dict(count=6, label="6M", step="month", stepmode="backward"),
                     dict(count=1, label="1Y", step="year", stepmode="backward"), dict(step="all", label="All")],
            x=1, xanchor="right", y=1.1, yanchor="bottom", font=dict(size=10), bgcolor="#EAF0F6",
            activecolor=BRAND["orange"]))
        f_area.update_yaxes(title=None)

    # --- Email heatmap: click rate by send month × list (clicks / delivered summed per month)
    if e.empty:
        f_heat = empty_fig("No marketing emails sent in this period")
        f_fat = empty_fig("No marketing emails sent in this period")
    else:
        lists = [lst for lst in LIST_COLOR if lst in set(e["contact_list"])]
        em = e.assign(month=e["publishDate"].dt.to_period("M").dt.start_time)
        w = em.groupby(["contact_list", "month"]).agg(click=("click", "sum"), delivered=("delivered", "sum"),
                                                     unsub=("unsubscribed", "sum"), sends=("id", "size"))
        w["ctr"] = w["click"] / w["delivered"] * 100
        w["ur"] = w["unsub"] / w["delivered"] * 100
        hm_months = pd.date_range(em["month"].min(), em["month"].max(), freq="MS")
        z = w["ctr"].unstack("month").reindex(index=lists[::-1], columns=hm_months)
        cd_s = w["sends"].unstack("month").reindex(index=lists[::-1], columns=hm_months)
        cd_u = w["ur"].unstack("month").reindex(index=lists[::-1], columns=hm_months)
        f_heat = go.Figure(go.Heatmap(
            x=hm_months, y=[lst.replace(" – All Subscribers", " (all subs)") for lst in z.index], z=z.values,
            customdata=np.dstack([cd_s.values, cd_u.values]), xgap=2, ygap=2, hoverongaps=False,
            colorscale=[[0, "#FFF4F0"], [0.35, "#FFB49E"], [0.7, BRAND["orange"]], [1, "#A3300F"]],
            zmin=0, zmax=float(np.nanpercentile(z.values, 98)),
            colorbar=dict(title=dict(text="Click %", side="top", font=dict(size=11)), thickness=10,
                          ticksuffix="%", len=0.9, outlinewidth=0),
            texttemplate="%{z:.1f}", textfont=dict(size=9),
            hovertemplate="<b>%{y}</b><br>%{x|%B %Y}<br>Click rate %{z:.2f}%"
                          "<br>%{customdata[0]:.0f} sends · unsub %{customdata[1]:.2f}%<extra></extra>",
        ))
        for when, lbl in [("2025-12-16", "2 sends/wk"), ("2026-06-16", "3 sends/wk")]:
            t = pd.Timestamp(when)
            if hm_months.min() < t < hm_months.max():
                f_heat.add_shape(type="line", x0=t, x1=t, y0=0, y1=1, yref="paper",
                                 line=dict(color=BRAND["dark"], width=1.2, dash="dot"))
                f_heat.add_annotation(x=t, y=1, yref="paper", text=f"Promotions: {lbl}", showarrow=False,
                                      xanchor="left", yanchor="bottom", xshift=3,
                                      font=dict(size=10, color=BRAND["dark"]))
        f_heat.update_layout(margin=dict(t=22), uirevision="heat")
        f_heat.update_xaxes(showgrid=False, tickformat="%b\n%Y", dtick="M2")
        f_heat.update_yaxes(showgrid=False, tickfont=dict(size=11))

        # --- Fatigue: send frequency vs unsubscribe rate, per list-month
        mon = e.assign(month=e["publishDate"].dt.to_period("M").dt.start_time).groupby(["contact_list", "month"]).agg(
            sends=("id", "size"), delivered=("delivered", "sum"), unsub=("unsubscribed", "sum"),
            click=("click", "sum")).reset_index()
        days = mon["month"].dt.days_in_month.astype(float)
        cur = mon["month"] == TODAY.to_period("M").start_time
        days[cur] = TODAY.day
        mon["per_week"] = mon["sends"] / (days / 7)
        mon["ur"] = mon["unsub"] / mon["delivered"] * 100
        mon["ctr"] = mon["click"] / mon["delivered"] * 100
        f_fat = go.Figure()
        for lst in lists:
            s = mon[mon["contact_list"] == lst].sort_values("month")
            promo = lst.startswith("Promotions")
            f_fat.add_trace(go.Scatter(
                x=s["per_week"], y=s["ur"], name=lst.replace(" – All Subscribers", ""),
                mode="lines+markers" if promo else "markers",
                line=dict(color=LIST_COLOR[lst], width=1, dash="dot"),
                marker=dict(color=LIST_COLOR[lst], size=8 if promo else 7, opacity=0.9 if promo else 0.75,
                            line=dict(color="white", width=0.5)),
                customdata=np.column_stack([s["month"].dt.strftime("%b %Y"), s["ctr"], s["sends"]]),
                hovertemplate=f"<b>{lst}</b><br>%{{customdata[0]}}<br>%{{x:.1f}} sends/week · "
                              "%{customdata[2]} sends<br>Unsubscribe %{y:.2f}% · click %{customdata[1]:.2f}%<extra></extra>",
            ))
        avg_u = e["unsubscribed"].sum() / e["delivered"].sum() * 100
        f_fat.add_hline(y=avg_u, line=dict(color=BRAND["border"], width=1, dash="dash"),
                        annotation_text=f"All-list avg {avg_u:.2f}%", annotation_position="top left",
                        annotation_font=dict(size=10, color=BRAND["text_weak"]))
        pr = mon[mon["contact_list"].str.startswith("Promotions")].sort_values("month")
        if not pr.empty:
            last = pr.iloc[-1]
            f_fat.add_annotation(x=last["per_week"], y=last["ur"], text=f"Promotions, {last['month']:%b %Y}",
                                 showarrow=True, arrowhead=2, arrowcolor=BRAND["text_weak"], ax=-55, ay=-30,
                                 font=dict(size=10, color=BRAND["dark"]), bgcolor="rgba(255,255,255,0.85)")
        f_fat.update_xaxes(title=dict(text="Sends per week", font=dict(size=11)), rangemode="tozero")
        f_fat.update_yaxes(title=dict(text="Unsubscribe rate", font=dict(size=11)), ticksuffix="%", rangemode="tozero")
        f_fat.update_layout(legend=dict(orientation="h", y=-0.28, yanchor="top", x=0, xanchor="left",
                                        font=dict(size=10)),
                            margin=dict(b=8))

    # --- KPI sparklines (monthly, current partial month dropped)
    cur_m = TODAY.to_period("M").start_time

    def monthly(frame, col, how, ts):
        if frame.empty:
            return pd.Series(dtype=float)
        m = frame.groupby(frame[ts].dt.to_period("M").dt.start_time)[col].agg(how)
        return m[m.index < cur_m] if len(m) > 2 else m

    sp_c = monthly(c.assign(one=1), "one", "sum", "createdate")
    sp_m = monthly(c.assign(m=c["is_mql"].astype(int)), "m", "sum", "createdate")
    sp_p = monthly(d.dropna(subset=["contact_createdate"]), "amount", "sum", "contact_createdate")
    sp_w = monthly(d[d["is_won"]].dropna(subset=["contact_createdate"]), "amount", "sum", "contact_createdate")
    if e.empty:
        sp_u = pd.Series(dtype=float)
    else:
        em_m = e.groupby(e["publishDate"].dt.to_period("M").dt.start_time)[["unsubscribed", "delivered"]].sum()
        sp_u = em_m["unsubscribed"] / em_m["delivered"] * 100
        sp_u = sp_u[sp_u.index < cur_m] if len(sp_u) > 2 else sp_u
    sparks = (spark_fig(sp_c, BRAND["orange"], "%{y:,.0f}"), spark_fig(sp_m, BRAND["orange"], "%{y:,.0f}"),
              spark_fig(sp_p, BRAND["orange"], "$%{y:,.0f}"), spark_fig(sp_w, BRAND["teal"], "$%{y:,.0f}"),
              spark_fig(sp_u, BRAND["error"], "%{y:.2f}%"))

    return (*k_contacts, *k_mql, *k_pipe, *k_won, *k_unsub, *sparks, f_funnel, f_area, f_heat, f_fat)


@callback(Output("sel-campaign", "data"), Input("g-roi", "clickData"), prevent_initial_call=True)
def select_campaign(click):
    if not click or not click.get("points"):
        return no_update
    return click["points"][0]["customdata"][0]


def roi_figure(st, sel):
    if st.empty or st["contacts"].sum() == 0:
        return empty_fig()
    fig = go.Figure()
    size_ref = 2.0 * st["contacts"].max() / (46 ** 2)
    mx, my = st["spend"].median(), st["pipeline"].median()
    for g in GROUPS:
        s = st[st["group"] == g]
        if s.empty:
            continue
        fig.add_trace(go.Scatter(
            x=s["spend"], y=s["pipeline"], mode="markers", name=g.split(" (")[0],
            marker=dict(size=s["contacts"].clip(lower=1), sizemode="area", sizeref=size_ref, sizemin=5,
                        color=GROUP_COLOR[g], opacity=0.82,
                        line=dict(width=[3 if i == sel else 1 for i in s.index],
                                  color=[BRAND["dark"] if i == sel else "white" for i in s.index])),
            customdata=np.column_stack([s.index, s["hs_name"], s["campaign_type"], s["contacts"], s["deals"],
                                        s["roi"].fillna(0)]),
            hovertemplate="<b>%{customdata[1]}</b><br>%{customdata[2]}<br>Spend %{x:$,.0f} · pipeline %{y:$,.0f}"
                          "<br>%{customdata[3]:,.0f} contacts · %{customdata[4]:.0f} deals"
                          "<br>%{customdata[5]:.1f}× spend<extra></extra>",
        ))
    # label the standouts: best and worst pipeline per $ among campaigns with real spend, plus the selection
    real = st[st["spend"] >= 0.25 * mx]
    label_ids = []
    for i in [real["roi"].idxmax() if not real.empty else None,
              real.sort_values(["roi", "spend"], ascending=[True, False]).index[0] if not real.empty else None,
              st["spend"].idxmax(), sel]:
        if i is not None and i in st.index and i not in label_ids:
            label_ids.append(i)
    xmax, ymax = st["spend"].max(), max(st["pipeline"].max(), 1)
    for i in label_ids:
        r = st.loc[i]
        left = r["spend"] > xmax * 0.6
        low = r["pipeline"] < ymax * 0.5
        fig.add_annotation(x=r["spend"], y=r["pipeline"], text=r["hs_name"], showarrow=True, arrowhead=0,
                           arrowcolor=BRAND["text_weak"], arrowwidth=1, ax=-60 if left else 60, ay=-50 if low else 30,
                           font=dict(size=11, color=BRAND["dark"]), bgcolor="rgba(255,255,255,0.85)")
    fig.add_shape(type="rect", x0=mx, x1=1.08 * xmax, y0=-0.08 * ymax, y1=my, fillcolor="rgba(242,84,91,0.06)",
                  line=dict(width=0), layer="below")
    diag = min(1.08 * xmax, 1.12 * ymax)
    fig.add_shape(type="line", x0=0, y0=0, x1=diag, y1=diag, line=dict(color=BRAND["error"], width=1, dash="dot"),
                  layer="below")
    fig.add_annotation(x=diag, y=diag, xanchor="right", yanchor="bottom", yshift=4, showarrow=False,
                       text="Break-even: $1 pipeline per $1 spent", bgcolor="rgba(255,255,255,0.85)",
                       font=dict(size=10, color=BRAND["error"]))
    fig.add_vline(x=mx, line=dict(color=BRAND["border"], width=1, dash="dash"))
    fig.add_hline(y=my, line=dict(color=BRAND["border"], width=1, dash="dash"))
    corner = dict(xref="paper", yref="paper", showarrow=False, font=dict(size=11, color=BRAND["text_weak"]))
    fig.add_annotation(x=0.01, y=0.99, xanchor="left", yanchor="top", text="Efficient: low spend, high pipeline", **corner)
    fig.add_annotation(x=0.99, y=0.99, xanchor="right", yanchor="top", text="Scaled winners", **corner)
    fig.add_annotation(x=0.99, y=0.5, xanchor="right", yanchor="middle", text="Cut or fix ↓ high spend, low pipeline", **corner)
    fig.update_xaxes(title=dict(text="Spend in period (hs_spend_items_sum_amount, prorated)", font=dict(size=11)),
                     tickprefix="$", tickformat="~s", range=[-0.04 * xmax, 1.08 * xmax])
    fig.update_yaxes(title=dict(text="Sourced pipeline", font=dict(size=11)), tickprefix="$", tickformat="~s",
                     range=[-0.08 * ymax, 1.12 * ymax])
    fig.update_layout(legend=dict(y=1.02, x=0, xanchor="left"), margin=dict(t=36), uirevision="roi",
                      hoverlabel=dict(font_size=12))
    return fig


def stat(label, value):
    return dmc.Stack(gap=0, children=[dmc.Text(label, size="xs", c="dimmed"),
                                      dmc.Text(value, fw=600, size="md", c=BRAND["dark"])])


def detail_panel(st, sel, start, end):
    if st.empty or sel not in st.index:
        return dmc.Stack(gap="xs", children=[
            dmc.Text("Campaign detail", fw=700, size="md", c=BRAND["dark"], ff=HFONT),
            dmc.Text("No campaign matches this selection.", size="sm", c="dimmed"),
            dmc.SimpleGrid(cols=2, children=[stat(lbl, "—") for lbl in
                                             ["Spend", "Contacts", "MQLs", "Pipeline", "Closed won", "Pipeline per $1"]]),
        ])
    r = st.loc[sel]
    camp = CAMP_BY_ID.loc[sel]
    budget, spend_total = camp["hs_budget_items_sum_amount"], camp["hs_spend_items_sum_amount"]
    used = min(spend_total / budget * 100, 100) if budget else 0
    med_roi = st["roi"].median()
    roi = r["roi"]
    if pd.isna(roi):
        verdict, vcolor = "No spend recorded in this period.", "gray"
    elif roi >= 2 * med_roi:
        verdict, vcolor = f"{roi:.1f}× pipeline per $1 — well above the {med_roi:.1f}× campaign median.", "teal"
    elif roi < 0.5 * med_roi:
        verdict, vcolor = f"{roi:.1f}× pipeline per $1 — far below the {med_roi:.1f}× campaign median.", "red"
    else:
        verdict, vcolor = f"{roi:.1f}× pipeline per $1 — close to the {med_roi:.1f}× campaign median.", "gray"

    cc = CONTACTS[(CONTACTS["campaign_id"] == sel) & (CONTACTS["createdate"] >= start) & (CONTACTS["createdate"] < end)]
    mon = cc.groupby(cc["createdate"].dt.to_period("M").dt.start_time).agg(n=("hs_object_id", "size"),
                                                                            mql=("is_mql", "sum"))
    spark = go.Figure()
    if not mon.empty:
        spark.add_trace(go.Bar(x=mon.index, y=mon["n"], marker_color=GROUP_COLOR[r["group"]], name="Contacts",
                               customdata=mon["mql"],
                               hovertemplate="%{x|%b %Y}<br>%{y} contacts · %{customdata} MQLs<extra></extra>"))
    spark.update_layout(margin=dict(l=4, r=4, t=4, b=4), showlegend=False, bargap=0.15)
    spark.update_xaxes(showgrid=False, tickformat="%b %y", nticks=6, tickfont=dict(size=10))
    spark.update_yaxes(showgrid=False, showticklabels=False)

    em = EMAILS[EMAILS["campaign"] == sel]
    em = em[(em["publishDate"] >= start) & (em["publishDate"] < end)]
    email_line = (f"{len(em)} marketing emails · click rate {rate(em['click'].sum(), em['delivered'].sum()):.1%}"
                  if len(em) else "No marketing emails linked to this campaign in the period.")
    status = "In progress" if camp["hs_campaign_status"] == "in_progress" else "Completed"
    return dmc.Stack(gap="sm", children=[
        dmc.Stack(gap=2, children=[
            dmc.Text("Campaign detail", size="xs", c="dimmed", tt="uppercase", fw=500),
            dmc.Text(r["hs_name"], fw=600, size="lg", c=BRAND["dark"], lh=1.25),
            dmc.Group(gap=6, children=[
                dmc.Badge(r["campaign_type"], color="hsorange", variant="light"),
                dmc.Badge(status, color="teal" if status == "In progress" else "gray", variant="light"),
                dmc.Text(f"{camp['hs_start_date']:%b %d, %Y} – {camp['hs_end_date']:%b %d, %Y}", size="xs", c="dimmed"),
            ]),
        ]),
        dmc.Alert(verdict, color=vcolor, variant="light", p="xs"),
        dmc.Stack(gap=4, children=[
            dmc.Group(justify="space-between", children=[
                dmc.Text("Spend vs budget (to date)", size="xs", c="dimmed"),
                dmc.Text(f"{money(spend_total)} of {money(budget)}", size="xs", fw=600),
            ]),
            dmc.Progress(value=used, color="hsorange", size="md", radius="xl"),
        ]),
        dmc.SimpleGrid(cols=3, spacing="sm", verticalSpacing="xs", children=[
            stat("Contacts", f"{r['contacts']:,.0f}"),
            stat("MQLs", f"{r['mqls']:,.0f}"),
            stat("Deals", f"{r['deals']:,.0f}"),
            stat("Spend (period)", money(r["spend"])),
            stat("Pipeline", money(r["pipeline"])),
            stat("Closed won", money(r["won"])),
        ]),
        dmc.Text("First-touch contacts per month", size="xs", c="dimmed"),
        dcc.Graph(figure=spark, config={"displayModeBar": False}, style={"height": 120}),
        dmc.Group(gap=6, wrap="nowrap", children=[
            DashIconify(icon="tabler:mail", width=16, color=BRAND["text_weak"]),
            dmc.Text(email_line, size="xs", c="dimmed"),
        ]),
    ])


@callback(Output("g-roi", "figure"), Output("campaign-detail", "children"),
          Input("f-period", "value"), Input("f-source", "value"), Input("sel-campaign", "data"))
def update_campaigns(period, groups, sel):
    start, end, _, _ = period_bounds(period)
    st = campaign_stats(start, end, groups)
    st = st[st["contacts"] > 0]
    if sel not in st.index:
        sel = st["pipeline"].idxmax() if not st.empty else None
    return roi_figure(st, sel), detail_panel(st, sel, start, end)

# ----------------------------------------------------------------------------- grid, cross-filter, modal
def effective_groups(groups, selgroup):
    """Return the list of source groups to include, or None when nothing can match."""
    if not selgroup:
        return groups or []
    if groups and selgroup not in groups:
        return None
    return [selgroup]


def grid_frame(start, end, groups, selgroup, sel):
    eff = effective_groups(groups, selgroup)
    if eff is None:
        return pd.DataFrame()
    st = campaign_stats(start, end, eff)
    st = st[st["contacts"] > 0]
    if st.empty:
        return pd.DataFrame()
    c = filter_contacts(start, end, eff)
    st["sqls"] = c[c["campaign_id"] != ""].groupby("campaign_id")["is_sql"].sum().reindex(st.index).fillna(0)
    camp = CAMP_BY_ID.reindex(st.index)
    st["budget"] = camp["hs_budget_items_sum_amount"]
    st["spend_total"] = camp["hs_spend_items_sum_amount"]
    st["pct_spent"] = st["spend_total"] / st["budget"].where(st["budget"] > 0) * 100
    st["conv"] = st["deals"] / st["contacts"] * 100
    med = st["roi"].median()
    st["roi_flag"] = np.where(st["roi"] >= 2 * med, 1, np.where(st["roi"] < 0.5 * med, -1, 0))
    st["status"] = np.where(st["hs_campaign_status"] == "in_progress", "In progress", "Completed")
    st["group_short"] = st["group"].str.split(" \\(").str[0]
    st["group_color"] = st["group"].map(GROUP_COLOR)
    st["hs_start_date"] = camp["hs_start_date"].dt.strftime("%Y-%m-%d")
    st["hs_end_date"] = camp["hs_end_date"].dt.strftime("%Y-%m-%d")
    st["url"] = CAMPAIGNS_URL
    st["is_sel"] = st.index == sel
    st["id"] = st.index
    return st.sort_values("pipeline", ascending=False)


@callback(Output("g-camp", "rowData"), Output("grid-sub", "children"), Output("grid-chip", "children"),
          Output("grid-chip", "style"),
          Input("f-period", "value"), Input("f-source", "value"), Input("sel-group", "data"),
          Input("sel-campaign", "data"))
def update_grid(period, groups, selgroup, sel):
    start, end, _, _ = period_bounds(period)
    st = grid_frame(start, end, groups, selgroup, sel)
    chip = f"Source: {selgroup.split(' (')[0]}" if selgroup else ""
    chip_style = {"display": "inline-flex"} if selgroup else {"display": "none"}
    if st.empty:
        return [], "No campaigns match this selection", chip, chip_style
    cols = ["id", "hs_name", "campaign_type", "group_short", "group_color", "status", "hs_start_date",
            "hs_end_date", "budget", "spend_total", "pct_spent", "contacts", "mqls", "sqls", "deals", "conv",
            "pipeline", "won", "roi", "roi_flag", "url", "is_sel"]
    out = st[cols].astype(object).where(st[cols].notna(), None)
    return out.to_dict("records"), f"{len(out)} campaigns · {PERIODS[period]} · click a row for details", chip, chip_style


@callback(Output("sel-group", "data"), Input("g-attr", "clickData"), Input("clear-group", "n_clicks"),
          State("sel-group", "data"), prevent_initial_call=True)
def select_group(click, _clear, cur):
    if ctx.triggered_id == "clear-group":
        return None
    if not click or not click.get("points"):
        return no_update
    g = click["points"][0]["customdata"][0]
    return None if g == cur else g


@callback(Output("g-camp", "dashGridOptions"), Input("grid-search", "value"))
def quick_filter(text):
    return {**GRID_OPTS, "quickFilterText": text or ""}


@callback(Output("g-camp", "exportDataAsCsv"), Input("grid-export", "n_clicks"), prevent_initial_call=True)
def export_csv(_):
    return True


@callback(Output("g-attr", "figure"),
          Input("f-period", "value"), Input("f-source", "value"), Input("sel-group", "data"))
def update_attr(period, groups, selgroup):
    start, end, _, _ = period_bounds(period)
    c = filter_contacts(start, end, groups)
    d = filter_deals(c)
    shown = [g for g in GROUPS if (c["group"] == g).any()]
    if not shown or d.empty:
        return empty_fig()
    rows = []
    for g in shown:
        dg = d[d["group"] == g]
        rows.append(dict(group=g, contacts=int((c["group"] == g).sum()), pipeline=dg["amount"].sum(),
                         won=dg.loc[dg["is_won"], "amount"].sum(), deals=len(dg)))
    t = pd.DataFrame(rows).sort_values("pipeline")
    t["c_share"] = t["contacts"] / t["contacts"].sum()
    t["p_share"] = t["pipeline"] / t["pipeline"].sum()
    short = t["group"].str.split(" \\(").str[0]
    fade = [1.0 if not selgroup or g == selgroup else 0.3 for g in t["group"]]
    cd = np.column_stack([t["group"], t["contacts"], t["c_share"] * 100, t["p_share"] * 100, t["deals"]])
    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=short, x=t["pipeline"], orientation="h", name="Sourced pipeline", width=0.72, customdata=cd,
        marker=dict(color="#FFC2AD", opacity=fade, line=dict(color=[BRAND["dark"] if g == selgroup else "white"
                                                                    for g in t["group"]], width=1.5)),
        text=[f"{money(p)} · {w / p:.0%} won" if p else "" for p, w in zip(t["pipeline"], t["won"])],
        textposition="outside", cliponaxis=False, textfont=dict(size=11, color=BRAND["text"]),
        hovertemplate="<b>%{customdata[0]}</b><br>Pipeline %{x:$,.0f} (%{customdata[3]:.0f}% of total)"
                      "<br>%{customdata[1]:,.0f} contacts (%{customdata[2]:.0f}% of total) · %{customdata[4]:.0f} deals"
                      "<extra></extra>"))
    fig.add_trace(go.Bar(
        y=short, x=t["won"], orientation="h", name="Closed won", width=0.34, customdata=cd,
        marker=dict(color=BRAND["orange"], opacity=fade),
        hovertemplate="<b>%{customdata[0]}</b><br>Closed won %{x:$,.0f}<extra></extra>"))
    gap = (t["c_share"] - t["p_share"])
    top = t.loc[gap.idxmax()]
    if gap.max() > 0.08:
        fig.add_annotation(xref="paper", yref="paper", x=0.99, y=0.04, xanchor="right", yanchor="bottom",
                           align="right", showarrow=False, font=dict(size=11, color=BRAND["dark"]),
                           bgcolor="rgba(255,241,236,0.95)", bordercolor=BRAND["orange"], borderwidth=1, borderpad=4,
                           text=f"<b>{top['group'].split(' (')[0]}</b>: {top['c_share']:.0%} of contacts,<br>"
                                f"only {top['p_share']:.0%} of pipeline")
    fig.update_layout(barmode="overlay", margin=dict(t=30, r=16), legend=dict(y=1.02, x=0, xanchor="left"),
                      uirevision="attr")
    fig.update_xaxes(range=[0, t["pipeline"].max() * 1.45], tickprefix="$", tickformat="~s")
    fig.update_yaxes(showgrid=False, tickfont=dict(size=11))
    return fig


@callback(Output("g-escatter", "figure"), Input("f-period", "value"))
def update_escatter(period):
    start, end, _, _ = period_bounds(period)
    e = email_window(start, end)
    if e.empty:
        return empty_fig("No marketing emails sent in this period")
    e = e.assign(orate=e["open"] / e["delivered"] * 100, crate=e["click"] / e["delivered"] * 100,
                 urate=e["unsubscribed"] / e["delivered"] * 100)
    ao, ac = e["open"].sum() / e["delivered"].sum() * 100, e["click"].sum() / e["delivered"].sum() * 100
    fig = go.Figure()
    sizeref = 2.0 * e["sent"].max() / (22 ** 2)
    for lst, col in LIST_COLOR.items():
        s = e[e["contact_list"] == lst]
        if s.empty:
            continue
        fig.add_trace(go.Scatter(
            x=s["orate"], y=s["crate"], mode="markers", name=lst.replace(" – All Subscribers", ""),
            marker=dict(size=s["sent"], sizemode="area", sizeref=sizeref, sizemin=4, color=col, opacity=0.65,
                        line=dict(color="white", width=0.6)),
            customdata=np.column_stack([s["name"], s["subject"], s["sent"], s["urate"], s["publishDate"].dt.strftime("%b %d, %Y")]),
            hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]}<br>%{customdata[4]} · %{customdata[2]:,.0f} sent"
                          "<br>Open %{x:.1f}% · click %{y:.2f}% · unsub %{customdata[3]:.2f}%<extra></extra>"))
    xr = [max(e["orate"].min() - 3, 0), e["orate"].max() + 3]
    yr = [0, e["crate"].max() * 1.12]
    fig.add_vline(x=ao, line=dict(color=BRAND["text_weak"], width=1, dash="dash"))
    fig.add_hline(y=ac, line=dict(color=BRAND["text_weak"], width=1, dash="dash"))
    fig.add_annotation(x=ao, y=yr[1], text=f"avg open {ao:.1f}%", showarrow=False, yanchor="top", xanchor="left",
                       xshift=4, font=dict(size=10, color=BRAND["text_weak"]))
    fig.add_annotation(x=xr[1], y=ac, text=f"avg click {ac:.2f}%", showarrow=False, yanchor="bottom",
                       xanchor="right", font=dict(size=10, color=BRAND["text_weak"]))
    q = dict(showarrow=False, font=dict(size=11, color=BRAND["text_weak"]))
    fig.add_annotation(x=xr[1], y=yr[1], xanchor="right", yanchor="bottom", yshift=-14, text="Engaged: opens and clicks", **q)
    fig.add_annotation(x=xr[1], y=yr[0], xanchor="right", yanchor="bottom", text="Opens but weak call to action", **q)
    fig.add_annotation(x=xr[0], y=yr[0], xanchor="left", yanchor="bottom", text="Fatigued: low opens, low clicks", **q)
    # outliers: best and worst click rate
    for idx, ay in [(e["crate"].idxmax(), -28), (e["crate"].idxmin(), 28)]:
        r = e.loc[idx]
        fig.add_annotation(x=r["orate"], y=r["crate"], text=f"{r['contact_list'].split(' –')[0]} · {r['publishDate']:%b %d, %Y}",
                           showarrow=True, arrowhead=2, arrowcolor=BRAND["text_weak"], ax=-60, ay=ay,
                           font=dict(size=10, color=BRAND["dark"]), bgcolor="rgba(255,255,255,0.85)")
    fig.update_xaxes(title=dict(text="Open rate (open / delivered)", font=dict(size=11)), ticksuffix="%", range=xr)
    fig.update_yaxes(title=dict(text="Click rate (click / delivered)", font=dict(size=11)), ticksuffix="%", range=yr)
    fig.update_layout(legend=dict(y=1.02, x=0, xanchor="left", font=dict(size=10)), margin=dict(t=34), uirevision="esc")
    return fig


STAGE_LABEL = {"closedwon": ("Closed won", "teal"), "closedlost": ("Closed lost", "gray"),
               "appointmentscheduled": ("Appointment", "blue"), "qualifiedtobuy": ("Qualified", "blue"),
               "presentationscheduled": ("Presentation", "blue"), "decisionmakerboughtin": ("Buy-in", "blue"),
               "contractsent": ("Contract sent", "blue")}


def campaign_modal_body(cid, start, end):
    if cid not in CAMP_BY_ID.index:
        return dmc.Text("Campaign not found.", c="dimmed")
    camp = CAMP_BY_ID.loc[cid]
    grp = camp["group"]
    cc = CONTACTS[(CONTACTS["campaign_id"] == cid) & (CONTACTS["createdate"] >= start) & (CONTACTS["createdate"] < end)]
    dd = filter_deals(cc).sort_values("amount", ascending=False)
    spend = prorated_spend(start, end).get(cid, 0.0)
    pipe, won = dd["amount"].sum(), dd.loc[dd["is_won"], "amount"].sum()
    roi = pipe / spend if spend > 0 else float("nan")
    vals = [len(cc), int(cc["is_mql"].sum()), int(cc["is_sql"].sum()), int(cc["has_deal"].sum()), int(cc["is_won"].sum())]
    status = "In progress" if camp["hs_campaign_status"] == "in_progress" else "Completed"
    budget, spend_total = camp["hs_budget_items_sum_amount"], camp["hs_spend_items_sum_amount"]
    used = min(spend_total / budget * 100, 100) if budget else 0

    header = dmc.Group(justify="space-between", align="flex-start", children=[
        dmc.Stack(gap=4, children=[
            dmc.Text(camp["hs_name"], fw=700, size="xl", c=BRAND["dark"], lh=1.2),
            dmc.Group(gap=6, children=[
                dmc.Badge(camp["campaign_type"], color="hsorange", variant="light"),
                dmc.Badge(grp.split(" (")[0], color="gray", variant="outline"),
                dmc.Badge(status, color="teal" if status == "In progress" else "gray", variant="light"),
                dmc.Text(f"{camp['hs_start_date']:%b %d, %Y} – {camp['hs_end_date']:%b %d, %Y}", size="xs", c="dimmed"),
            ]),
        ]),
        html.A(href=CAMPAIGNS_URL, target="_blank", rel="noopener noreferrer", children=dmc.Button(
            "Open in HubSpot", color="hsorange", leftSection=DashIconify(icon="tabler:external-link", width=16))),
    ])
    tiles = dmc.SimpleGrid(cols={"base": 2, "sm": 6}, spacing="sm", children=[
        dmc.Paper(withBorder=True, p="xs", radius="md", children=stat(lbl, v)) for lbl, v in [
            ("Contacts", f"{vals[0]:,}"), ("MQLs", f"{vals[1]:,}"), ("Deals", f"{vals[3]:,}"),
            ("Sourced pipeline", money(pipe)), ("Closed won", money(won)),
            ("Pipeline per $1", "—" if pd.isna(roi) else f"{roi:.1f}×")]
    ])
    budget_row = dmc.Stack(gap=4, children=[
        dmc.Group(justify="space-between", children=[
            dmc.Text("Spend vs budget (to date)", size="xs", c="dimmed"),
            dmc.Text(f"{money(spend_total)} of {money(budget)} · {used:.0f}%", size="xs", fw=600)]),
        dmc.Progress(value=used, color="hsorange", size="md", radius="xl")])

    # contacts-created timeline
    tl = go.Figure()
    if not cc.empty:
        mon = cc.groupby(cc["createdate"].dt.to_period("M").dt.start_time).agg(n=("hs_object_id", "size"),
                                                                                 mql=("is_mql", "sum"))
        tl.add_trace(go.Bar(x=mon.index, y=mon["n"], name="Contacts created", marker_color=BRAND["orange"],
                            hovertemplate="%{y} contacts<extra></extra>"))
        tl.add_trace(go.Bar(x=mon.index, y=mon["mql"], name="Became MQL", marker_color=BRAND["dark"],
                            hovertemplate="%{y} MQLs<extra></extra>"))
        tl.update_layout(barmode="overlay", hovermode="x unified", legend=dict(y=1.1, x=0, xanchor="left"),
                         margin=dict(l=4, r=8, t=24, b=4))
        tl.update_xaxes(showgrid=False, tickformat="%b %y")
        pk = mon["n"].idxmax()
        tl.add_annotation(x=pk, y=mon["n"].max(), text=f"Peak {mon['n'].max()}", showarrow=True, arrowhead=2,
                          ax=0, ay=-22, font=dict(size=10, color=BRAND["dark"]))
    else:
        tl = empty_fig("No contacts in this period")
    # lifecycle funnel
    fn = go.Figure(go.Funnel(
        y=STAGES, x=vals, marker=dict(color=[BRAND["orange"]] * 5, line=dict(color="white", width=1)),
        connector=dict(line=dict(width=0)), textinfo="value+percent previous", textfont=dict(size=11),
        hovertemplate="%{y}: %{x:,}<extra></extra>"))
    fn.update_layout(margin=dict(l=4, r=4, t=8, b=4))
    if not vals[0]:
        fn = empty_fig("No contacts in this period")
    # emails vs average
    em = EMAILS[(EMAILS["campaign"] == cid) & (EMAILS["publishDate"] >= start) & (EMAILS["publishDate"] < end)]
    allm = email_window(start, end)
    if em.empty:
        ef = empty_fig("No marketing emails linked to this campaign")
    else:
        def rts(x):
            return [x["open"].sum() / x["delivered"].sum() * 100, x["click"].sum() / x["delivered"].sum() * 100]
        mine, avg = rts(em), rts(allm)
        ef = go.Figure()
        ef.add_trace(go.Bar(y=["Open rate", "Click rate"], x=mine, orientation="h", name=f"This campaign ({len(em)} sends)",
                            marker_color=BRAND["orange"], text=[f"{v:.1f}%" for v in mine], textposition="outside",
                            hovertemplate="%{y}: %{x:.2f}%<extra></extra>"))
        ef.add_trace(go.Bar(y=["Open rate", "Click rate"], x=avg, orientation="h", name="All marketing emails",
                            marker_color=BRAND["gray"], text=[f"{v:.1f}%" for v in avg], textposition="outside",
                            hovertemplate="%{y}: %{x:.2f}%<extra></extra>"))
        ef.update_layout(barmode="group", margin=dict(l=4, r=24, t=28, b=4), legend=dict(y=1.15, x=0, xanchor="left", font=dict(size=10)))
        ef.update_xaxes(ticksuffix="%", range=[0, max(mine[0], avg[0]) * 1.25])
        ef.update_yaxes(autorange="reversed", showgrid=False)

    # deals
    if dd.empty:
        deals_el = dmc.Text("No deals associated with this campaign's contacts in the period.", size="sm", c="dimmed")
    else:
        head = dmc.TableThead(dmc.TableTr([dmc.TableTh(h) for h in ["Deal", "Stage", "Amount", "Close date", "Contact"]]))
        body = []
        for _, r in dd.head(8).iterrows():
            lbl, colr = STAGE_LABEL.get(r["dealstage"], (r["dealstage"], "gray"))
            body.append(dmc.TableTr([
                dmc.TableTd(dmc.Anchor(r["dealname"], href=deal_url(r["hs_object_id"]), target="_blank", size="xs")),
                dmc.TableTd(dmc.Badge(lbl, color=colr, variant="light", size="sm")),
                dmc.TableTd(dmc.Text(f"${r['amount']:,.0f}", size="xs", fw=600)),
                dmc.TableTd(dmc.Text(f"{r['closedate']:%b %d, %Y}", size="xs")),
                dmc.TableTd(dmc.Anchor("↗", href=contact_url(r["associated_contact_id"]), target="_blank", size="xs",
                                       fw=700)),
            ]))
        deals_el = dmc.ScrollArea(h=250, children=dmc.Table(
            [head, dmc.TableTbody(body)], verticalSpacing=4, highlightOnHover=True, stickyHeader=True))
        if len(dd) > 8:
            deals_el = dmc.Stack(gap=4, children=[deals_el, dmc.Text(f"Top 8 of {len(dd)} deals by amount", size="xs", c="dimmed")])

    def sub_card(title, body, sub=None):
        return dmc.Paper(withBorder=True, p="sm", radius="md", children=[
            dmc.Text(title, fw=600, size="sm", c=BRAND["dark"]),
            dmc.Text(sub, size="xs", c="dimmed") if sub else None, body])
    g = lambda fig, h: dcc.Graph(figure=fig, config={"displayModeBar": False}, style={"height": h})  # noqa: E731
    return dmc.Stack(gap="md", children=[
        header, tiles, budget_row,
        dmc.Grid(gutter="md", children=[
            dmc.GridCol(span={"base": 12, "md": 7}, children=sub_card("Contacts created", g(tl, 230),
                                                                      f"First-touch contacts per month · {PERIODS_LABEL(start, end)}")),
            dmc.GridCol(span={"base": 12, "md": 5}, children=sub_card("Lifecycle funnel", g(fn, 230),
                                                                      "% of previous stage")),
        ]),
        dmc.Grid(gutter="md", children=[
            dmc.GridCol(span={"base": 12, "md": 5}, children=sub_card("Emails vs average", g(ef, 250),
                                                                      "Open and click rate (delivered base)")),
            dmc.GridCol(span={"base": 12, "md": 7}, children=sub_card("Associated deals", deals_el,
                                                                      "Links open the HubSpot deal and contact records")),
        ]),
    ])


def PERIODS_LABEL(start, end):
    return f"{start:%b %Y} – {min(end, TODAY):%b %Y}"


@callback(Output("campaign-modal", "opened"), Output("campaign-modal-body", "children"),
          Input("g-camp", "cellClicked"), State("f-period", "value"), prevent_initial_call=True)
def open_campaign(cell, period):
    if not cell or cell.get("colId") == "open":
        return no_update, no_update
    cid = cell.get("rowId") or (cell.get("data") or {}).get("id")
    if not cid:
        return no_update, no_update
    start, end, _, _ = period_bounds(period)
    return True, campaign_modal_body(str(cid), start, end)



if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 8119)))  # 8050 + app number
