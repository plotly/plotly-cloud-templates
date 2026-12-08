"""SLA & Backlog Monitor for Zendesk Support — a Plotly Dash demo on synthetic data.

Business question: are we keeping our SLAs, and where is the backlog coming from?

Run:  python app.py  →  http://127.0.0.1:8109
"""

import os
from pathlib import Path

import dash_ag_grid as dag
import dash_mantine_components as dmc
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from dash import Dash, Input, Output, State, callback, ctx, dcc, html
from dash.exceptions import PreventUpdate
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
# Real Zendesk agent-workspace URL patterns; the data is synthetic so links go to a placeholder tenant.
ZENDESK_SUBDOMAIN = os.environ.get("ZENDESK_SUBDOMAIN", "yourcompany")
ZD_BASE = f"https://{ZENDESK_SUBDOMAIN}.zendesk.com"
ticket_url = lambda i: f"{ZD_BASE}/agent/tickets/{int(i)}"  # noqa: E731
user_url = lambda i: f"{ZD_BASE}/agent/users/{int(i)}"  # noqa: E731
org_url = lambda i: f"{ZD_BASE}/agent/organizations/{int(i)}"  # noqa: E731
TODAY = pd.Timestamp("2026-11-10")  # "as of" date the synthetic data was generated for
LAUNCH = pd.Timestamp("2026-09-14")  # fictional "v5" product launch baked into the data

# ----------------------------------------------------------------------------- brand
# Zendesk "Kale" (#03363D, the logo color) + Zendesk Garden palette tokens (garden.zendesk.com/design/palette)
BRAND = {
    "kale": "#03363D",        # header / primary
    "kale_800": "#16494F",
    "kale_600": "#4A9999",
    "kale_400": "#97BFBF",
    "kale_100": "#ECF9F9",
    "blue": "#1F73B7",        # Garden blue-700 (interactive)
    "matcha": "#D1F470",      # Zendesk brand accent
    "bg": "#F8F9F9",          # Garden grey-100
    "border": "#D8DCDE",      # Garden grey-300
    "text": "#293239",        # Garden grey-900
    "text_weak": "#5C6970",   # Garden grey-700
    "orange": "#D67305",      # Garden yellow-600
    "grey": "#B0B8BE",        # Garden grey-400
    "success": "#037F52",     # Garden green-700
    "error": "#CD3642",       # Garden red-700
}
FONT = '"IBM Plex Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif'
SERIF = '"Source Serif 4", Georgia, "Times New Roman", serif'
RULE = "#E4DFD5"
SOURCE_NOTE = "Source: Zendesk Support API (synthetic data) · Plotly Dash"

# Economist / FT-ish: white ground, horizontal gridlines only, no axis lines, left-aligned titles
pio.templates["zendesk"] = go.layout.Template(
    layout=dict(
        font=dict(family=FONT, size=12, color=BRAND["text"]),
        colorway=[BRAND["kale"], BRAND["blue"], BRAND["orange"], BRAND["kale_600"], BRAND["grey"]],
        paper_bgcolor="white",
        plot_bgcolor="white",
        margin=dict(l=8, r=16, t=8, b=8),
        xaxis=dict(showgrid=False, showline=False, zeroline=False, automargin=True, ticks="outside",
                   ticklen=4, tickcolor="#9aa3a8"),
        yaxis=dict(gridcolor=RULE, gridwidth=1, showline=False, zeroline=False, automargin=True, ticks=""),
        hoverlabel=dict(bgcolor="white", bordercolor="#9aa3a8", font=dict(family=FONT, color=BRAND["text"], size=12)),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="right", x=1, title=None),
        title=dict(font=dict(family=SERIF, size=17, color="#1c2327"), x=0, xanchor="left", xref="container"),
        bargap=0.2,
    )
)
pio.templates.default = "plotly_white+zendesk"

# SLA policy targets in business minutes (Mon–Fri 08:00–18:00), by ticket priority.
# In Zendesk these live in SLA policies (GET /api/v2/slas/policies); here they are constants.
SLA_TARGETS = {
    "reply": {"urgent": 60, "high": 180, "normal": 480, "low": 1440},
    "full": {"urgent": 960, "high": 1800, "normal": 4800, "low": 7200},
}
METRIC_COL = {"reply": "reply_time_in_minutes", "full": "full_resolution_time_in_minutes"}
METRIC_LABEL = {"reply": "First reply", "full": "Full resolution"}
CHANNEL_LABEL = {"email": "Email", "web": "Web form", "chat": "Chat", "native_messaging": "Messaging",
                 "voice": "Voice"}
CHANNEL_COLOR = {"Email": BRAND["kale"], "Web form": BRAND["blue"], "Chat": BRAND["orange"],
                 "Messaging": BRAND["kale_600"], "Voice": BRAND["grey"]}
OPEN_STATUSES = ["new", "open", "pending", "hold"]
BIZ_OPEN, BIZ_CLOSE = 8 * 60, 18 * 60


def biz_cum(ts) -> np.ndarray:
    """Cumulative business minutes since an epoch; differences give business time between stamps."""
    ts = pd.to_datetime(pd.Series(ts))
    d = ts.dt.normalize().to_numpy().astype("datetime64[D]")
    days = np.busday_count(np.datetime64("2024-01-01"), d)
    mod = (ts.dt.hour * 60 + ts.dt.minute + ts.dt.second / 60).to_numpy()
    part = np.where(np.is_busday(d), np.clip(mod - BIZ_OPEN, 0, BIZ_CLOSE - BIZ_OPEN), 0)
    return days * (BIZ_CLOSE - BIZ_OPEN) + part


# ----------------------------------------------------------------------------- data
def load_data():
    """Return one row per ticket joined to its ticket_metrics, group and assignee, plus groups.

    Today this reads the synthetic CSVs in ./data. Column names are what pandas.json_normalize
    produces from the Zendesk Ticketing API, so a live pull drops straight in:

        import os, requests, pandas as pd
        BASE = f"https://{os.environ['ZENDESK_SUBDOMAIN']}.zendesk.com/api/v2"
        H = {"Authorization": f"Bearer {os.environ['ZENDESK_ACCESS_TOKEN']}"}   # OAuth access token

        def pull(url, key, params=None):
            rows = []
            while url:
                r = requests.get(url, headers=H, params=params, timeout=60).json()
                rows += r[key]; params = None
                url = r.get("after_url") if not r.get("end_of_stream", True) else \\
                      (r.get("links", {}).get("next") if r.get("meta", {}).get("has_more") else None)
            return pd.json_normalize(rows)

        tickets = pull(f"{BASE}/incremental/tickets/cursor", "tickets", {"start_time": 1735689600})
        metrics = pull(f"{BASE}/ticket_metrics", "ticket_metrics", {"page[size]": 100})
        groups  = pull(f"{BASE}/groups", "groups", {"page[size]": 100})
        users   = pull(f"{BASE}/users", "users", {"role": "agent", "page[size]": 100})
    """
    tickets = pd.read_csv(DATA_DIR / "tickets.csv")
    metrics = pd.read_csv(DATA_DIR / "ticket_metrics.csv")
    groups = pd.read_csv(DATA_DIR / "groups.csv")
    users = pd.read_csv(DATA_DIR / "users.csv")
    orgs = pd.read_csv(DATA_DIR / "organizations.csv")

    for frame, cols in ((tickets, ["created_at", "updated_at"]), (metrics, ["solved_at"])):
        for c in cols:
            frame[c] = pd.to_datetime(frame[c], utc=True).dt.tz_localize(None)

    df = tickets.merge(
        metrics.drop(columns=["id", "created_at", "updated_at"]), left_on="id", right_on="ticket_id", how="left",
    ).merge(
        groups[["id", "name"]].rename(columns={"id": "group_id", "name": "group"}), on="group_id", how="left",
    ).merge(
        users[["id", "name"]].rename(columns={"id": "assignee_id", "name": "assignee"}), on="assignee_id", how="left",
    ).merge(
        orgs[["id", "name"]].rename(columns={"id": "organization_id", "name": "organization"}),
        on="organization_id", how="left",
    )
    df["organization"] = df["organization"].fillna("No organization")
    df["reply_at"] = df["created_at"] + pd.to_timedelta(df["reply_time_in_minutes.calendar"], unit="m")
    df["channel"] = df["via.channel"].map(CHANNEL_LABEL).fillna(df["via.channel"])
    df["assignee"] = df["assignee"].fillna("Unassigned")
    df["is_open"] = df["status"].isin(OPEN_STATUSES)
    df["week"] = df["created_at"].dt.to_period("W-SUN").dt.start_time
    df["elapsed_biz"] = biz_cum([TODAY] * len(df)) - biz_cum(df["created_at"])
    for key, col in METRIC_COL.items():
        target = df["priority"].map(SLA_TARGETS[key])
        value = df[f"{col}.business"]
        df[f"{key}_target"] = target
        # achieved / breached / still running (no value yet and target not passed)
        df[f"{key}_state"] = np.select(
            [value.notna() & (value <= target), value.notna() & (value > target), df["elapsed_biz"] > target],
            ["met", "breached", "breached"], "running",
        )
    return df, groups


DF, GROUPS = load_data()
USERS = pd.read_csv(DATA_DIR / "users.csv")
_rated = DF[DF["satisfaction_rating.score"].isin(["good", "bad"])]
ORG_CSAT = (_rated["satisfaction_rating.score"] == "good").groupby(_rated["organization_id"]).agg(["mean", "size"])
GROUP_ORDER = GROUPS["name"].tolist()
WEEKS = pd.date_range("2025-02-03", TODAY, freq="W-MON")  # skip the 2025 warm-up month (backlog starts empty)


def pct(v):
    return "—" if v is None or pd.isna(v) else f"{v:.0%}"


# ----------------------------------------------------------------------------- UI pieces
def kpi(id_, label, tip=None, extra=None):
    return html.Div(className="ed-key", children=[
        html.Div(label, className="ed-key-label", title=tip),
        html.Div(id=f"{id_}-value", className="ed-key-val"),
        html.Div(id=f"{id_}-sub", className="ed-key-sub"),
        extra,
    ])


def spark(id_):
    return dcc.Graph(id=id_, config={"displayModeBar": False}, style={"height": 32, "marginTop": 4})


def graph(id_, height=300):
    return dcc.Graph(id=id_, config={"displayModeBar": False}, style={"height": height})


def chapter(n, title, prose_id, *figures, rule=True):
    return html.Div(children=[
        html.Hr(className="ed-chap-rule") if rule else None,
        html.Div(className="ed-col ed-chap", children=[
            html.Div(f"{n} \u2014", className="ed-chap-n"),
            html.H2(title, className="ed-h2"),
            dcc.Markdown(id=prose_id, className="ed-prose"),
        ]),
        *figures,
    ])


def figure(fig_no, graph_comp, caption, loading=True, cap_id=None):
    kw = {"id": cap_id} if cap_id else {}
    return html.Div(className="ed-figure", children=[
        dcc.Loading(color=BRAND["kale"], children=graph_comp) if loading else graph_comp,
        html.Div(className="ed-fig", children=[f"Figure {fig_no} ", html.Span(caption, **kw)]),
    ])


def code(snippet, lang="python"):
    return dmc.CodeHighlight(code=snippet.strip(), language=lang, withCopyButton=True, mt="xs")


def section(value, icon, title, *body):
    return dmc.AccordionItem(value=value, children=[
        dmc.AccordionControl(title, icon=DashIconify(icon=icon, width=18, color=BRAND["kale"])),
        dmc.AccordionPanel(list(body)),
    ])


P = lambda text: dmc.Text(text, size="sm", mb=6)  # noqa: E731
LI = lambda text: dmc.ListItem(text)  # noqa: E731

CONNECT_DRAWER = dmc.Drawer(
    id="connect-drawer",
    position="right",
    size=560,
    padding="lg",
    title=dmc.Group(gap="xs", children=[
        html.Img(src="/assets/zendesk-logo.svg", alt="Zendesk", height=20),
        dmc.Text("Connect Dash to Zendesk", fw=700, size="lg"),
    ]),
    children=[
        dmc.Text(
            "This demo reads synthetic CSVs whose columns are Zendesk Ticketing API fields (tickets, "
            "ticket_metrics, groups, users), flattened with pandas.json_normalize. Swap load_data() in "
            "app.py for any option below and the rest of the app works unchanged.",
            size="sm", c="dimmed", mb="sm",
        ),
        dmc.Alert(
            title="API tokens are being retired: use OAuth",
            color="yellow", radius="md", mb="md",
            icon=DashIconify(icon="tabler:alert-triangle", width=18),
            children=dmc.Text(size="xs", children=(
                "Zendesk is removing API tokens (the email/token basic-auth scheme). Since 27 Oct 2026 "
                "new tokens can no longer be created. Existing active tokens keep working until "
                "30 Apr 2027 unless they go unused for 30 days. Build new integrations on OAuth access tokens.")),
        ),
        dmc.Accordion(
            multiple=True, value=["prereq", "rest"], variant="separated", radius="md",
            children=[
                section("prereq", "tabler:list-check", "1 · What you need",
                    dmc.List(size="sm", spacing=4, children=[
                        LI("A Zendesk Support / Suite account. The incremental export endpoints are admin-only; "
                           "ticket metrics can be read by agents."),
                        LI("SLA policies (the targets this app checks against) need Support Professional or "
                           "Suite Growth and above."),
                        LI("An OAuth client created in Admin Center (Apps and integrations › APIs). Use the "
                           "client_credentials grant for unattended server jobs, or authorization_code (with "
                           "refresh tokens) when acting for a specific user."),
                        LI("Your subdomain. Every call goes to https://{subdomain}.zendesk.com/api/v2/…"),
                    ]),
                    code('''
# client_credentials: exchange the client id/secret for a short-lived access token
curl -X POST https://$ZENDESK_SUBDOMAIN.zendesk.com/oauth/tokens \\
  -H "Content-Type: application/x-www-form-urlencoded" \\
  --data-urlencode "grant_type=client_credentials" \\
  --data-urlencode "client_id=$ZENDESK_CLIENT_ID" \\
  --data-urlencode "client_secret=$ZENDESK_CLIENT_SECRET" \\
  --data-urlencode "scope=read"
''', lang="bash"),
                ),
                section("rest", "tabler:api", "2 · REST API: Incremental Export + Ticket Metrics",
                    P("For bulk and repeat pulls, use the cursor-based Incremental Ticket Export. Send "
                      "start_time on the first request, then follow after_url until end_of_stream is true. "
                      "Save after_cursor to pick up only changed tickets next time. Reply and resolution "
                      "times come from the Ticket Metrics endpoint (cursor pagination, 100 per page)."),
                    code('''
import os, requests, pandas as pd

BASE = f"https://{os.environ['ZENDESK_SUBDOMAIN']}.zendesk.com/api/v2"
H = {"Authorization": f"Bearer {os.environ['ZENDESK_ACCESS_TOKEN']}"}

# 1) Tickets: cursor-based incremental export (admin, max 1,000 per page)
url = f"{BASE}/incremental/tickets/cursor"
params = {"start_time": 1735689600, "per_page": 1000}   # 2025-01-01 UTC
rows = []
while True:
    r = requests.get(url, headers=H, params=params, timeout=60)
    r.raise_for_status()
    page = r.json()
    rows += page["tickets"]
    if page["end_of_stream"]:
        break
    url, params = page["after_url"], None
tickets = pd.json_normalize(rows)          # → via.channel, satisfaction_rating.score …
next_cursor = page["after_cursor"]         # persist for the next incremental run

# 2) Ticket metrics: reply / resolution times in calendar + business minutes
url, params, rows = f"{BASE}/ticket_metrics", {"page[size]": 100}, []
while url:
    page = requests.get(url, headers=H, params=params, timeout=60).json()
    rows += page["ticket_metrics"]
    url = page["links"]["next"] if page["meta"]["has_more"] else None
    params = None
metrics = pd.json_normalize(rows)   # reply_time_in_minutes.business, reopens …
'''),
                    dmc.List(size="sm", spacing=4, mt="xs", children=[
                        LI("Per-ticket alternative: GET /api/v2/tickets/{ticket_id}/metrics."),
                        LI("The incremental export also documents include=metric_sets to sideload "
                           "metrics with tickets."),
                        LI("Incremental exports don't return the most recent minute, and the start_time "
                           "must be at least one minute in the past."),
                    ]),
                ),
                section("sdk", "tabler:brand-python", "3 · Python: zenpy (community package)",
                    P("Zendesk doesn't publish an official Python SDK. zenpy (pip install zenpy) is a widely "
                      "used community wrapper, maintained on GitHub by facetoe and not by Zendesk. Its "
                      "tickets.incremental() uses the cursor-based export by default."),
                    code('''
import os, pandas as pd
from zenpy import Zenpy
from zenpy.oauth import ClientCredentialsSession

session = ClientCredentialsSession(
    subdomain=os.environ["ZENDESK_SUBDOMAIN"],
    client_id=os.environ["ZENDESK_CLIENT_ID"],
    client_secret=os.environ["ZENDESK_CLIENT_SECRET"],
    scope="read",
)
zd = Zenpy(subdomain=os.environ["ZENDESK_SUBDOMAIN"], session=session)
# (existing API tokens only, until 30 Apr 2027:
#  Zenpy(subdomain=..., email=os.environ["ZENDESK_EMAIL"], token=os.environ["ZENDESK_API_TOKEN"]))

tickets = pd.json_normalize(
    [t.to_dict() for t in zd.tickets.incremental(start_time=1735689600)])
groups = pd.json_normalize([g.to_dict() for g in zd.groups()])
metric = zd.tickets.metrics(100421)        # one ticket's TicketMetric
'''),
                ),
                section("realtime", "tabler:bolt", "4 · Near-real-time: webhooks + triggers",
                    P("Instead of polling, let Zendesk push changes. Create a webhook in Admin Center "
                      "(or POST /api/v2/webhooks). Either subscribe it to Zendesk events, or set its "
                      "subscription to conditional_ticket_events and call it from a trigger such as "
                      "\"Ticket is updated → notify webhook\". Then refresh the cached data."),
                    code('''
import base64, hashlib, hmac, os
from flask import request, abort

SECRET = os.environ["ZENDESK_WEBHOOK_SECRET"].encode()   # GET /api/v2/webhooks/{id}/signing_secret

@server.route("/zendesk/webhook", methods=["POST"])
def zendesk_webhook():
    ts = request.headers.get("X-Zendesk-Webhook-Signature-Timestamp", "")
    sig = request.headers.get("X-Zendesk-Webhook-Signature", "")
    digest = hmac.new(SECRET, ts.encode() + request.get_data(), hashlib.sha256).digest()
    if not hmac.compare_digest(base64.b64encode(digest).decode(), sig):
        abort(401)
    cache.clear()          # e.g. flask-caching: next page load re-pulls the delta
    return "", 204
'''),
                ),
                section("warehouse", "tabler:database", "5 · Via a data warehouse",
                    dmc.List(size="sm", spacing=4, mb="xs", children=[
                        LI("Fivetran Zendesk Support connector. Fivetran doesn't sync ticket_metrics as a raw "
                           "table. Its open-source dbt package (fivetran/dbt_zendesk) rebuilds reply and "
                           "resolution times in the zendesk__ticket_metrics model."),
                        LI("Airbyte Zendesk Support source. It includes tickets, ticket_metrics, groups, users "
                           "and satisfaction_ratings streams, and authenticates with OAuth 2.0 (refresh token)."),
                    ]),
                    code('''
import snowflake.connector, pandas as pd
conn = snowflake.connector.connect(**snowflake_creds)
tickets = pd.read_sql("SELECT * FROM ZENDESK.TICKET", conn)
'''),
                ),
                section("secrets", "tabler:key", "6 · Credentials, scopes & rate limits",
                    dmc.List(size="sm", spacing=4, children=[
                        LI("Keep the client id/secret in environment variables, or in app secrets on Dash "
                           "Enterprise / Plotly Cloud. Never commit them."),
                        LI("Request the narrowest scope: read, or per-resource scopes such as tickets:read. "
                           "client_credentials tokens act as the admin who created the OAuth client."),
                        LI("Access tokens default to 30 minutes, so request a new one when it expires."),
                        LI("Rate limits: the Support API allows 200–700 requests/min depending on plan "
                           "(2,500 with High Volume API or Enterprise Plus). Incremental exports allow 10 "
                           "requests/min (30 with High Volume). On a 429, wait for Retry-After."),
                        LI("Cache pulls (e.g. flask-caching) and use the export cursor so you only fetch "
                           "changed tickets."),
                    ]),
                    code('''
# .env  (local only — add to .gitignore)
ZENDESK_SUBDOMAIN=yourco
ZENDESK_CLIENT_ID=dash_sla_monitor
ZENDESK_CLIENT_SECRET=...
''', lang="bash"),
                ),
                section("embed", "tabler:layout-sidebar-right", "7 · Embed inside Zendesk",
                    P("A Zendesk app (Zendesk Apps Framework) can load an external https URL in an iframe. "
                      "Point a ticket_sidebar (or top_bar) location at the Dash app so agents see SLA context "
                      "next to the ticket. Set signed: true to receive a signed request your server can verify."),
                    code('''
{
  "name": "SLA & Backlog Monitor",
  "author": {"name": "Support Ops", "email": "ops@yourco.com"},
  "defaultLocale": "en",
  "frameworkVersion": "2.0",
  "location": {
    "support": {
      "ticket_sidebar": {"url": "https://dash.yourco.com/sla-monitor/", "flexible": true}
    }
  }
}
''', lang="json"),
                ),
                section("docs", "tabler:book", "8 · Docs & references",
                    dmc.Stack(gap=4, children=[
                        dmc.Anchor(t, href=h, target="_blank", size="sm") for t, h in [
                            ("Security and authentication", "https://developer.zendesk.com/api-reference/introduction/security-and-auth/"),
                            ("Migrating from API tokens to OAuth", "https://developer.zendesk.com/documentation/authentication/oauth-migration/"),
                            ("Announcement: removal of API tokens", "https://support.zendesk.com/hc/en-us/articles/10851263566234"),
                            ("Incremental exports", "https://developer.zendesk.com/api-reference/ticketing/ticket-management/incremental_exports/"),
                            ("Ticket metrics", "https://developer.zendesk.com/api-reference/ticketing/tickets/ticket_metrics/"),
                            ("SLA policies", "https://developer.zendesk.com/api-reference/ticketing/business-rules/sla_policies/"),
                            ("Rate limits", "https://developer.zendesk.com/api-reference/introduction/rate-limits/"),
                            ("Webhooks API", "https://developer.zendesk.com/api-reference/webhooks/webhooks-api/webhooks/"),
                            ("App manifest (ZAF)", "https://developer.zendesk.com/documentation/apps/app-developer-guide/manifest/"),
                            ("zenpy (community, GitHub)", "https://github.com/facetoe/zenpy"),
                            ("Fivetran Zendesk Support connector", "https://fivetran.com/docs/connectors/applications/zendesk"),
                            ("Airbyte Zendesk Support source", "https://docs.airbyte.com/integrations/sources/zendesk-support"),
                            ("Dash Enterprise", "https://plotly.com/dash/"),
                        ]
                    ]),
                ),
            ],
        ),
    ],
)

MASTHEAD = html.Div(className="ed-mast", children=html.Div(className="ed-mast-in", children=[
    html.Img(src="/assets/zendesk-logo.svg", alt="Zendesk", height=22),
    html.Div(className="ed-mast-links", children=[
        dmc.Button("Connect to Zendesk", id="open-drawer", className="ed-link", variant="subtle"),
        *header_buttons("zendesk-sla-backlog-monitor", className="ed-link"),
    ]),
]))

HERO = html.Div(className="ed-col", children=[
    html.Div("SLA & Backlog Monitor", className="ed-kicker"),
    html.H1("Are we keeping our SLAs?", className="ed-h1"),
    html.P("A weekly read on first-reply and resolution targets in Zendesk Support: where attainment is slipping, "
           "where the open backlog is coming from, and which tickets to work first.", className="ed-dek"),
    html.P(className="ed-byline", children=[
        html.B("Support Operations"), f" \u00b7 Week of {TODAY:%d %b %Y} \u00b7 ",
        html.Span("Synthetic data", style={"fontStyle": "italic"}),
        f" \u00b7 Last synced {TODAY:%d %b %Y} 18:00 UTC"]),
    html.Div(className="ed-sentence", children=[
        "Showing ",
        dmc.Select(id="f-group", value="all", allowDeselect=False, variant="unstyled", w=190,
                   data=[{"value": "all", "label": "All groups"}]
                   + [{"value": str(i), "label": n} for i, n in zip(GROUPS["id"], GROUPS["name"])]),
        " measured on ",
        dmc.Select(id="f-metric", value="reply", allowDeselect=False, variant="unstyled", w=190,
                   data=[{"value": "reply", "label": "First reply"}, {"value": "full", "label": "Full resolution"}]),
        ".",
    ]),
    html.P(id="targets-text", className="ed-note"),
    html.P(f"Business hours Mon\u2013Fri 08:00\u201318:00 \u00b7 as of {TODAY:%d %b %Y}", className="ed-note"),
    html.Div(className="ed-xf", children=[
        html.Div(id="xf-chip", children=html.Em("Click any chart mark to filter the table in chapter 5.")),
        dmc.Button("clear filter", id="xf-clear", size="compact-xs", variant="subtle", color="kale", disabled=True,
                   className="ed-link"),
    ]),
])

PILL = lambda kind: {"function": "ZdPill", "kind": kind}  # noqa: E731
GRID_OPTS = {"pagination": True, "paginationPageSize": 12, "paginationPageSizeSelector": False, "animateRows": True,
             "rowHeight": 38, "headerHeight": 36, "tooltipShowDelay": 300, "suppressCellFocus": True,
             "localeText": {"noRowsToShow": "No open tickets for this selection"}}
GRID = dag.AgGrid(
    id="risk-grid",
    getRowId="params.data.id",
    className="ag-theme-alpine ed-grid",
    columnDefs=split_pinned([
        {"headerName": "Ticket", "openByDefault": True, "children": [
            {"field": "url", "headerName": "", "width": 52, "pinned": "left", "sortable": False, "filter": False,
             "resizable": False, "cellRenderer": "ZdLink", "headerTooltip": "Open the ticket in the Zendesk agent workspace"},
            {"field": "id", "headerName": "ID", "width": 104, "pinned": "left", "filter": "agNumberColumnFilter",
             "valueFormatter": {"function": "'#' + params.value"}},
            {"field": "subject", "headerName": "Subject", "minWidth": 230, "flex": 1, "tooltipField": "subject"},
            {"field": "status", "headerName": "Status", "width": 100, "cellRenderer": "ZdPill",
             "cellRendererParams": {"kind": "status"}},
            {"field": "priority", "headerName": "Priority", "width": 100, "cellRenderer": "ZdPill",
             "cellRendererParams": {"kind": "priority"}},
            {"field": "type", "headerName": "Type", "width": 96, "columnGroupShow": "open"},
            {"field": "channel", "headerName": "Channel", "width": 104, "columnGroupShow": "open"},
        ]},
        {"headerName": "Assignment", "openByDefault": False, "children": [
            {"field": "group", "headerName": "Group", "minWidth": 140},
            {"field": "assignee", "headerName": "Assignee", "minWidth": 130, "columnGroupShow": "open"},
            {"field": "organization", "headerName": "Organization", "minWidth": 170, "columnGroupShow": "open",
             "cellRenderer": "ZdTextLink", "cellRendererParams": {"hrefField": "org_url"},
             "headerTooltip": "Requester organization · links to the Zendesk organization record"},
        ]},
        {"headerName": "SLA", "openByDefault": True, "children": [
            {"field": "created", "headerName": "Created", "width": 118, "columnGroupShow": "open", "filter": False},
            {"field": "age_h", "headerName": "Age (bh)", "type": "rightAligned", "width": 96,
             "headerTooltip": "Business hours since the ticket was created (Mon-Fri 08-18)", "filter": "agNumberColumnFilter",
             "valueFormatter": {"function": "d3.format(',.1f')(params.value)"}},
            {"field": "target_h", "headerName": "Target (bh)", "type": "rightAligned", "width": 108,
             "columnGroupShow": "open", "filter": "agNumberColumnFilter",
             "valueFormatter": {"function": "d3.format(',.1f')(params.value)"}},
            {"field": "left_h", "headerName": "Breach countdown", "width": 168, "filter": "agNumberColumnFilter",
             "headerTooltip": "Time left to the SLA target. Bar = share of the target already used",
             "valueFormatter": {"function": "params.value == null ? '' : (params.value < 0 ? d3.format(',.1f')(-params.value) + ' bh over' : d3.format(',.1f')(params.value) + ' bh left')"},
             "cellStyle": {"function": "zdSlaBar(params)"},
             "cellClassRules": {"zd-cell-breached": "params.data.sla_state == 'Breached'",
                                "zd-cell-atrisk": "params.data.sla_state == 'At risk'",
                                "zd-cell-ok": "params.data.sla_state == 'On track'"}},
            {"field": "sla_state", "headerName": "SLA", "width": 104,
             "cellClassRules": {"zd-cell-breached": "params.value == 'Breached'",
                                "zd-cell-atrisk": "params.value == 'At risk'", "zd-cell-ok": "params.value == 'On track'"}},
        ]},
        {"headerName": "Customer", "openByDefault": False, "children": [
            {"field": "org_csat", "headerName": "Org CSAT", "type": "rightAligned", "width": 104,
             "headerTooltip": "Share of this organization's rated tickets that were Good",
             "valueFormatter": {"function": "params.value == null ? '—' : d3.format('.0%')(params.value)"},
             "cellClassRules": {"zd-cell-breached": "params.value != null && params.value < 0.7",
                                "zd-cell-ok": "params.value != null && params.value >= 0.9"}},
            {"field": "org_tickets", "headerName": "Org tickets (90d)", "type": "rightAligned", "width": 130,
             "columnGroupShow": "open", "valueFormatter": {"function": "d3.format(',')(params.value)"}},
        ]},
    ]),
    defaultColDef={"sortable": True, "filter": True, "resizable": True},
    dashGridOptions=GRID_OPTS,
    style={"height": 560},
)

TICKET_MODAL = dmc.Modal(
    id="ticket-modal", size="xl", centered=True, opened=False, padding="lg", radius="md",
    title=dmc.Group(gap="xs", children=[
        html.Img(src="/assets/zendesk-logo.svg", alt="Zendesk", height=18),
        dmc.Text("Ticket detail", fw=700, size="md")]),
    children=dcc.Loading(color=BRAND["kale"], children=html.Div(id="ticket-body")),
)

THEME = {
    "primaryColor": "kale",
    "primaryShade": 6,
    "fontFamily": FONT,
    "headings": {"fontFamily": SERIF},
    "defaultRadius": "sm",
    "colors": {
        # Garden kale scale, with Zendesk Kale #03363D at index 6
        "kale": ["#ECF9F9", "#DAEDED", "#CBE2E1", "#97BFBF", "#6BA4A5", "#4A9999",
                 "#03363D", "#03252A", "#061517", "#060E0E"],
    },
}

app = Dash(__name__, title="SLA & Backlog Monitor · Zendesk",
           external_stylesheets=["https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;0,8..60,700;1,8..60,400&display=swap"])
server = app.server

app.layout = dmc.MantineProvider(theme=THEME, forceColorScheme="light", children=[
    MASTHEAD,
    CONNECT_DRAWER,
    TICKET_MODAL,
    dcc.Store(id="xf"),
    HERO,
    html.Div(className="ed-wide", children=[
        html.Div("Key numbers", className="ed-keys-h"),
        html.Div(className="ed-keys", children=[
            kpi("k-sla", "SLA attainment \u00b7 last 4 weeks",
                "Share of tickets created in the last 28 days that met the SLA target for the selected metric "
                "(ticket_metrics reply_time_in_minutes.business or full_resolution_time_in_minutes.business "
                "vs the policy target). Sparkline: last 13 weeks.", extra=spark("g-sla-spark")),
            kpi("k-backlog", "Open backlog",
                "Tickets with status new, open, pending or hold. Sparkline: Monday snapshots, last 13 weeks.",
                extra=spark("g-bl-spark")),
            kpi("k-risk", "Open tickets breached / at risk",
                "Breached = target already passed. At risk = under 25% of the target left."),
            kpi("k-csat", "CSAT \u00b7 last 90 days",
                "Good / (Good + Bad) from satisfaction_rating.score on tickets created in the last 90 days. "
                "Sparkline: monthly, last 12 months.", extra=spark("g-csat-spark")),
        ]),
    ]),
    chapter(1, "SLA attainment", "ch1-text",
            html.Div(className="ed-wide", children=figure(
                1, graph("g-sla", 470),
                "Weekly share of tickets that met the target, by created week. Click a week to filter the table. "
                "Weeks with fewer than 5 measured tickets are left blank.")), rule=False),
    chapter(2, "Where the backlog comes from", "ch2-text",
            html.Div(className="ed-wide", children=figure(
                2, graph("g-backlog", 640),
                "Backlog snapshot = created minus solved up to each Monday; net flow above zero means the backlog "
                "grows. Click a channel bar to filter the table."))),
    chapter(3, "Which groups breach, and when tickets arrive", "ch3-text",
            html.Div(className="ed-wide ed-two", children=[
                figure(3, graph("g-heat", 400),
                       "Breached / (met + breached) per group and created week; cells under 3 tickets are blank. "
                       "Click a row to filter."),
                figure(4, graph("g-arrival", 400),
                       "Average tickets per hour-of-week slot, last 13 weeks (UTC). Dashed lines mark business hours."),
            ])),
    chapter(4, "How long customers wait", "ch4-text",
            html.Div(className="ed-wide ed-two even", children=[
                figure(5, graph("g-box", 400),
                       "Box = middle 50% of tickets, diamond = median, dashes = SLA target (log scale). "
                       "Click a diamond to filter."),
                figure(6, graph("g-tags", 400),
                       "Tags are space-separated on each ticket. Reopen rate = share of tickets reopened at least once."),
            ])),
    chapter(5, "The tickets to work first", "ch5-text",
            html.Div(className="ed-wide", children=[
                html.Div(className="ed-table-bar", children=[
                    html.Div([html.H3(id="grid-title", className="ed-tbl-title"), html.P(id="grid-sub", className="ed-tbl-sub")]),
                    html.Div(className="ed-tbl-tools", children=[
                        dmc.TextInput(id="grid-q", placeholder="Search tickets\u2026", variant="unstyled"),
                        dmc.Button("Download CSV", id="grid-csv", variant="subtle", className="ed-link"),
                    ]),
                ]),
                GRID,
                html.Div(className="ed-fig", style={"marginTop": 8}, children=[
                    "Table 1 ", html.Span("One row per open ticket. Click a row for the ticket detail, or the arrow to "
                                           "open it in Zendesk. Expand the group headers for more columns.")]),
            ])),
    html.Div(className="ed-col", children=html.Div(
        "Synthetic demo data \u00b7 not affiliated with or endorsed by Zendesk, Inc.", className="ed-foot")),
])
add_why_plotly(app, "zendesk-sla-backlog-monitor", floating=False)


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


def delta(cur, prev, label, good_up=True, pts=True):
    if prev is None or cur is None or pd.isna(prev) or pd.isna(cur):
        return dmc.Text(f"No data {label}", size="xs", c="dimmed")
    diff = cur - prev
    up = diff >= 0
    good = up == good_up
    txt = f"{diff * 100:+.1f} pts" if pts else f"{diff:+,.0f}"
    return dmc.Text(size="xs", children=[
        html.Span(("\u25b2 " if up else "\u25bc ") + txt, style={"fontWeight": 600,
                  "color": BRAND["success"] if good else BRAND["error"]}), f" {label}"], c="dimmed")


def attainment(d, metric):
    s = d[f"{metric}_state"]
    met, br = (s == "met").sum(), (s == "breached").sum()
    return met / (met + br) if met + br else float("nan")


def backlog_series(d):
    created = np.searchsorted(np.sort(d["created_at"].to_numpy()), WEEKS.to_numpy())
    solved = np.searchsorted(np.sort(d["solved_at"].dropna().to_numpy()), WEEKS.to_numpy())
    return pd.Series(created - solved, index=WEEKS)


PRIORITIES = ["urgent", "high", "normal", "low"]
XF_KINDS = {"channel": "Channel", "group": "Group", "priority": "Priority", "tag": "Tag", "week": "Created week",
            "slot": "Arrival slot"}
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SLA_GOAL = 0.90
FADED = 0.35


def xf_is(xf, kind):
    return xf["value"] if xf and xf.get("kind") == kind else None


def xf_label(xf):
    v = xf["value"]
    if xf["kind"] == "week":
        v = f"week of {pd.Timestamp(v):%d %b %Y}"
    elif xf["kind"] == "slot":
        wd, hr = v.split("|")
        v = f"{'any day' if wd == '*' else wd} {hr}:00"
    return f"{XF_KINDS[xf['kind']]}: {v}"


def weekly_attain(d, metric, weeks):
    s = d[f"{metric}_state"]
    g = d.assign(met=s == "met", br=s == "breached").groupby("week")[["met", "br"]].sum().reindex(weeks, fill_value=0)
    n = g["met"] + g["br"]
    rate = (g["met"] / n.where(n > 0)).where(n >= 5)
    return rate, n, g["br"]


def full_weeks():
    return WEEKS[:-1] if WEEKS[-1] > TODAY - pd.Timedelta(days=7) else WEEKS  # drop partial week


def style_fig(fig, title, top=64, bottom=44):
    """Editorial finish: left-aligned in-figure title and a bottom-left source note."""
    fig.update_layout(title=dict(text=title, x=0, xanchor="left", xref="container", y=0.99, yanchor="top",
                                 font=dict(family=SERIF, size=17, color="#1c2327")))
    m = fig.layout.margin
    fig.update_layout(margin=dict(l=m.l or 8, r=m.r or 16, t=(m.t or 8) + top, b=(m.b or 8) + bottom))
    lm, bm = (m.l or 8), (m.b or 8) + bottom
    fig.add_annotation(text=SOURCE_NOTE, xref="paper", yref="paper", x=0, y=0, xanchor="left", yanchor="bottom",
                       xshift=-lm, yshift=-bm + 2, showarrow=False, font=dict(size=10.5, color=BRAND["text_weak"]))
    return fig


def fig_sla(d, metric, xf=None):
    if d.empty:
        return empty_fig()
    weeks = full_weeks()
    rate, n, br = weekly_attain(d, metric, weeks)
    if rate.notna().sum() == 0:
        return empty_fig()
    roll = rate.rolling(4, min_periods=2).mean()
    lo = max(0.0, min(rate.min(), SLA_GOAL) - 0.08)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.8, 0.2], vertical_spacing=0.04)
    fig.add_hrect(y0=lo, y1=SLA_GOAL, fillcolor=BRAND["error"], opacity=0.06, line_width=0, row=1, col=1)
    fig.add_trace(go.Scatter(
        x=weeks, y=rate, name="Weekly attainment", mode="lines+markers", connectgaps=True,
        line=dict(color=BRAND["kale"], width=2.5), marker=dict(size=7, line=dict(color="white", width=1.5),
        color=[BRAND["error"] if (v < SLA_GOAL) else BRAND["kale"] for v in rate.fillna(1)]),
        customdata=np.column_stack([n, br]),
        hovertemplate="<b>Week of %{x|%d %b %Y}</b><br>Attainment %{y:.1%}<br>%{customdata[1]:.0f} breached of "
                      "%{customdata[0]:.0f} measured<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=weeks, y=roll, name="4-week average", mode="lines", line=dict(color=BRAND["orange"], width=1.5, dash="dot"),
        hovertemplate="4-wk avg %{y:.1%}<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Bar(
        x=weeks, y=n, name="Tickets measured", marker_color=BRAND["kale_400"], showlegend=False,
        hovertemplate="%{y:,} tickets measured<extra></extra>"), row=2, col=1)
    fig.add_hline(y=SLA_GOAL, line=dict(color=BRAND["success"], width=1.5, dash="dash"), row=1, col=1,
                  annotation_text=f"Target {SLA_GOAL:.0%}", annotation_position="top left",
                  annotation_font=dict(size=11, color=BRAND["success"]))
    fig.add_annotation(x=weeks[0], y=lo, xref="x", yref="y", text="Below target", showarrow=False, xanchor="left",
                       yanchor="bottom", font=dict(size=10, color=BRAND["error"]))
    worst = rate.idxmin()
    fig.add_annotation(x=worst, y=rate.min(), xref="x", yref="y", text=f"Low: {rate.min():.0%}", showarrow=True,
                       arrowhead=2, arrowcolor=BRAND["error"], ax=40, ay=-34,
                       font=dict(size=11, color=BRAND["error"]), bgcolor="white", bordercolor=BRAND["error"],
                       borderpad=3)
    last = rate.dropna()
    fig.add_annotation(x=last.index[-1], y=last.iloc[-1], xref="x", yref="y", text=f"Latest: {last.iloc[-1]:.0%}",
                       showarrow=True, arrowhead=2, arrowcolor=BRAND["kale"], ax=-50, ay=-30,
                       font=dict(size=11, color=BRAND["kale"]), bgcolor="white", bordercolor=BRAND["kale"], borderpad=3)
    fig.add_vline(x=LAUNCH, line=dict(color=BRAND["error"], width=1, dash="dash"))
    fig.add_annotation(x=LAUNCH, y=1, yref="paper", text="v5 launch", showarrow=False, xanchor="right", yanchor="top",
                       font=dict(size=11, color=BRAND["error"]), xshift=-4)
    wk = xf_is(xf, "week")
    if wk:
        w0 = pd.Timestamp(wk)
        fig.add_vrect(x0=w0, x1=w0 + pd.Timedelta(days=7), fillcolor=BRAND["kale"], opacity=0.12, line_width=0)
    fig.update_xaxes(showgrid=False)
    fig.update_xaxes(
        rangeselector=dict(buttons=[dict(count=3, label="3M", step="month", stepmode="backward"),
                                    dict(count=6, label="6M", step="month", stepmode="backward"),
                                    dict(count=1, label="YTD", step="year", stepmode="todate"),
                                    dict(step="all", label="All")],
                           x=0, y=1.1, bgcolor=BRAND["bg"], activecolor=BRAND["kale_100"],
                           bordercolor=BRAND["border"], font=dict(size=11)),
        row=1, col=1)
    fig.update_xaxes(tickformat="%b %Y", dtick="M2", ticklabelmode="period", row=2, col=1)
    fig.update_yaxes(tickformat=".0%", range=[lo, 1.02], row=1, col=1)
    fig.update_yaxes(title=dict(text="tickets", font=dict(size=10)), row=2, col=1)
    fig.update_layout(hovermode="x unified", margin=dict(t=48), legend=dict(y=1.12), uirevision="sla")
    return fig


def fig_backlog(d, xf=None):
    if d.empty:
        return empty_fig()
    created = d.groupby(["week", "channel"]).size().unstack(fill_value=0).reindex(WEEKS, fill_value=0)
    solved = d.dropna(subset=["solved_at"]).assign(
        sw=lambda x: x["solved_at"].dt.to_period("W-SUN").dt.start_time).groupby("sw").size()
    solved = solved.reindex(WEEKS, fill_value=0)
    backlog = backlog_series(d)
    lw = full_weeks()
    net = (created.sum(axis=1) - solved).loc[lw]
    sel = xf_is(xf, "channel")

    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.3, 0.45, 0.25], vertical_spacing=0.07,
                        subplot_titles=("Open backlog (Monday snapshot)", "Created by channel vs solved",
                                        "Net flow: created minus solved"))
    fig.update_annotations(font=dict(size=11, color=BRAND["text_weak"]), x=0, xanchor="left")
    fig.add_trace(go.Scatter(
        x=backlog.index, y=backlog.values, name="Open backlog", mode="lines", fill="tozeroy",
        line=dict(color=BRAND["kale"], width=2), fillcolor="rgba(3,54,61,0.12)", showlegend=False,
        hovertemplate="%{x|%d %b %Y}<br>Open backlog: %{y:,}<extra></extra>"), row=1, col=1)
    for ch, color in CHANNEL_COLOR.items():
        if ch in created:
            fig.add_trace(go.Bar(
                x=lw, y=created.loc[lw, ch], name=ch, marker_color=color, customdata=[ch] * len(lw),
                opacity=1 if sel in (None, ch) else FADED, marker_line=dict(color="white", width=0.5),
                hovertemplate=f"{ch}: %{{y:,}}<extra></extra>"), row=2, col=1)
    fig.add_trace(go.Scatter(
        x=lw, y=solved.loc[lw], name="Solved", mode="lines",
        line=dict(color=BRAND["text"], width=2, dash="dot"),
        hovertemplate="Solved: %{y:,}<extra></extra>"), row=2, col=1)
    fig.add_trace(go.Scatter(
        x=lw, y=net.clip(lower=0), mode="lines", fill="tozeroy", showlegend=False, line=dict(color=BRAND["error"], width=1),
        fillcolor="rgba(205,54,66,0.35)", customdata=net, hovertemplate="Net flow: %{customdata:+,}<extra></extra>"),
        row=3, col=1)
    fig.add_trace(go.Scatter(
        x=lw, y=net.clip(upper=0), mode="lines", fill="tozeroy", showlegend=False, line=dict(color=BRAND["success"], width=1),
        fillcolor="rgba(3,127,82,0.30)", hoverinfo="skip"), row=3, col=1)
    # insights
    peak = backlog.idxmax()
    fig.add_annotation(x=peak, y=backlog.max(), xref="x", yref="y", text=f"Peak backlog: {backlog.max():,}",
                       showarrow=True, arrowhead=2, ax=-60, ay=-8, font=dict(size=11, color=BRAND["kale"]),
                       bgcolor="white", bordercolor=BRAND["kale"], borderpad=3)
    fig.add_vrect(x0=LAUNCH, x1=min(LAUNCH + pd.Timedelta(weeks=6), TODAY), fillcolor=BRAND["error"], opacity=0.07,
                  line_width=0, row="all", col=1)
    fig.add_vline(x=LAUNCH, line=dict(color=BRAND["error"], width=1, dash="dash"))
    fig.add_annotation(x=LAUNCH, y=1, yref="paper", text="v5 launch surge", showarrow=False, xanchor="left",
                       yanchor="top", font=dict(size=11, color=BRAND["error"]), xshift=4)
    fig.update_layout(barmode="stack", hovermode="x unified", bargap=0.15, uirevision="backlog",
                      legend=dict(y=1.06, traceorder="normal"), margin=dict(t=44))
    fig.update_xaxes(showgrid=False, tickformat="%b\n%Y", dtick="M2", ticklabelmode="period")
    fig.update_xaxes(
        rangeselector=dict(buttons=[dict(count=3, label="3M", step="month", stepmode="backward"),
                                    dict(count=6, label="6M", step="month", stepmode="backward"),
                                    dict(step="all", label="All")],
                           x=0, y=1.13, bgcolor=BRAND["bg"], activecolor=BRAND["kale_100"],
                           bordercolor=BRAND["border"], font=dict(size=11)), row=1, col=1)
    fig.update_yaxes(rangemode="tozero")
    fig.update_yaxes(zeroline=True, zerolinecolor=BRAND["border"], rangemode="normal", row=3, col=1)
    return fig


def fig_heat(metric, group_name, xf=None):
    start = WEEKS[-27]
    d = DF[(DF["week"] >= start) & (DF["week"] < WEEKS[-1])]
    s = d[f"{metric}_state"]
    agg = d.assign(met=s == "met", br=s == "breached").groupby(["group", "week"])[["met", "br"]].sum()
    agg["n"] = agg["met"] + agg["br"]
    agg["rate"] = np.where(agg["n"] >= 3, agg["br"] / agg["n"].where(agg["n"] > 0), np.nan)
    rate = agg["rate"].unstack().reindex(GROUP_ORDER)
    n = agg["n"].unstack().reindex(GROUP_ORDER).reindex(columns=rate.columns).fillna(0)
    br = agg["br"].unstack().reindex(GROUP_ORDER).reindex(columns=rate.columns).fillna(0)
    sel = xf_is(xf, "group")
    marked = {g for g in (group_name, sel) if g}
    labels = [f"<b>{g}</b>" if g in marked else g for g in rate.index]
    fig = go.Figure(go.Heatmap(
        z=rate.values, x=rate.columns, y=labels, zmin=0, zmax=0.8, xgap=2, ygap=2,
        colorscale=[[0, "#FFF2F3"], [0.25, "#F2A1A8"], [0.6, BRAND["error"]], [1, "#671219"]],
        customdata=np.dstack([1 - rate.values, br.values, n.values]),
        texttemplate="%{z:.0%}", textfont=dict(size=8),
        hovertemplate="<b>%{y}</b> · week of %{x|%d %b}<br>Breach rate %{z:.0%} · attainment %{customdata[0]:.0%}"
                      "<br>%{customdata[1]:.0f} breached of %{customdata[2]:.0f}<extra></extra>",
        colorbar=dict(title=dict(text="Breach", side="right"), tickformat=".0%", thickness=10, len=0.9,
                      outlinewidth=0),
    ))
    for g in marked:
        if g in list(rate.index):
            i = list(rate.index).index(g)
            fig.add_shape(type="rect", xref="paper", x0=0, x1=1, y0=i - 0.5, y1=i + 0.5,
                          line=dict(color=BRAND["kale"], width=2))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False, tickformat="%d %b", dtick=4 * 7 * 86400000)
    fig.add_vline(x=LAUNCH - pd.Timedelta(days=3.5), line=dict(color=BRAND["text"], width=1, dash="dot"))
    fig.add_annotation(x=LAUNCH - pd.Timedelta(days=3.5), y=1.0, yref="paper", text="v5 launch", showarrow=False,
                       xanchor="left", yanchor="bottom", font=dict(size=10, color=BRAND["text"]))
    fig.update_layout(margin=dict(t=20))
    return fig


def fig_arrival(d, xf=None):
    d = d[d["created_at"] >= TODAY - pd.Timedelta(weeks=13)]
    if d.empty:
        return empty_fig()
    z = (d.groupby([d["created_at"].dt.weekday, d["created_at"].dt.hour]).size()
         .unstack(fill_value=0).reindex(index=range(7), columns=range(24), fill_value=0)) / 13
    hours = [f"{h:02d}" for h in range(24)]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.22, 0.78], vertical_spacing=0.03)
    fig.add_trace(go.Bar(x=hours, y=z.sum(axis=0).values, marker_color=BRAND["kale_400"], showlegend=False,
                         hovertemplate="%{x}:00 · %{y:.1f} tickets / week (all days)<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Heatmap(
        z=z.values, x=hours, y=DAYS, xgap=1, ygap=1,
        colorscale=[[0, "#FFFFFF"], [0.15, BRAND["kale_100"]], [0.5, BRAND["kale_600"]], [1, BRAND["kale"]]],
        text=[["" if v < 0.5 else f"{v:.0f}" for v in row] for row in z.values], texttemplate="%{text}",
        textfont=dict(size=8),
        hovertemplate="%{y} %{x}:00<br>%{z:.1f} tickets / week<extra></extra>",
        colorbar=dict(thickness=10, len=0.75, y=0.4, outlinewidth=0)), row=2, col=1)
    for x in (7.5, 17.5):
        fig.add_vline(x=x, line=dict(color=BRAND["orange"], width=1, dash="dash"))
    fig.add_annotation(x=12.5, y=1, yref="y domain", xref="x", text="business hours", showarrow=False,
                       yanchor="bottom", font=dict(size=10, color=BRAND["orange"]))
    sl = xf_is(xf, "slot")
    if sl:
        wd, hr = sl.split("|")
        x0, x1 = (int(hr) - 0.5, int(hr) + 0.5)
        if wd == "*":
            fig.add_shape(type="rect", xref="x2", yref="y2 domain", x0=x0, x1=x1, y0=0, y1=1,
                          line=dict(color=BRAND["orange"], width=2))
        elif wd in DAYS:
            r = DAYS.index(wd)
            fig.add_shape(type="rect", xref="x2", yref="y2", x0=x0, x1=x1, y0=r - 0.5, y1=r + 0.5,
                          line=dict(color=BRAND["orange"], width=2))
    fig.update_yaxes(autorange="reversed", showgrid=False, row=2, col=1)
    fig.update_yaxes(showgrid=False, showticklabels=False, row=1, col=1)
    fig.update_xaxes(showgrid=False, dtick=3, title=dict(text="Hour of day (UTC)", font=dict(size=11)), row=2, col=1)
    fig.update_xaxes(showgrid=False, row=1, col=1)
    fig.update_layout(margin=dict(t=14), bargap=0.1)
    return fig


def fig_box(d, metric, xf=None):
    col = f"{METRIC_COL[metric]}.business"
    d = d[(d["created_at"] >= TODAY - pd.Timedelta(weeks=13))].dropna(subset=[col])
    if d.empty:
        return empty_fig()
    unit = 1 if metric == "reply" else 60
    sel = xf_is(xf, "priority")
    fig = go.Figure()
    meds = []
    for i, pri in enumerate(PRIORITIES):
        v = d.loc[d["priority"] == pri, col]
        if v.empty:
            continue
        v = (v / unit).clip(lower=0.5 if metric == "reply" else 0.05)
        target = SLA_TARGETS[metric][pri] / unit
        fade = sel not in (None, pri)
        fig.add_trace(go.Box(
            y=v, x=[pri.capitalize()] * len(v), name=pri.capitalize(), marker=dict(color=BRAND["kale"], size=3, opacity=0.5),
            fillcolor="rgba(3,54,61,0.15)", line=dict(width=1.5), boxpoints="outliers", showlegend=False,
            opacity=FADED if fade else 1, hoverinfo="skip"))
        breached = (v > target).mean()
        meds.append((pri, v.median(), v.quantile(0.9), breached, len(v), target))
        fig.add_shape(type="line", xref="x", yref="y", x0=i - 0.4, x1=i + 0.4, y0=target, y1=target,
                      line=dict(color=BRAND["error"], width=2, dash="dash"))
        fig.add_annotation(x=i + 0.4, y=np.log10(target), xref="x", yref="y", text=f"SLA {target:g}" + ("m" if unit == 1 else "h"),
                           showarrow=False, xanchor="left", font=dict(size=10, color=BRAND["error"]), xshift=3)
    if meds:
        fig.add_trace(go.Scatter(
            x=[m[0].capitalize() for m in meds], y=[m[1] for m in meds], mode="markers+text", showlegend=False,
            marker=dict(symbol="diamond", size=12, color="white", line=dict(color=BRAND["kale"], width=2)),
            text=[f"{m[1]:,.0f}{'m' if unit == 1 else 'h'}" if m[1] >= 1 else f"{m[1]:.1f}" for m in meds],
            textposition="middle left", textfont=dict(size=10), cliponaxis=False,
            customdata=[[m[0], m[2], m[3], m[4]] for m in meds],
            hovertemplate="<b>%{x}</b> · median %{y:,.1f} " + ("min" if unit == 1 else "h") +
                          "<br>p90 %{customdata[1]:,.0f}<br>%{customdata[2]:.0%} over target · n=%{customdata[3]:,}"
                          "<extra></extra>"))
    if metric == "reply":
        ticks, labels = [1, 5, 15, 60, 180, 480, 1440, 4320], ["1m", "5m", "15m", "1h", "3h", "8h", "24h", "72h"]
    else:
        ticks, labels = [0.25, 1, 4, 16, 30, 80, 120, 400], ["15m", "1h", "4h", "16h", "30h", "80h", "120h", "400h"]
    fig.update_yaxes(type="log", tickvals=ticks, ticktext=labels, title=dict(text="business time", font=dict(size=11)))
    fig.update_xaxes(showgrid=False, categoryorder="array", categoryarray=[p.capitalize() for p in PRIORITIES],
                     range=[-0.6, 3.9])
    fig.update_layout(margin=dict(t=14, r=40), boxmode="overlay")
    return fig


def fig_tags(d, xf=None):
    d = d[d["created_at"] >= TODAY - pd.Timedelta(weeks=26)]
    if d.empty:
        return empty_fig()
    ex = d.assign(tag=d["tags"].fillna("").str.split()).explode("tag").dropna(subset=["tag"])
    ex = ex[ex["tag"] != ""]
    if ex.empty:
        return empty_fig()
    avg = (d["reopens"] > 0).mean()
    t = ex.groupby("tag").agg(n=("id", "size"), re=("reopens", lambda s: (s > 0).mean()),
                              open=("is_open", "sum"))
    t = t.sort_values("n", ascending=False).head(10).iloc[::-1]
    hot = t["re"] >= 2 * avg
    sel = xf_is(xf, "tag")
    op = [1 if sel in (None, tg) else FADED for tg in t.index]
    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, column_widths=[0.55, 0.45], horizontal_spacing=0.04,
                        subplot_titles=("Tickets", "Reopen rate"))
    fig.add_trace(go.Bar(y=t.index, x=t["n"], orientation="h", marker=dict(color=BRAND["kale"], opacity=op),
                         text=[f"{v:,}" for v in t["n"]], textposition="outside", cliponaxis=False,
                         customdata=t["open"],
                         hovertemplate="<b>%{y}</b><br>%{x:,} tickets · %{customdata:,} still open<extra></extra>",
                         showlegend=False), 1, 1)
    fig.add_trace(go.Bar(y=t.index, x=t["re"], orientation="h",
                         marker=dict(color=[BRAND["error"] if h else BRAND["grey"] for h in hot], opacity=op),
                         text=[f"{v:.0%}" for v in t["re"]], textposition="outside", cliponaxis=False,
                         hovertemplate="<b>%{y}</b><br>Reopened: %{x:.0%}<extra></extra>", showlegend=False), 1, 2)
    fig.add_vline(x=avg, line=dict(color=BRAND["text_weak"], width=1, dash="dot"), row=1, col=2,
                  annotation_text=f"avg {avg:.0%}", annotation_position="bottom right",
                  annotation_font=dict(size=10, color=BRAND["text_weak"]))
    fig.update_xaxes(showticklabels=False, showgrid=False)
    fig.update_xaxes(range=[0, t["n"].max() * 1.22], row=1, col=1)
    fig.update_xaxes(range=[0, max(t["re"].max() * 1.3, avg * 2.4, 0.05)], row=1, col=2)
    fig.update_yaxes(showgrid=False)
    fig.update_annotations(font=dict(size=11, color=BRAND["text_weak"]), selector=dict(xref="x domain"))
    fig.update_layout(margin=dict(t=24, r=24))
    return fig


def fig_csat_spark(d):
    """Monthly CSAT, last 12 full months, as a tiny line (hover for values)."""
    months = pd.period_range((TODAY - pd.DateOffset(months=12)).to_period("M"), TODAY.to_period("M") - 1, freq="M")
    r = d[d["satisfaction_rating.score"].isin(["good", "bad"])]
    m = (r.assign(good=r["satisfaction_rating.score"] == "good")
         .groupby(r["created_at"].dt.to_period("M"))["good"].agg(["mean", "size"]).reindex(months))
    fig = go.Figure(go.Scatter(
        x=months.to_timestamp(), y=m["mean"], mode="lines+markers", connectgaps=True,
        line=dict(color=BRAND["kale"], width=1.5), marker=dict(size=3),
        customdata=m["size"].fillna(0), hovertemplate="%{x|%b %Y}: %{y:.0%} (%{customdata:.0f})<extra></extra>"))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False, range=[0.5, 1.02])
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=44, hoverlabel=dict(font_size=11))
    return fig


def fmt_min(m):
    if m is None or pd.isna(m):
        return "—"
    if m < 60:
        return f"{m:.0f} min"
    if m < 1440:
        return f"{m / 60:.1f} h"
    return f"{m / 1440:.1f} d"


def fmt_bh(m):
    return "—" if m is None or pd.isna(m) else f"{m / 60:.1f} bh"


def fmt_ts(t):
    return "—" if t is None or pd.isna(t) else f"{t:%d %b %Y %H:%M}"


def fig_timeline(r):
    """Gantt-style business-time bars (created -> first reply -> solved) against the SLA targets."""
    el = float(r["elapsed_biz"])
    rep_v, full_v = r["reply_time_in_minutes.business"], r["full_resolution_time_in_minutes.business"]
    rep_t, full_t = SLA_TARGETS["reply"][r["priority"]], SLA_TARGETS["full"][r["priority"]]
    replied, solved = pd.notna(rep_v), pd.notna(full_v)
    rows = [("First reply SLA", rep_t), ("Resolution SLA", full_t)]
    fig = go.Figure()
    # first reply row
    r_len = float(rep_v) if replied else el
    r_col = (BRAND["success"] if r_len <= rep_t else BRAND["error"]) if replied else (
        BRAND["error"] if el > rep_t else BRAND["orange"])
    fig.add_trace(go.Bar(y=["First reply SLA"], x=[r_len / 60], base=[0], orientation="h", width=0.5,
                         marker_color=r_col, name="Waiting for first reply" if not replied else "Time to first reply",
                         hovertemplate="%{x:.1f} business hours<extra>" + ("Time to first reply" if replied else "Still waiting") + "</extra>"))
    # resolution row: wait for reply, then work to resolution (or still running)
    if replied:
        fig.add_trace(go.Bar(y=["Resolution SLA"], x=[float(rep_v) / 60], base=[0], orientation="h", width=0.5,
                             marker_color=BRAND["kale_400"], name="Waiting for reply",
                             hovertemplate="%{x:.1f} bh waiting for first reply<extra></extra>"))
        end = float(full_v) if solved else el
        fig.add_trace(go.Bar(y=["Resolution SLA"], x=[max(end - float(rep_v), 0) / 60], base=[float(rep_v) / 60],
                             orientation="h", width=0.5,
                             marker_color=BRAND["kale"] if solved else BRAND["orange"],
                             name="Reply to solved" if solved else "Still open",
                             hovertemplate="%{x:.1f} bh<extra>" + ("Reply to solved" if solved else "Still open") + "</extra>"))
        f_len = end
    else:
        fig.add_trace(go.Bar(y=["Resolution SLA"], x=[el / 60], base=[0], orientation="h", width=0.5,
                             marker_color=BRAND["orange"], name="Still open",
                             hovertemplate="%{x:.1f} bh<extra>Still open</extra>"))
        f_len = el
    fig.add_trace(go.Scatter(
        y=[x[0] for x in rows], x=[x[1] / 60 for x in rows], mode="markers+text", name="SLA target",
        marker=dict(symbol="diamond", size=14, color="white", line=dict(color=BRAND["error"], width=2.5)),
        text=[f"target {x[1] / 60:g} bh" for x in rows], textposition="top center", textfont=dict(size=10, color=BRAND["error"]),
        hovertemplate="SLA target %{x:g} business hours<extra></extra>"))
    for y, ln, tg in (("First reply SLA", r_len, rep_t), ("Resolution SLA", f_len, full_t)):
        over = ln - tg
        fig.add_annotation(x=ln / 60, y=y, xanchor="left", yanchor="middle", showarrow=False, xshift=6,
                           text=f"{'+' if over > 0 else ''}{over / 60:.1f} bh vs target",
                           font=dict(size=10, color=BRAND["error"] if over > 0 else BRAND["success"]))
    xmax = max(r_len, f_len, rep_t, full_t) / 60 * 1.3
    fig.update_xaxes(title=dict(text="business hours since created", font=dict(size=11)), range=[0, xmax])
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_layout(barmode="overlay", height=230, margin=dict(l=8, r=16, t=30, b=8), legend=dict(y=1.18))
    return fig


def fig_load(r):
    d = DF[(DF["is_open"]) & (DF["group_id"] == r["group_id"]) & (DF["assignee"] != "Unassigned")]
    load = d.groupby("assignee").size().sort_values()
    if load.empty:
        return empty_fig("No open tickets in this group")
    fig = go.Figure(go.Bar(
        y=load.index, x=load.values, orientation="h", text=load.values, textposition="outside", cliponaxis=False,
        marker_color=[BRAND["kale"] if a == r["assignee"] else BRAND["kale_400"] for a in load.index],
        hovertemplate="<b>%{y}</b><br>%{x} open tickets<extra></extra>"))
    fig.add_vline(x=load.mean(), line=dict(color=BRAND["text_weak"], width=1, dash="dot"),
                  annotation_text=f"team avg {load.mean():.1f}", annotation_font=dict(size=10),
                  annotation_position="bottom right")
    fig.update_xaxes(showgrid=False, showticklabels=False, range=[0, load.max() * 1.25])
    fig.update_yaxes(showgrid=False)
    fig.update_layout(height=max(120, 34 * len(load) + 30), margin=dict(l=8, r=16, t=10, b=8))
    return fig


STATUS_COLOR = {"new": "yellow", "open": "red", "pending": "blue", "hold": "gray", "solved": "teal", "closed": "gray"}
PRI_COLOR = {"urgent": "red", "high": "orange", "normal": "gray", "low": "gray"}


def ticket_detail(tid):
    row = DF[DF["id"] == tid]
    if row.empty:
        return dmc.Text("Ticket not found", c="dimmed")
    r = row.iloc[0]
    org_n = DF[(DF["organization_id"] == r["organization_id"])]
    org_c = ORG_CSAT["mean"].get(r["organization_id"], np.nan)
    rep_v, full_v = r["reply_time_in_minutes.business"], r["full_resolution_time_in_minutes.business"]
    rep_t, full_t = SLA_TARGETS["reply"][r["priority"]], SLA_TARGETS["full"][r["priority"]]
    solved = pd.notna(r["solved_at"])
    age = ((r["solved_at"] if solved else TODAY) - r["created_at"]).total_seconds() / 60
    tiles = [
        ("Time to solve" if solved else "Age", fmt_min(age), "created to solved" if solved else "calendar time, still open"),
        ("First reply", fmt_bh(rep_v) if pd.notna(rep_v) else "Waiting", f"target {rep_t / 60:g} bh · {r['reply_state']}"),
        ("Resolution", fmt_bh(full_v) if pd.notna(full_v) else "Open", f"target {full_t / 60:g} bh · {r['full_state']}"),
        ("Org CSAT", pct(org_c), f"{int(ORG_CSAT['size'].get(r['organization_id'], 0))} ratings · {len(org_n):,} tickets"),
    ]
    tiles_ui = dmc.SimpleGrid(cols={"base": 2, "sm": 4}, spacing="sm", children=[
        html.Div(className="zd-tile", children=[
            dmc.Text(a, size="xs", c="dimmed", fw=600), dmc.Text(b, fz=20, fw=700, lh=1.2),
            dmc.Text(c, size="xs", c="dimmed")]) for a, b, c in tiles])
    tags = [t for t in str(r["tags"]).split() if t and t != "nan"]
    others = (org_n[org_n["id"] != tid].sort_values("created_at", ascending=False).head(5))
    # dmc.Table's `data` prop only takes plain values, so build rows explicitly to embed links and badges
    others_ui = dmc.Table(
        striped=False, highlightOnHover=True, verticalSpacing=4, fz="xs",
        children=[
            dmc.TableThead(dmc.TableTr([dmc.TableTh(h) for h in ["Ticket", "Subject", "Status", "Created"]])),
            dmc.TableTbody([dmc.TableTr([
                dmc.TableTd(dmc.Anchor(f"#{x.id}", href=ticket_url(x.id), target="_blank", size="xs")),
                dmc.TableTd(x.subject),
                dmc.TableTd(dmc.Badge(x.status, size="xs", variant="light",
                                      color=STATUS_COLOR.get(x.status, "gray"))),
                dmc.TableTd(f"{x.created_at:%d %b %Y}"),
            ]) for x in others.itertuples()]),
        ],
    ) if len(others) else dmc.Text("No other tickets from this organization", size="sm", c="dimmed")
    assignee_open = int(((DF["is_open"]) & (DF["assignee_id"] == r["assignee_id"])).sum()) if pd.notna(r["assignee_id"]) else 0
    load_ui = (dcc.Graph(figure=fig_load(r), config={"displayModeBar": False}, style={"height": "auto"})
               if r["assignee"] != "Unassigned" else dmc.Text("Unassigned: no agent load to show", size="sm", c="dimmed"))
    url = ticket_url(r["id"])
    return dmc.Stack(gap="md", children=[
        dmc.Group(justify="space-between", align="flex-start", wrap="nowrap", children=[
            dmc.Stack(gap=4, children=[
                dmc.Text(f"#{r['id']} · {r['subject']}", fw=700, fz=20, lh=1.25),
                dmc.Group(gap=6, children=[
                    dmc.Badge(r["status"], color=STATUS_COLOR.get(r["status"], "gray")),
                    dmc.Badge(r["priority"], color=PRI_COLOR[r["priority"]], variant="filled"),
                    dmc.Badge(r["type"], variant="outline", color="gray"),
                    dmc.Badge(r["channel"], variant="light", color="kale"),
                ]),
                dmc.Text(f"{r['group']} · {r['assignee']} · {r['organization']} · created {fmt_ts(r['created_at'])} · "
                         f"updated {fmt_ts(r['updated_at'])}", size="xs", c="dimmed"),
            ]),
            html.A(href=url, target="_blank", rel="noopener noreferrer", style={"textDecoration": "none"}, children=
                   dmc.Button("Open in Zendesk", color="kale",
                              leftSection=DashIconify(icon="tabler:external-link", width=16))),
        ]),
        tiles_ui,
        dmc.Stack(gap=2, children=[
            dmc.Text("Metrics timeline vs SLA target", fw=600, size="sm"),
            dmc.Text(f"Created {fmt_ts(r['created_at'])} → first reply {fmt_ts(r['reply_at'])} → solved "
                     f"{fmt_ts(r['solved_at'])}", size="xs", c="dimmed"),
            dcc.Graph(figure=fig_timeline(r), config={"displayModeBar": False}, style={"height": 230}),
        ]),
        dmc.Group(gap=6, children=[dmc.Text("Tags", size="sm", fw=600)] + (
            [dmc.Badge(t, variant="light", color="gray", className="zd-tag", tt="none") for t in tags] or
            [dmc.Text("none", size="xs", c="dimmed")])),
        dmc.SimpleGrid(cols={"base": 1, "md": 2}, spacing="md", children=[
            dmc.Stack(gap=4, children=[
                dmc.Text(f"Recent tickets from {r['organization']}", fw=600, size="sm"),
                others_ui,
                dmc.Anchor("Open organization in Zendesk", href=org_url(r["organization_id"]), target="_blank", size="xs"),
            ]),
            dmc.Stack(gap=4, children=[
                dmc.Text(f"Open load in {r['group']}", fw=600, size="sm"),
                dmc.Text(f"{r['assignee']} has {assignee_open} open tickets", size="xs", c="dimmed"),
                load_ui,
                dmc.Anchor("Open assignee in Zendesk", href=user_url(r["assignee_id"]), target="_blank", size="xs")
                if pd.notna(r["assignee_id"]) else None,
            ]),
        ]),
    ])


def click_to_xf(kind_graph, click, current):
    """Translate a clickData payload into a cross-filter dict (clicking the active value again clears it)."""
    try:
        pt = click["points"][0]
    except (TypeError, KeyError, IndexError):
        return False
    cd = pt.get("customdata")
    cd = cd[0] if isinstance(cd, list) and cd else cd
    if kind_graph == "backlog":
        if not isinstance(cd, str):
            return False
        new = {"kind": "channel", "value": cd}
    elif kind_graph == "sla":
        new = {"kind": "week", "value": str(pd.Timestamp(pt["x"]).date())}
    elif kind_graph == "heat":
        new = {"kind": "group", "value": str(pt["y"]).replace("<b>", "").replace("</b>", "")}
    elif kind_graph == "arrival":
        hr = str(pt["x"])
        new = {"kind": "slot", "value": f"{'*' if pt.get('curveNumber') == 0 else pt['y']}|{hr}"}
    elif kind_graph == "box":
        pri = str(pt.get("x", "")).lower()
        if pri not in PRIORITIES:
            return False
        new = {"kind": "priority", "value": pri}
    else:
        new = {"kind": "tag", "value": str(pt["y"])}
    return None if current == new else new


@callback(
    Output("xf", "data"), Output("xf-clear", "disabled"), Output("xf-chip", "children"),
    Input("g-sla", "clickData"), Input("g-backlog", "clickData"), Input("g-heat", "clickData"),
    Input("g-arrival", "clickData"), Input("g-box", "clickData"), Input("g-tags", "clickData"),
    Input("xf-clear", "n_clicks"), State("xf", "data"), prevent_initial_call=True,
)
def set_xf(c_sla, c_back, c_heat, c_arr, c_box, c_tag, _clear, current):
    trig = ctx.triggered_id
    clicks = {"g-sla": ("sla", c_sla), "g-backlog": ("backlog", c_back), "g-heat": ("heat", c_heat),
              "g-arrival": ("arrival", c_arr), "g-box": ("box", c_box), "g-tags": ("tag", c_tag)}
    if trig == "xf-clear":
        new = None
    elif trig in clicks:
        kind, click = clicks[trig]
        if not click:
            raise PreventUpdate
        new = click_to_xf(kind, click, current)
        if new is False:
            raise PreventUpdate
    else:
        raise PreventUpdate
    chip = (dmc.Badge(f"Filtered by {xf_label(new)}", size="lg", variant="light", color="kale",
                      leftSection=DashIconify(icon="tabler:filter", width=14))
            if new else dmc.Text("Click any chart to filter the table", size="xs", c="dimmed"))
    return new, new is None, chip


@callback(Output("ticket-modal", "opened"), Output("ticket-body", "children"),
          Input("risk-grid", "cellClicked"), prevent_initial_call=True)
def open_ticket(click):
    if not click or click.get("colId") in ("url", "organization"):
        raise PreventUpdate
    tid = click.get("rowId") or (click.get("data") or {}).get("id")
    try:
        tid = int(tid)
    except (TypeError, ValueError):
        raise PreventUpdate
    return True, ticket_detail(tid)


@callback(Output("risk-grid", "dashGridOptions"), Input("grid-q", "value"))
def quick_filter(q):
    return {**GRID_OPTS, "quickFilterText": q or ""}


@callback(Output("risk-grid", "exportDataAsCsv"), Output("risk-grid", "csvExportParams"),
          Input("grid-csv", "n_clicks"), prevent_initial_call=True)
def export_csv(_):
    return True, {"fileName": "zendesk-sla-tickets.csv"}


def apply_xf(risk, xf):
    if not xf:
        return risk
    k, v = xf["kind"], xf["value"]
    if k == "channel":
        return risk[risk["channel"] == v]
    if k == "group":
        return risk[risk["group"] == v]
    if k == "priority":
        return risk[risk["priority"] == v]
    if k == "tag":
        return risk[risk["tags"].fillna("").str.split().map(lambda ts: v in ts).astype(bool)]
    if k == "week":
        return risk[risk["week"] == pd.Timestamp(v)]
    if k == "slot":
        wd, hr = v.split("|")
        m = risk["created_at"].dt.hour == int(hr)
        if wd != "*":
            m &= risk["created_at"].dt.weekday == (DAYS.index(wd) if wd in DAYS else -1)
        return risk[m]
    return risk


def spark_fig(x, y, fill=False):
    fig = go.Figure(go.Scatter(x=x, y=y, mode="lines", fill="tozeroy" if fill else None, connectgaps=True,
                               line=dict(color=BRAND["kale"], width=1.5), fillcolor="rgba(3,54,61,0.10)",
                               hovertemplate="%{x|%d %b}: %{y:,.4g}<extra></extra>"))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=44, hoverlabel=dict(font_size=11))
    return fig


@callback(
    Output("targets-text", "children"),
    Output("k-sla-value", "children"), Output("k-sla-sub", "children"),
    Output("k-backlog-value", "children"), Output("k-backlog-sub", "children"),
    Output("k-risk-value", "children"), Output("k-risk-sub", "children"),
    Output("k-csat-value", "children"), Output("k-csat-sub", "children"),
    Output("g-backlog", "figure"), Output("g-heat", "figure"), Output("g-arrival", "figure"),
    Output("g-box", "figure"), Output("g-tags", "figure"),
    Output("risk-grid", "rowData"), Output("grid-title", "children"),
    Output("g-csat-spark", "figure"), Output("g-sla", "figure"), Output("g-sla-spark", "figure"),
    Output("g-bl-spark", "figure"), Output("grid-sub", "children"), Output("ch5-text", "children"),
    Input("f-group", "value"), Input("f-metric", "value"), Input("xf", "data"),
)
def update(group, metric, xf):
    metric = metric if metric in METRIC_COL else "reply"
    d = DF
    group_name = None
    if group and group != "all":
        d = d[d["group_id"].astype(str) == str(group)]
        match = GROUPS.loc[GROUPS["id"].astype(str) == str(group), "name"]
        group_name = match.iat[0] if len(match) else None

    tg = SLA_TARGETS[metric]
    targets = f"{METRIC_LABEL[metric]} targets · " + " · ".join(
        f"{p.capitalize()} {m / 60:g} bh" for p, m in tg.items())

    # --- KPI: SLA attainment, last 28 days vs prior 28
    cur = d[d["created_at"] >= TODAY - pd.Timedelta(days=28)]
    prev = d[(d["created_at"] >= TODAY - pd.Timedelta(days=56)) & (d["created_at"] < TODAY - pd.Timedelta(days=28))]
    a_cur, a_prev = attainment(cur, metric), attainment(prev, metric)
    k_sla_sub = delta(a_cur, a_prev, "vs prior 4 weeks")
    wk = full_weeks()[-13:]
    rate13, _, _ = weekly_attain(d, metric, wk) if len(d) else (pd.Series(dtype=float),) * 3
    sla_spark = spark_fig(rate13.index, rate13.values) if len(rate13) else empty_fig("")

    # --- KPI: backlog now vs 4 weeks ago
    open_ = d[d["is_open"]]
    bl = backlog_series(d) if len(d) else pd.Series(dtype=float)
    k_bl_sub = (delta(len(open_), bl.iloc[-5], "vs 4 weeks ago", good_up=False, pts=False)
                if len(bl) > 5 else dmc.Text("—", size="xs", c="dimmed"))
    status_mix = open_["status"].value_counts()
    k_bl_sub = dmc.Stack(gap=0, children=[k_bl_sub, dmc.Text(
        " · ".join(f"{status_mix.get(s, 0)} {s}" for s in OPEN_STATUSES), size="xs", c="dimmed")])
    bl_spark = spark_fig(bl.index[-13:], bl.values[-13:], fill=True) if len(bl) else empty_fig("")

    # --- at-risk grid + KPI
    col = f"{METRIC_COL[metric]}.business"
    risk = open_[open_[col].isna()].copy() if metric == "reply" else open_.copy()
    risk["target"] = risk[f"{metric}_target"]
    risk["left"] = risk["target"] - risk["elapsed_biz"]
    risk["sla_state"] = np.select([risk["left"] < 0, risk["left"] < 0.25 * risk["target"]],
                                  ["Breached", "At risk"], "On track")
    order = {"At risk": 0, "Breached": 1, "On track": 2}
    risk = risk.assign(o=risk["sla_state"].map(order),
                       k=np.where(risk["sla_state"] == "Breached", -risk["left"], risk["left"]))
    risk = risk.sort_values(["o", "k"])
    n_br, n_ar = (risk["sla_state"] == "Breached").sum(), (risk["sla_state"] == "At risk").sum()
    k_risk = f"{n_br:,} / {n_ar:,}" if len(risk) else "—"
    k_risk_sub = dmc.Stack(gap=4, children=[
        dmc.Text(("Awaiting first reply: " if metric == "reply" else "Unsolved: ") + f"{len(risk):,} tickets",
                 size="xs", c="dimmed"),
        dmc.Text(f"{n_br / len(risk):.0%} of the list is past its target" if len(risk) else "", size="xs", c="dimmed"),
    ])
    shown = apply_xf(risk, xf)
    recent90 = DF[DF["created_at"] >= TODAY - pd.Timedelta(days=90)].groupby("organization_id").size()
    rows = shown.assign(
        url=shown["id"].map(ticket_url),
        org_url=shown["organization_id"].map(org_url),
        created=shown["created_at"].dt.strftime("%d %b %H:%M"),
        age_h=(shown["elapsed_biz"] / 60).round(1),
        target_h=(shown["target"] / 60).round(1),
        left_h=(shown["left"] / 60).round(1),
        used_pct=(shown["elapsed_biz"] / shown["target"]).round(3),
        org_csat=shown["organization_id"].map(ORG_CSAT["mean"]).round(3),
        org_tickets=shown["organization_id"].map(recent90).fillna(0).astype(int),
    )[["url", "id", "subject", "status", "priority", "type", "channel", "group", "assignee", "organization",
       "org_url", "created", "age_h", "target_h", "left_h", "used_pct", "sla_state", "org_csat",
       "org_tickets"]]
    rows = rows.astype(object).where(rows.notna(), None).to_dict("records")
    base_sub = ("At risk = under 25% of the target left · at-risk first, then breached · business hours (bh)")
    grid_sub = f"{len(rows):,} of {len(risk):,} tickets · " + base_sub

    # --- KPI: CSAT
    def csat(frame):
        r = frame["satisfaction_rating.score"]
        g, b = (r == "good").sum(), (r == "bad").sum()
        return (g / (g + b) if g + b else float("nan")), g + b

    c_cur, n_cur = csat(d[d["created_at"] >= TODAY - pd.Timedelta(days=90)])
    c_prev, _ = csat(d[(d["created_at"] >= TODAY - pd.Timedelta(days=180)) &
                       (d["created_at"] < TODAY - pd.Timedelta(days=90))])
    k_csat_sub = dmc.Stack(gap=0, children=[delta(c_cur, c_prev, "vs prior 90 days"),
                                            dmc.Text(f"{n_cur:,} ratings (good / bad)", size="xs", c="dimmed")])

    return (
        targets,
        pct(a_cur), k_sla_sub,
        f"{len(open_):,}", k_bl_sub,
        k_risk, k_risk_sub,
        pct(c_cur), k_csat_sub,
        style_fig(fig_backlog(d, xf), "Open backlog, weekly tickets created and solved", top=60),
        style_fig(fig_heat(metric, group_name, xf), "Breach rate by group and created week"),
        style_fig(fig_arrival(d, xf), "When tickets arrive: average per hour of the week"),
        style_fig(fig_box(d, metric, xf), ("Time to first reply by priority" if metric == "reply"
                                           else "Time to full resolution by priority")),
        style_fig(fig_tags(d, xf), "Top tags: volume and reopen rate"),
        rows,
        "Open tickets awaiting first reply" if metric == "reply" else "Unsolved tickets vs the full-resolution SLA",
        fig_csat_spark(d),
        style_fig(fig_sla(d, metric, xf), f"Weekly SLA attainment, {METRIC_LABEL[metric].lower()}", top=56),
        sla_spark, bl_spark, grid_sub,
        f"Of **{len(risk):,}** {'tickets still awaiting a first reply' if metric == 'reply' else 'unsolved tickets'}, "
        f"**{n_br:,}** are already past their target and **{n_ar:,}** have under a quarter of it left. "
        "The table puts the at-risk tickets first, then the breached ones, with the breach countdown shaded.",
    )


@callback(Output("ch1-text", "children"), Output("ch2-text", "children"), Output("ch3-text", "children"),
          Output("ch4-text", "children"), Input("f-group", "value"), Input("f-metric", "value"))
def prose(group, metric):
    metric = metric if metric in METRIC_COL else "reply"
    d = DF if not group or group == "all" else DF[DF["group_id"].astype(str) == str(group)]
    label = METRIC_LABEL[metric].lower()
    if d.empty:
        return ("No data for this selection.",) * 4
    cur = d[d["created_at"] >= TODAY - pd.Timedelta(days=28)]
    prev = d[(d["created_at"] >= TODAY - pd.Timedelta(days=56)) & (d["created_at"] < TODAY - pd.Timedelta(days=28))]
    a_cur, a_prev = attainment(cur, metric), attainment(prev, metric)
    rate, _, _ = weekly_attain(d, metric, full_weeks())
    gap = a_cur - SLA_GOAL
    t1 = (f"Over the last four weeks **{pct(a_cur)}** of tickets met the {label} SLA, "
          f"{'up' if a_cur >= a_prev else 'down'} **{abs(a_cur - a_prev) * 100:.1f} points** on the four weeks before, "
          f"and **{abs(gap) * 100:.1f} points** {'above' if gap >= 0 else 'below'} our {SLA_GOAL:.0%} goal.")
    if rate.notna().any():
        t1 += (f" The weakest week was the one starting **{rate.idxmin():%d %b %Y}**, at **{rate.min():.0%}**. "
               f"The v5 launch on {LAUNCH:%d %b} is the line to watch in the figure below.")
    bl = backlog_series(d)
    open_n = int(d["is_open"].sum())
    recent = d[d["created_at"] >= TODAY - pd.Timedelta(weeks=4)]["channel"].value_counts(normalize=True)
    t2 = (f"**{open_n:,}** tickets are open today. The backlog peaked at **{int(bl.max()):,}** in the week of "
          f"**{bl.idxmax():%d %b %Y}**. ")
    if len(recent):
        t2 += (f"Over the last four weeks **{recent.index[0]}** supplied **{recent.iloc[0]:.0%}** of new tickets. "
               "Net flow below shows whether we are solving as fast as work arrives.")
    start = WEEKS[-27]
    h = DF[(DF["week"] >= start) & (DF["week"] < WEEKS[-1])]
    if group and group != "all":
        h = h[h["group_id"].astype(str) == str(group)]
    s_ = h[f"{metric}_state"]
    g = h.assign(br=s_ == "breached", m=s_ == "met").groupby("group")[["br", "m"]].sum()
    g = g[(g["br"] + g["m"]) >= 20]
    g["r"] = g["br"] / (g["br"] + g["m"])
    arr = d[d["created_at"] >= TODAY - pd.Timedelta(weeks=13)]
    t3 = ""
    if len(g):
        top = g["r"].idxmax()
        t3 += f"Over the last 26 weeks **{top}** breached the most, at a rate of **{g['r'].max():.0%}**. "
    if len(arr):
        slot = arr.groupby([arr["created_at"].dt.weekday, arr["created_at"].dt.hour]).size()
        (wd, hr), n = slot.idxmax(), slot.max()
        t3 += (f"Tickets peak on **{DAYS[wd]} at {hr:02d}:00 UTC**, averaging **{n / 13:.0f}** an hour. "
               f"**{(arr['created_at'].dt.hour.between(8, 17)).mean():.0%}** arrive inside business hours.")
    col = f"{METRIC_COL[metric]}.business"
    w = d[(d["created_at"] >= TODAY - pd.Timedelta(weeks=13))].dropna(subset=[col])
    t4 = ""
    if len(w):
        med = w.groupby("priority")[col].median()
        unit, u = (1, "min") if metric == "reply" else (60, "h")
        if "urgent" in med.index:
            t4 += (f"Urgent tickets have a median {label} of **{med['urgent'] / unit:,.0f} {u}** against a target of "
                   f"**{SLA_TARGETS[metric]['urgent'] / unit:g} {u}**. ")
        if "normal" in med.index:
            t4 += (f"Normal tickets sit at **{med['normal'] / unit:,.0f} {u}** against **{SLA_TARGETS[metric]['normal'] / unit:g} {u}**. ")
    ex = d[d["created_at"] >= TODAY - pd.Timedelta(weeks=26)]
    ex = ex.assign(tag=ex["tags"].fillna("").str.split()).explode("tag").dropna(subset=["tag"])
    ex = ex[ex["tag"] != ""]
    if len(ex):
        t = ex.groupby("tag").agg(n=("id", "size"), re=("reopens", lambda x: (x > 0).mean())).sort_values("n", ascending=False).head(10)
        t4 += f"Among the ten busiest tags, **{t['re'].idxmax()}** is reopened most often, at **{t['re'].max():.0%}**."
    return t1, t2, t3, t4


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 8109)))  # 8050 + app number
