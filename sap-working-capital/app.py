"""Working Capital Overview for SAP S/4HANA — a Plotly Dash demo on synthetic data.

Business question: where is our working capital tied up (receivables and inventory),
by company code and plant?

Run:  python app.py  →  http://127.0.0.1:8076
"""

import os
import re
from pathlib import Path
from urllib.parse import quote

import dash_ag_grid as dag
import dash_mantine_components as dmc
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from dash import Dash, Input, Output, State, callback, ctx, dcc, html, no_update
from dash_iconify import DashIconify
from plotly.colors import sample_colorscale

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

# Base URL of your Fiori launchpad. The record links below use intent-based navigation
# (#<SemanticObject>-<action>?<params>). The semantic objects/actions (Customer-displayFactSheet,
# SalesOrder-displayFactSheet, AccountingDocument-displayFactSheet, Material-displayFactSheet) depend on the
# tenant's FLP catalog and business-role assignments; adjust them to the intents your users actually have.
S4_FLP_URL = os.environ.get("S4_FLP_URL", "https://my-s4.example.com/sap/bc/ui2/flp").rstrip("/")


def customer_url(customer):
    return f"{S4_FLP_URL}#Customer-displayFactSheet?Customer={quote(str(customer))}"


def sales_order_url(so):
    return f"{S4_FLP_URL}#SalesOrder-displayFactSheet?SalesOrder={quote(str(so))}"


def journal_entry_url(doc, cc, fy):
    return (f"{S4_FLP_URL}#AccountingDocument-displayFactSheet?AccountingDocument={quote(str(doc))}"
            f"&CompanyCode={quote(str(cc))}&FiscalYear={quote(str(fy))}")


def material_url(material):
    return f"{S4_FLP_URL}#Material-displayFactSheet?Material={quote(str(material))}"


# ----------------------------------------------------------------------------- brand (SAP Fiori Horizon)
BRAND = {
    "blue": "#0070F2",        # sapBrandColor (Horizon)
    "blue_dark": "#0057D2",
    "shell": "#00144A",       # deep SAP blue for the shell bar
    "bg": "#F5F6F7",          # sapBackgroundColor
    "border": "#D9D9D9",
    "text": "#1D2D3E",        # sapTextColor
    "text_weak": "#556B82",   # sapContent_LabelColor
    "critical": "#E76500",    # sapCriticalColor
    "success": "#256F3A",     # sapPositiveColor
    "error": "#AA0808",       # sapNegativeColor
}
# "72" is SAP's typeface and isn't on Google Fonts; Noto Sans is the closest open match.
FONT = '"Noto Sans", Arial, Helvetica, sans-serif'

# Fixed company-code colors (Horizon chart palette, ordered)
CC_INFO = {
    "1010": ("Germany", "EUR", "#5899DA"),
    "1110": ("United Kingdom", "GBP", "#E8743B"),
    "1710": ("United States", "USD", "#19A979"),
    "1810": ("Canada", "CAD", "#ED4A7B"),
}
CCS = list(CC_INFO)
CC_SHORT = {"1010": "DE", "1110": "UK", "1710": "US", "1810": "CA"}
PLANT_INFO = {"1010": ("Hamburg", "1010"), "1020": ("Stuttgart", "1010"), "1110": ("Leeds", "1110"),
              "1710": ("Palo Alto", "1710"), "1720": ("Houston", "1710"), "1810": ("Toronto", "1810")}
FX_TO_EUR = {"EUR": 1.0, "GBP": 1 / 0.86, "USD": 1 / 1.09, "CAD": 1 / 1.50}  # fixed demo rates
COGS_RATIO = 0.68  # cost of goods sold as a share of billed revenue (demo assumption)
SLOW_DAYS = 180
DSO_TARGET = 45  # days, demo target
IDLE_SCALE = [[0, "#7AC7FF"], [0.5, "#0070F2"], [1, "#00144A"]]  # one hue, light → dark

BUCKETS = ["Not yet due", "1–30 days", "31–60 days", "61–90 days", "> 90 days"]
BUCKET_COLORS = ["#A6E0FF", "#FFC847", "#F58B00", "#D24500", "#AA0808"]

FIORI_COLORS = ["#5899DA", "#E8743B", "#19A979", "#ED4A7B", "#945ECF"]  # Fiori analytical palette
_AX = dict(gridcolor="#E5E5E5", griddash="dash", gridwidth=1, linecolor="#BFBFBF", zeroline=False,
           automargin=True, ticks="outside", tickcolor="#BFBFBF", ticklen=4,
           tickfont=dict(family=FONT, size=12, color=BRAND["text_weak"]))
pio.templates["sap"] = go.layout.Template(
    layout=dict(
        font=dict(family=FONT, size=12, color=BRAND["text"]),
        colorway=FIORI_COLORS,
        paper_bgcolor="white",
        plot_bgcolor="white",
        margin=dict(l=8, r=16, t=8, b=8),
        xaxis=_AX,
        yaxis=_AX,
        hoverlabel=dict(bgcolor="#354A5F", bordercolor="#354A5F",
                        font=dict(family=FONT, size=12, color="white")),
        legend=dict(orientation="h", yanchor="top", y=-0.14, xanchor="center", x=0.5, title=None,
                    font=dict(family=FONT, size=12)),
        bargap=0.3,
    )
)
pio.templates.default = "plotly_white+sap"


# ----------------------------------------------------------------------------- data
def load_data():
    """Return (ar_items, sales_orders, plant_stock) with EUR amounts added.

    Today this reads the synthetic CSVs in ./data. To go live, read the same columns from
    S/4HANA's released OData APIs (see the "Connect" drawer for auth and paging):

        import os, requests
        BASE = os.environ["S4_BASE_URL"] + "/sap/opu/odata/sap"
        s = requests.Session()
        s.auth = (os.environ["S4_USER"], os.environ["S4_PASSWORD"])  # communication user
        def odata(path, select, flt=None):
            rows, skip = [], 0
            while True:
                p = {"$select": select, "$top": 5000, "$skip": skip, "$format": "json"}
                if flt: p["$filter"] = flt
                page = s.get(f"{BASE}/{path}", params=p).json()["d"]["results"]
                rows += page; skip += 5000
                if len(page) < 5000: return pd.DataFrame(rows)

        ar = odata("API_OPLACCTGDOCITEMCUBE_SRV/A_OperationalAcctgDocItemCube",
                   "CompanyCode,FiscalYear,AccountingDocument,AccountingDocumentItem,Customer,"
                   "PostingDate,NetDueDate,ClearingDate,AmountInCompanyCodeCurrency,CompanyCodeCurrency",
                   "FinancialAccountType eq 'D'")
        so = odata("API_SALES_ORDER_SRV/A_SalesOrder",
                   "SalesOrder,SalesOrganization,SoldToParty,SalesOrderDate,TotalNetAmount,"
                   "TransactionCurrency,OverallDeliveryStatus,OverallOrdReltdBillgStatus")
        stock = odata("API_MATERIAL_STOCK_SRV/A_MatlStkInAcctMod",
                      "Material,Plant,StorageLocation,MatlWrhsStkQtyInMatlBaseUnit,MaterialBaseUnit")
        # + StandardPrice from API_PRODUCT_SRV/A_ProductValuation and the latest MATDOC PostingDate
        # per Material/Plant/StorageLocation (e.g. from a CDS view or Datasphere) for slow movers.
    """
    ar = pd.read_csv(DATA_DIR / "ar_items.csv", dtype={"CompanyCode": str, "Customer": str,
                                                       "AccountingDocument": str},
                     parse_dates=["PostingDate", "NetDueDate", "ClearingDate"])
    customers = pd.read_csv(DATA_DIR / "customers.csv", dtype={"Customer": str, "CompanyCode": str})
    ar = ar.merge(customers[["Customer", "CustomerName"]], on="Customer", how="left")
    ar["AmountEUR"] = ar["AmountInCompanyCodeCurrency"] * ar["CompanyCodeCurrency"].map(FX_TO_EUR)

    so = pd.read_csv(DATA_DIR / "sales_orders.csv", dtype={"SalesOrganization": str, "SalesOrder": str},
                     parse_dates=["SalesOrderDate"])
    so["AmountEUR"] = so["TotalNetAmount"] * so["TransactionCurrency"].map(FX_TO_EUR)

    stock = pd.read_csv(DATA_DIR / "plant_stock.csv", dtype={"Plant": str, "StorageLocation": str},
                        parse_dates=["LastMovementPostingDate"])
    stock["CompanyCode"] = stock["Plant"].map(lambda p: PLANT_INFO[p][1])
    stock["ValueEUR"] = stock["MatlWrhsStkQtyInMatlBaseUnit"] * stock["StandardPrice"] * \
        stock["Currency"].map(FX_TO_EUR)
    stock["DaysSinceMovement"] = (TODAY - stock["LastMovementPostingDate"]).dt.days
    return ar, so, stock


AR, SO, STOCK = load_data()
CUST = pd.read_csv(DATA_DIR / "customers.csv", dtype={"Customer": str, "CompanyCode": str})
COUNTRY_OF = dict(zip(CUST["Customer"], CUST["Country"]))


def money(v: float) -> str:
    if v is None or pd.isna(v):
        return "—"
    if abs(v) >= 1e6:
        return f"€{v / 1e6:,.1f}M"
    if abs(v) >= 1e3:
        return f"€{v / 1e3:,.0f}K"
    return f"€{v:,.0f}"


def ar_balance(ar: pd.DataFrame, t: pd.Timestamp) -> pd.DataFrame:
    """Items open at key date t (posted on/before t and not cleared by t)."""
    return ar[(ar["PostingDate"] <= t) & (ar["ClearingDate"].isna() | (ar["ClearingDate"] > t))]


def dso_at(ar: pd.DataFrame, t: pd.Timestamp) -> float:
    rev = ar.loc[(ar["PostingDate"] > t - pd.Timedelta(days=90)) & (ar["PostingDate"] <= t), "AmountEUR"].sum()
    return float("nan") if rev == 0 else ar_balance(ar, t)["AmountEUR"].sum() / rev * 90


DSO_DATES = list(pd.date_range("2025-03-31", TODAY, freq="ME")) + [TODAY]


def _subset(k):
    return AR if k == "ALL" else AR[AR["CompanyCode"] == k]


def overdue_at(ar: pd.DataFrame, t: pd.Timestamp) -> float:
    bal = ar_balance(ar, t)
    return bal.loc[bal["NetDueDate"] < t, "AmountEUR"].sum()


DSO_TREND = pd.DataFrame({k: [dso_at(_subset(k), t) for t in DSO_DATES] for k in ["ALL"] + CCS}, index=DSO_DATES)
OD_TREND = pd.DataFrame({k: [overdue_at(_subset(k), t) for t in DSO_DATES] for k in ["ALL"] + CCS}, index=DSO_DATES)


def aging_bucket(days_overdue: pd.Series) -> pd.Series:
    return pd.cut(days_overdue, [-10_000, 0, 30, 60, 90, 100_000], labels=BUCKETS)


OPEN = ar_balance(AR, TODAY).copy()
OPEN["DaysOverdue"] = (TODAY - OPEN["NetDueDate"]).dt.days
OPEN["Bucket"] = aging_bucket(OPEN["DaysOverdue"])


# ----------------------------------------------------------------------------- UI pieces
def info(text):
    """Small (i) icon with a tooltip explaining a metric or its S/4HANA source field."""
    return dmc.Tooltip(
        label=text, multiline=True, w=270, withArrow=True, position="bottom", openDelay=150,
        children=html.Span(DashIconify(icon="tabler:info-circle", width=15, color=BRAND["text_weak"]),
                           style={"display": "inline-flex", "cursor": "help"}))


def panel(title, children, subtitle=None, subtitle_id=None, tip=None, actions=None, **kw):
    """Fiori panel: 4px radius, 1px #D9D9D9 border, toolbar header with a divider, no shadow."""
    return html.Div(className="fiori-panel", **kw, children=[
        html.Div(className="fiori-panel-bar", children=[
            html.Div(className="fiori-panel-titles", children=[
                html.Div([html.Span(title, className="fiori-panel-title"), info(tip) if tip else None],
                         className="fiori-panel-titleline"),
                html.Span(subtitle, className="fiori-panel-sub", **({"id": subtitle_id} if subtitle_id else {}))
                if (subtitle or subtitle_id) else None,
            ]),
            html.Div(actions, className="fiori-panel-actions") if actions else None,
        ]),
        html.Div(children, className="fiori-panel-body"),
    ])


def tile(id_, header, subheader, icon, tip):
    """Fiori object-page header attribute: label, value (+unit), footer and a micro chart. No box."""
    return html.Div(className="fiori-attr", children=[
        html.Div(className="fiori-attr-label", children=[html.Span(header), info(tip)]),
        html.Div(subheader, className="fiori-attr-sub"),
        html.Div(className="fiori-attr-valueline", children=[
            dmc.Text(id=f"{id_}-value", fz=28, fw=400, lh=1.1),
            dmc.Text(id=f"{id_}-unit", size="sm", c=BRAND["text_weak"]),
        ]),
        html.Div(id=f"{id_}-footer", className="fiori-attr-foot"),
        html.Div(id=f"{id_}-extra", className="fiori-attr-extra"),
    ])


def graph(id_, height=300):
    return dcc.Graph(id=id_, config={"displayModeBar": False}, style={"height": height})


def code(snippet, lang="python"):
    return dmc.CodeHighlight(code=snippet.strip(), language=lang, withCopyButton=True, mt="xs")


def fsection(anchor, title, *children):
    """Full-width Fiori object-page section: 18px regular title, thin divider, panels beneath."""
    return html.Section(id=anchor, className="fiori-section", children=[
        html.H2(title, className="fiori-section-title"), *children])


def section(value, icon, title, *body):
    return dmc.AccordionItem(value=value, children=[
        dmc.AccordionControl(title, icon=DashIconify(icon=icon, width=18, color=BRAND["blue"])),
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
        html.Img(src="/assets/sap-logo.svg", alt="SAP", height=24),
        dmc.Text("Connect Dash to SAP S/4HANA", fw=700, size="lg"),
    ]),
    children=[
        dmc.Text(
            "This demo reads synthetic CSVs whose columns use real S/4HANA API field names "
            "(A_OperationalAcctgDocItemCube, A_SalesOrder, A_MatlStkInAcctMod). Swap load_data() in "
            "app.py for any option below and the rest of the app works unchanged.",
            size="sm", c="dimmed", mb="md",
        ),
        dmc.Accordion(
            multiple=True, value=["prereq", "odata"], variant="separated", radius="md",
            children=[
                section("prereq", "tabler:list-check", "1 · What you need",
                    dmc.Text("S/4HANA Cloud (Public Edition)", fw=600, size="sm"),
                    LI("A Communication System (your Dash host) and a Communication User.",
                       "A Communication Arrangement for each scenario you read, e.g. SAP_COM_0109 "
                       "(Sales Order Integration) for API_SALES_ORDER_SRV. The arrangement lists the service URLs.",
                       "Inbound auth: user + password (basic), or an X.509 client certificate. OAuth 2.0 is "
                       "available for some scenarios. Check the arrangement's options."),
                    dmc.Text("S/4HANA on-premise / Private Cloud", fw=600, size="sm"),
                    LI("Activate the OData services in the Gateway (transaction /IWFND/MAINT_SERVICE).",
                       "A technical user whose role grants read access to those services and company codes.",
                       "Base URL: https://<host>:<port>/sap/opu/odata/sap/<SERVICE>."),
                    P("No system yet? Every API on the SAP Business Accelerator Hub (api.sap.com) has a "
                      "sandbox. Log in, copy your API key and send it as the APIKey header."),
                ),
                section("odata", "tabler:api", "2 · OData APIs with requests",
                    P("SAP does not publish an official Python SDK for these APIs (the SAP Cloud SDK covers "
                      "Java and JavaScript). They are plain OData V2 over HTTPS, so requests is enough. "
                      "Use $select, $filter and $top/$skip paging. Reads need no CSRF token."),
                    code('''
import os, requests, pandas as pd

BASE = os.environ["S4_BASE_URL"] + "/sap/opu/odata/sap"
s = requests.Session()
s.auth = (os.environ["S4_USER"], os.environ["S4_PASSWORD"])
s.headers["Accept"] = "application/json"

def odata(path, select, flt=None, page=5000):
    rows, skip = [], 0
    while True:
        params = {"$select": select, "$top": page, "$skip": skip}
        if flt:
            params["$filter"] = flt
        r = s.get(f"{BASE}/{path}", params=params, timeout=60)
        r.raise_for_status()
        batch = r.json()["d"]["results"]
        rows += batch
        skip += page
        if len(batch) < page:
            return pd.DataFrame(rows).drop(columns="__metadata", errors="ignore")

orders = odata(
    "API_SALES_ORDER_SRV/A_SalesOrder",
    "SalesOrder,SalesOrganization,SoldToParty,TotalNetAmount,"
    "TransactionCurrency,OverallDeliveryStatus,OverallOrdReltdBillgStatus",
)
ar = odata(
    "API_OPLACCTGDOCITEMCUBE_SRV/A_OperationalAcctgDocItemCube",
    "CompanyCode,AccountingDocument,Customer,PostingDate,NetDueDate,"
    "ClearingDate,AmountInCompanyCodeCurrency,CompanyCodeCurrency",
    "FinancialAccountType eq 'D' and CompanyCode eq '1710'",
)
stock = odata(
    "API_MATERIAL_STOCK_SRV/A_MatlStkInAcctMod",
    "Material,Plant,StorageLocation,MatlWrhsStkQtyInMatlBaseUnit,MaterialBaseUnit",
)
# OData V2 dates arrive as "/Date(1730764800000)/":
ar["PostingDate"] = pd.to_datetime(ar["PostingDate"].str.extract(r"(\\d+)")[0].astype("int64"), unit="ms")
'''),
                    P("Sandbox variant (api.sap.com): BASE = \"https://sandbox.api.sap.com/s4hanacloud/sap/opu/"
                      "odata/sap\" and s.headers[\"APIKey\"] = os.environ[\"SAP_API_KEY\"] instead of basic auth."),
                ),
                section("rfc", "tabler:plug", "3 · RFC / BAPIs with pyrfc (on-premise)",
                    dmc.Alert("SAP archived the PyRFC repository in May 2026 and states it is no longer "
                              "maintained. Existing installs still work, but plan new projects on OData.",
                              color="orange", variant="light", mb="xs",
                              icon=DashIconify(icon="tabler:alert-triangle")),
                    P("pip install pyrfc also needs the SAP NW RFC SDK, which you download from the SAP "
                      "Support Portal (S-user required). Call released BAPIs, for example customer open items:"),
                    code('''
import os, pandas as pd
from pyrfc import Connection

conn = Connection(
    ashost=os.environ["SAP_ASHOST"], sysnr=os.environ["SAP_SYSNR"],
    client=os.environ["SAP_CLIENT"],
    user=os.environ["SAP_USER"], passwd=os.environ["SAP_PASSWORD"],
)
res = conn.call("BAPI_AR_ACC_GETOPENITEMS",
                COMPANYCODE="1110", CUSTOMER="0011100007", KEYDATE="20261110")
items = pd.DataFrame(res["LINEITEMS"])
'''),
                    P("SAP Note 3255746 forbids using ODP extractors over RFC from customer or third-party "
                      "tools. Use RFC for BAPIs, not for bulk extraction."),
                ),
                section("hana", "tabler:database", "4 · SQL with hdbcli (HANA / Datasphere)",
                    P("pip install hdbcli is SAP's HANA client for Python (DB-API 2.0). It connects to an "
                      "on-premise HANA database or to SAP HANA Cloud / SAP Datasphere (port 443, TLS)."),
                    LI("S/4HANA's own database: direct SQL usually needs a full-use HANA license (a runtime "
                       "license restricts direct access), and it isn't possible in S/4HANA Cloud Public Edition. "
                       "Query released CDS views, not raw tables such as ACDOCA or MATDOC.",
                       "SAP Datasphere: create a database user for your space (Open SQL schema) and read views "
                       "that are exposed for consumption."),
                    code('''
import os, pandas as pd
from hdbcli import dbapi

conn = dbapi.connect(
    address=os.environ["HANA_HOST"], port=int(os.environ.get("HANA_PORT", 443)),
    user=os.environ["HANA_USER"], password=os.environ["HANA_PASSWORD"],
    encrypt=True,
)
cur = conn.cursor()
cur.execute(
    'SELECT "CompanyCode", "Customer", "NetDueDate", "AmountInCompanyCodeCurrency" '
    'FROM "WORKING_CAPITAL"."AR_OPEN_ITEMS" WHERE "CompanyCode" = ?', ("1710",)
)  # schema/view are your own Datasphere objects
ar = pd.DataFrame(cur.fetchall(), columns=[c[0] for c in cur.description])
'''),
                ),
                section("warehouse", "tabler:building-warehouse", "5 · Datasphere, Business Data Cloud & ETL",
                    LI("SAP Datasphere: replication flows from S/4HANA CDS views into a space, then hdbcli (above) "
                       "or Datasphere's consumption APIs.",
                       "SAP Business Data Cloud: SAP-managed data products, shared to SAP Databricks or to your "
                       "own Databricks workspace through Delta Sharing (zero copy).",
                       "Fivetran: the SAP ERP on HANA connector supports ECC and S/4HANA on HANA and needs "
                       "Fivetran's NetWeaver add-on in the SAP system. Some S/4HANA-specific connectors are "
                       "still in private preview.",
                       "Any third-party tool: check how it extracts. Because of SAP Note 3255746, ODP-over-RFC "
                       "is no longer permitted; check your SAP licence terms."),
                    code('''
# e.g. after Business Data Cloud → Delta Sharing into Databricks
from databricks import sql
with sql.connect(server_hostname=..., http_path=..., access_token=os.environ["DBX_TOKEN"]) as c:
    ar = pd.read_sql("SELECT * FROM sap_share.finance.ar_open_items", c)
'''),
                ),
                section("secrets", "tabler:key", "6 · Credentials & security",
                    LI("Never hard-code credentials. Read them from environment variables.",
                       "On Dash Enterprise or Plotly Cloud, store them as app secrets / environment variables.",
                       "Use a dedicated communication/technical user with read-only access, limited to the "
                       "company codes and sales organizations the app needs.",
                       "Prefer certificates or OAuth over passwords where your scenario allows.",
                       "Cache results (e.g. flask-caching, refresh hourly). Working-capital views don't need "
                       "per-click calls to the ERP."),
                    code('''
# .env  (local only — add to .gitignore)
S4_BASE_URL=https://my000000-api.s4hana.cloud.sap
S4_USER=DASH_COMM_USER
S4_PASSWORD=...
''', lang="bash"),
                ),
                section("embed", "tabler:layout-board-split", "7 · Launch from the Fiori launchpad",
                    P("Users can start the app from SAP:"),
                    LI("Create a launchpad tile whose target mapping uses application type URL and points to the "
                       "Dash app. It opens in a new tab.",
                       "Add the tile to a catalog and a business role so finance users see it on their home page.",
                       "In-place iframe embedding inside the launchpad is not a supported pattern. Use the URL tile."),
                ),
                section("docs", "tabler:book", "8 · Docs & references",
                    dmc.Stack(gap=4, children=[
                        dmc.Anchor(t, href=h, target="_blank", size="sm") for t, h in [
                            ("SAP Business Accelerator Hub", "https://api.sap.com/"),
                            ("Sales Order (A2X) · API_SALES_ORDER_SRV",
                             "https://api.sap.com/api/API_SALES_ORDER_SRV/overview"),
                            ("Operational Journal Entry Item · API_OPLACCTGDOCITEMCUBE_SRV",
                             "https://api.sap.com/api/API_OPLACCTGDOCITEMCUBE_SRV/overview"),
                            ("Material Stock · API_MATERIAL_STOCK_SRV",
                             "https://api.sap.com/api/API_MATERIAL_STOCK_SRV/overview"),
                            ("hdbcli (PyPI)", "https://pypi.org/project/hdbcli/"),
                            ("PyRFC (archived, GitHub)", "https://github.com/SAP/PyRFC"),
                            ("SAP Datasphere documentation", "https://help.sap.com/docs/SAP_DATASPHERE"),
                            ("SAP Business Data Cloud documentation", "https://help.sap.com/docs/business-data-cloud"),
                            ("Databricks · SAP Business Data Cloud sharing",
                             "https://docs.databricks.com/aws/en/delta-sharing/sap-bdc"),
                            ("Fivetran · SAP ERP on HANA",
                             "https://fivetran.com/docs/connectors/databases/sap-erp/sap-erp-hana"),
                            ("Dash Enterprise", "https://plotly.com/dash/"),
                        ]
                    ]),
                ),
            ],
        ),
    ],
)

_HB = header_buttons("sap-working-capital", className="sap-ghost-btn")

HEADER = html.Header(className="sap-shell", children=[
    html.Div(className="sap-shell-left", children=[
        html.Img(src="/assets/sap-logo.svg", alt="SAP", height=24, className="sap-logo"),
        html.Span(className="sap-shell-sep"),
        html.Div("Working Capital Overview", className="sap-shell-title")]),
    html.Div(className="sap-shell-right", children=[
        _HB[0],
        _HB[1],
        dmc.Button("Connect", id="open-drawer", className="sap-emph-btn", size="compact-sm", radius=4,
                   leftSection=DashIconify(icon="tabler:plug-connected", width=15)),
        dmc.Avatar("FI", radius="xl", size=28, color="gray", variant="filled", className="sap-avatar"),
    ]),
])

PAGE_HEADER = html.Div(className="op-header", children=[
    html.Div("Finance  ›  Working Capital  ›  Group", className="op-crumb"),
    html.Div(className="op-titlerow", children=[
        html.Div(children=[
            html.Div(className="op-titleline", children=[
                html.H1("Working Capital \u2014 Group", className="op-title"),
                html.Span("Synthetic data", className="op-status"),
            ]),
            html.Div(f"Where is our working capital tied up? Receivables and inventory by company code and plant "
                     f"\u00b7 key date {TODAY:%d %b %Y} \u00b7 amounts in EUR (group currency)", className="op-sub"),
        ]),
        html.Div(className="op-seg", children=[
            html.Div("Company code", className="op-seg-label"),
            dmc.SegmentedControl(
                id="cc", value="ALL", radius=4, color="sapblue", size="xs", className="fiori-seg",
                data=[{"value": "ALL", "label": "All"}] +
                     [{"value": cc, "label": f"{cc} \u00b7 {CC_SHORT[cc]}"} for cc in CCS],
            ),
        ]),
    ]),
    html.Div(className="op-attrs", children=[
        tile("k-dso", "Days Sales Outstanding", "Count-back \u00b7 trailing 90 days", "",
             "Open receivables at the key date divided by the last 90 days of billing, times 90. "
             "Source: customer line items (FinancialAccountType D) in A_OperationalAcctgDocItemCube."),
        tile("k-od", "Overdue Receivables", "Open items past net due date", "",
             "Open customer items whose NetDueDate is before the key date (ClearingDate empty)."),
        tile("k-dio", "Days Inventory Outstanding", "Stock value \u00f7 90-day COGS", "",
             f"Stock value (MatlWrhsStkQtyInMatlBaseUnit x StandardPrice) divided by daily COGS. "
             f"COGS is assumed at {COGS_RATIO:.0%} of 90-day billed revenue (demo assumption)."),
        tile("k-slow", "Slow-Moving Stock", f"No goods movement > {SLOW_DAYS} days", "",
             f"Stock value of materials whose latest goods movement (MATDOC PostingDate) is more than "
             f"{SLOW_DAYS} days before the key date."),
    ]),
    html.Div(className="op-filterbar", children=[
        html.Span("Cross-filter:", className="op-filter-label"),
        html.Div(id="chips"),
        dmc.Button("Clear filters", id="clear-filters", variant="subtle", size="compact-xs", radius=4,
                   disabled=True, className="op-clear"),
    ]),
])

ANCHOR_BAR = html.Nav(className="op-anchors", children=[
    html.A("Receivables", href="#sec-receivables"),
    html.A("Inventory", href="#sec-inventory"),
    html.A("Order-to-Cash", href="#sec-o2c"),
    html.A("Worklists", href="#sec-worklists"),
])

FOOTER = html.Footer(className="fiori-footer", children=[
    html.Span("Synthetic demo data \u00b7 not affiliated with or endorsed by SAP SE."),
    html.Span("SAP S/4HANA \u00b7 powered by Plotly Dash", className="fiori-footer-right"),
])

LINK_COL = {"headerName": "", "field": "Link", "width": 52, "pinned": "left", "sortable": False, "filter": False,
            "resizable": False, "cellRenderer": "SapLink", "suppressMovable": True,
            "headerTooltip": "Open the record in SAP Fiori (new tab)",
            "cellStyle": {"display": "flex", "alignItems": "center", "justifyContent": "center"}}


def bar_style(pct_field, color):
    """In-cell bar: a left-aligned gradient whose width is the row's <pct_field> (0-100)."""
    return {"function": f"({{background: 'linear-gradient(90deg, {color} ' + params.data.{pct_field} + "
                        f"'%, transparent ' + params.data.{pct_field} + '%)'}})"}


EUR_FMT = {"function": "'€' + d3.format(',.0f')(params.value)"}
DAYS_RULES = {"od-crit": "params.value > 90", "od-high": "params.value > 60 && params.value <= 90",
              "od-med": "params.value > 30 && params.value <= 60"}
IDLE_RULES = {"od-crit": "params.value > 365", "od-high": "params.value > 270 && params.value <= 365",
              "od-med": "params.value > 180 && params.value <= 270"}

GRID_OPTS = {"rowHeight": 32, "headerHeight": 34, "pagination": True, "paginationPageSize": 10, "paginationPageSizeSelector": False,
             "animateRows": True, "rowSelection": {"mode": "singleRow", "checkboxes": False,
                                                    "enableClickSelection": True},
             "getRowId": "params.data.id", "tooltipShowDelay": 300,
             "rowClassRules": {"row-story": "params.data.DaysOverdue > 90 && params.data.AmountEUR > 250000"}}

GRID = dag.AgGrid(
    id="overdue-grid",
    className="ag-theme-balham",
    columnDefs=split_pinned([
        {"headerName": "Document", "children": [
            LINK_COL,
            {"field": "CompanyCode", "headerName": "Co. code", "width": 96, "pinned": "left"},
            {"field": "AccountingDocument", "headerName": "Journal entry", "width": 125, "pinned": "left",
             "cellClass": "fiori-link"},
            {"field": "FiscalYear", "headerName": "FY", "width": 80, "columnGroupShow": "open"},
        ]},
        {"headerName": "Customer", "children": [
            {"field": "Customer", "headerName": "Customer", "width": 110},
            {"field": "CustomerName", "headerName": "Name", "minWidth": 230, "flex": 1, "cellClass": "fiori-link",
             "tooltipField": "CustomerName"},
            {"field": "Country", "headerName": "Ctry", "width": 80, "columnGroupShow": "open"},
        ]},
        {"headerName": "Amounts", "children": [
            {"field": "AmountEUR", "headerName": "Amount (EUR)", "type": "rightAligned", "width": 160,
             "valueFormatter": EUR_FMT, "cellStyle": bar_style("AmountPct", "#BFE3FF"), "sort": "desc",
             "headerTooltip": "AmountInCompanyCodeCurrency converted at fixed demo FX rates"},
            {"field": "AmountInCompanyCodeCurrency", "headerName": "In CC currency", "type": "rightAligned",
             "width": 140, "columnGroupShow": "open",
             "valueFormatter": {"function": "d3.format(',.2f')(params.value)"}},
            {"field": "CompanyCodeCurrency", "headerName": "Crcy", "width": 80, "columnGroupShow": "open"},
        ]},
        {"headerName": "Dates & aging", "children": [
            {"field": "PostingDate", "headerName": "Posted", "width": 110, "columnGroupShow": "open"},
            {"field": "NetDueDate", "headerName": "Net due", "width": 110},
            {"field": "DaysOverdue", "headerName": "Overdue (d)", "type": "rightAligned", "width": 120,
             "cellClassRules": DAYS_RULES},
            {"field": "Bucket", "headerName": "Aging bucket", "width": 140, "cellRenderer": "BucketPill"},
        ]},
    ]),
    defaultColDef={"sortable": True, "filter": True, "resizable": True},
    dashGridOptions=GRID_OPTS,
    style={"height": 470},
)

MAT_GRID = dag.AgGrid(
    id="mat-grid",
    columnSize="responsiveSizeToFit",
    className="ag-theme-balham",
    columnDefs=split_pinned([
        {"headerName": "Material", "children": [
            {**LINK_COL, "headerTooltip": "Open the material fact sheet in SAP Fiori (new tab)"},
            {"field": "Material", "width": 120, "pinned": "left", "cellClass": "fiori-link"},
            {"field": "MaterialGroup", "headerName": "Mat. group", "width": 120, "columnGroupShow": "open"},
        ]},
        {"headerName": "Location", "children": [
            {"field": "Plant", "width": 90},
            {"field": "PlantName", "headerName": "Plant name", "width": 120, "columnGroupShow": "open"},
            {"field": "StorageLocation", "headerName": "SLoc", "width": 90, "columnGroupShow": "open"},
        ]},
        {"headerName": "Stock", "children": [
            {"field": "Qty", "headerName": "Quantity", "type": "rightAligned", "width": 110,
             "columnGroupShow": "open", "valueFormatter": {"function": "d3.format(',.0f')(params.value)"}},
            {"field": "MaterialBaseUnit", "headerName": "UoM", "width": 80, "columnGroupShow": "open"},
            {"field": "ValueEUR", "headerName": "Value (EUR)", "type": "rightAligned", "width": 170,
             "valueFormatter": EUR_FMT, "cellStyle": bar_style("ValuePct", "#D1EFFF"), "sort": "desc",
             "headerTooltip": "Quantity x StandardPrice, converted at fixed demo FX rates"},
        ]},
        {"headerName": "Movement", "children": [
            {"field": "LastMovementPostingDate", "headerName": "Last movement", "width": 135},
            {"field": "DaysSinceMovement", "headerName": "Idle (d)", "type": "rightAligned", "width": 110,
             "cellClassRules": IDLE_RULES},
        ]},
    ]),
    defaultColDef={"sortable": True, "filter": True, "resizable": True},
    dashGridOptions={"rowHeight": 32, "headerHeight": 34, "pagination": True, "paginationPageSize": 8, "paginationPageSizeSelector": False,
                     "animateRows": True, "getRowId": "params.data.id", "tooltipShowDelay": 300},
    style={"height": 380},
)

CUST_MODAL = dmc.Modal(id="cust-modal", opened=False, size="xl", centered=True, radius=4,
                       title="Customer", children=html.Div(id="cust-body"))

THEME = {
    "primaryColor": "sapblue",
    "primaryShade": 6,
    "fontFamily": FONT,
    "headings": {"fontFamily": FONT},
    "defaultRadius": "sm",
    "colors": {
        "sapblue": ["#EBF8FF", "#D1EFFF", "#A6E0FF", "#7AC7FF", "#4DB1FF", "#1B90FF",
                    "#0070F2", "#0064D9", "#0057D2", "#00144A"],
    },
}

app = Dash(__name__, title="Working Capital · SAP S/4HANA", external_stylesheets=[
    "https://fonts.googleapis.com/css2?family=Noto+Sans:wght@300;400;500;600;700&display=swap"])
server = app.server

app.layout = dmc.MantineProvider(theme=THEME, forceColorScheme="light", children=[
    dcc.Store(id="flt", data={"bucket": None, "plant": None, "group": None}),
    HEADER,
    CONNECT_DRAWER,
    CUST_MODAL,
    html.Main(className="op-page", children=[
        PAGE_HEADER,
        ANCHOR_BAR,
        html.Div(className="op-content", children=[
            fsection("sec-receivables", "Receivables", html.Div(className="panel-row", children=[
                html.Div(className="col-6", children=panel(
                    "Accounts receivable aging", graph("g-aging", 330),
                    "Click a segment to filter by company code and aging bucket",
                    tip="Open customer items grouped by days past NetDueDate, per company code, in EUR.")),
                html.Div(className="col-6", children=panel(
                    "DSO trend by company code", graph("g-dso", 330),
                    "Month-end \u00b7 click a line to select \u00b7 use the range buttons",
                    tip="Month-end DSO per company code. The green band is the demo target (<= 45 days).")),
            ])),
            fsection("sec-inventory", "Inventory", html.Div(className="panel-row", children=[
                html.Div(className="col-12", children=panel(
                    "Inventory by plant and material group", graph("g-slow", 340),
                    f"Tile size = stock value \u00b7 darker = more value idle > {SLOW_DAYS} days \u00b7 "
                    "click a tile to filter",
                    tip="Stock value per plant and material group (A_MatlStkInAcctMod x StandardPrice). Colour is "
                        "the share of that value with no goods movement for more than 180 days.")),
            ])),
            fsection("sec-o2c", "Order-to-Cash", html.Div(className="panel-row", children=[
                html.Div(className="col-12", children=panel(
                    "Value not yet invoiced", graph("g-o2c", 280),
                    "Open sales orders (A_SalesOrder) by status",
                    tip="OverallDeliveryStatus and OverallOrdReltdBillgStatus of sales orders that are not fully "
                        "delivered and billed. Delivered but not billed is revenue waiting for an invoice.")),
            ])),
            fsection("sec-worklists", "Worklists", html.Div(className="panel-row", children=[
                html.Div(className="col-12", children=panel(
                    "Overdue items", GRID, subtitle_id="od-sub", id="worklist-card",
                    tip="Customer line items from A_OperationalAcctgDocItemCube. Amount bars scale to the largest "
                        "item shown. Expand the column groups (arrow in the group header) for more fields.",
                    actions=[
                        dmc.TextInput(id="q-od", placeholder="Search", size="xs", w=220, radius=4,
                                      leftSection=DashIconify(icon="tabler:search", width=14)),
                        dmc.Button("Export CSV", id="csv-od", variant="default", size="compact-sm", radius=4,
                                   leftSection=DashIconify(icon="tabler:download", width=14)),
                    ])),
                html.Div(className="col-12", children=panel(
                    "Slow-moving materials", MAT_GRID, subtitle_id="mat-sub",
                    tip="Material/plant/storage-location rows with no goods movement for more than 180 days "
                        "(StandardPrice from A_ProductValuation, last movement from MATDOC).",
                    actions=[
                        dmc.TextInput(id="q-mat", placeholder="Search", size="xs", w=220, radius=4,
                                      leftSection=DashIconify(icon="tabler:search", width=14)),
                    ])),
            ])),
        ]),
    ]),
    FOOTER,
])
add_why_plotly(app, "sap-working-capital", floating=False)


# ----------------------------------------------------------------------------- callbacks
@callback(Output("connect-drawer", "opened"), Input("open-drawer", "n_clicks"),
          State("connect-drawer", "opened"), prevent_initial_call=True)
def toggle_drawer(_, opened):
    return not opened


EMPTY_FLT = {"bucket": None, "plant": None, "group": None}


def _point(click):
    try:
        return click["points"][0]
    except (TypeError, KeyError, IndexError):
        return None


@callback(Output("cc", "value"), Output("flt", "data"),
          Input("g-aging", "clickData"), Input("g-dso", "clickData"), Input("g-slow", "clickData"),
          Input("clear-filters", "n_clicks"),
          State("cc", "value"), State("flt", "data"), prevent_initial_call=True)
def cross_filter(aging_click, dso_click, slow_click, _clear, current, flt):
    """Charts drive the filters. Clicking the active element again clears it."""
    flt = {**EMPTY_FLT, **(flt or {})}
    trig = ctx.triggered_id
    if trig == "clear-filters":
        return "ALL", dict(EMPTY_FLT)
    if trig == "g-aging":
        p = _point(aging_click)
        try:
            cc, bucket = p["customdata"][0], p["customdata"][1]
        except (TypeError, KeyError, IndexError):
            return no_update, no_update
        if cc not in CC_INFO or bucket not in BUCKETS:
            return no_update, no_update
        if cc == current and bucket == flt["bucket"]:
            return "ALL", {**flt, "bucket": None}
        return cc, {**flt, "bucket": bucket}
    if trig == "g-dso":
        p = _point(dso_click)
        try:
            cc = p["customdata"]
            cc = cc[0] if isinstance(cc, list) else cc
        except (TypeError, KeyError, IndexError):
            return no_update, no_update
        if cc not in CC_INFO:
            return no_update, no_update
        return ("ALL" if cc == current else cc), no_update
    if trig == "g-slow":
        p = _point(slow_click)
        m = re.match(r"Plant (\d+) · [^/]+(?:/(.+))?$", str((p or {}).get("id", "")))
        if not m or m.group(1) not in PLANT_INFO:
            return no_update, no_update
        plant, group = m.group(1), m.group(2)
        if plant == flt["plant"] and group == flt["group"]:
            return "ALL", {**flt, "plant": None, "group": None}
        return PLANT_INFO[plant][1], {**flt, "plant": plant, "group": group}
    return no_update, no_update


@callback(Output("overdue-grid", "dashGridOptions"), Input("q-od", "value"))
def quick_od(q):
    return {**GRID_OPTS, "quickFilterText": q or ""}


@callback(Output("mat-grid", "dashGridOptions"), Input("q-mat", "value"))
def quick_mat(q):
    return {"rowHeight": 32, "headerHeight": 34, "pagination": True, "paginationPageSize": 8, "paginationPageSizeSelector": False,
            "animateRows": True, "getRowId": "params.data.id", "tooltipShowDelay": 300,
            "quickFilterText": q or ""}


@callback(Output("overdue-grid", "exportDataAsCsv"), Input("csv-od", "n_clicks"), prevent_initial_call=True)
def export_od(_):
    return True


def empty_fig(msg="No data for this selection"):
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(color=BRAND["text_weak"]))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def state_color(v, warn, bad):
    if v is None or pd.isna(v):
        return BRAND["text_weak"]
    return BRAND["error"] if v >= bad else BRAND["critical"] if v >= warn else BRAND["success"]


def sparkline(series, color, fill):
    s = series.dropna()
    if s.empty:
        return html.Div()
    fig = go.Figure(go.Scatter(x=s.index, y=s.values, mode="lines", line=dict(color=color, width=2, shape="spline"),
                               fill="tozeroy", fillcolor=fill))
    fig.add_trace(go.Scatter(x=[s.index[-1]], y=[s.iloc[-1]], mode="markers", marker=dict(color=color, size=6)))
    fig.update_layout(margin=dict(l=0, r=4, t=2, b=0), showlegend=False, height=32)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False, range=[0, float(s.max()) * 1.15])
    return dcc.Graph(figure=fig, config={"staticPlot": True}, style={"height": 32})


def progress_bar(value, color, label):
    return html.Div([
        dmc.Progress(value=float(np.clip(0 if pd.isna(value) else value, 0, 100)), color=color, size="md",
                     radius="xl"),
        dmc.Text(label, size="xs", c="dimmed", mt=2),
    ])


def worklist_rows(df, limit=300):
    d = df.sort_values("AmountEUR", ascending=False).head(limit)
    if d.empty:
        return []
    mx = d["AmountEUR"].max()
    return [{
        "id": f"{r.CompanyCode}-{r.AccountingDocument}-{r.FiscalYear}",
        "Link": journal_entry_url(r.AccountingDocument, r.CompanyCode, r.FiscalYear),
        "CompanyCode": r.CompanyCode, "AccountingDocument": r.AccountingDocument, "FiscalYear": int(r.FiscalYear),
        "Customer": r.Customer, "CustomerName": r.CustomerName, "Country": COUNTRY_OF.get(r.Customer, ""),
        "AmountEUR": round(float(r.AmountEUR), 0), "AmountPct": round(float(r.AmountEUR) / mx * 100, 1),
        "AmountInCompanyCodeCurrency": float(r.AmountInCompanyCodeCurrency),
        "CompanyCodeCurrency": r.CompanyCodeCurrency,
        "PostingDate": r.PostingDate.strftime("%Y-%m-%d"), "NetDueDate": r.NetDueDate.strftime("%Y-%m-%d"),
        "DaysOverdue": int(r.DaysOverdue), "Bucket": str(r.Bucket),
    } for r in d.itertuples()]


def material_rows(df, limit=300):
    d = df.sort_values("ValueEUR", ascending=False).head(limit)
    if d.empty:
        return []
    mx = d["ValueEUR"].max()
    return [{
        "id": f"{r.Material}-{r.Plant}-{r.StorageLocation}", "Link": material_url(r.Material),
        "Material": r.Material, "MaterialGroup": r.MaterialGroup, "Plant": r.Plant,
        "PlantName": PLANT_INFO[r.Plant][0], "StorageLocation": r.StorageLocation,
        "Qty": float(r.MatlWrhsStkQtyInMatlBaseUnit), "MaterialBaseUnit": r.MaterialBaseUnit,
        "ValueEUR": round(float(r.ValueEUR), 0), "ValuePct": round(float(r.ValueEUR) / mx * 100, 1),
        "LastMovementPostingDate": r.LastMovementPostingDate.strftime("%Y-%m-%d"),
        "DaysSinceMovement": int(r.DaysSinceMovement),
    } for r in d.itertuples()]


@callback(
    Output("k-dso-value", "children"), Output("k-dso-value", "c"), Output("k-dso-unit", "children"),
    Output("k-dso-footer", "children"), Output("k-dso-extra", "children"),
    Output("k-od-value", "children"), Output("k-od-value", "c"), Output("k-od-unit", "children"),
    Output("k-od-footer", "children"), Output("k-od-extra", "children"),
    Output("k-dio-value", "children"), Output("k-dio-value", "c"), Output("k-dio-unit", "children"),
    Output("k-dio-footer", "children"), Output("k-dio-extra", "children"),
    Output("k-slow-value", "children"), Output("k-slow-value", "c"), Output("k-slow-unit", "children"),
    Output("k-slow-footer", "children"), Output("k-slow-extra", "children"),
    Output("g-aging", "figure"), Output("g-dso", "figure"), Output("g-slow", "figure"), Output("g-o2c", "figure"),
    Output("overdue-grid", "rowData"), Output("od-sub", "children"),
    Output("mat-grid", "rowData"), Output("mat-sub", "children"),
    Output("chips", "children"), Output("clear-filters", "disabled"),
    Input("cc", "value"), Input("flt", "data"),
)
def update(cc, flt):
    flt = {**EMPTY_FLT, **(flt or {})}
    sel = [c for c in CCS if c == cc] if cc and cc != "ALL" else CCS
    key = sel[0] if len(sel) == 1 else "ALL"
    ar = AR[AR["CompanyCode"].isin(sel)]
    op = OPEN[OPEN["CompanyCode"].isin(sel)]
    stock = STOCK[STOCK["CompanyCode"].isin(sel)]
    so = SO[SO["SalesOrganization"].isin(sel)]
    bucket = flt["bucket"] if flt["bucket"] in BUCKETS else None
    plant = flt["plant"] if flt["plant"] in PLANT_INFO and PLANT_INFO[flt["plant"]][1] in sel else None
    group = flt["group"] if plant else None

    # --- KPI tiles
    dso_now = dso_at(ar, TODAY) if len(ar) else float("nan")
    dso_ly = dso_at(ar, TODAY - pd.DateOffset(years=1)) if len(ar) else float("nan")
    if pd.isna(dso_now):
        dso_val, dso_foot = "—", "No receivables for this selection"
    else:
        dso_val = f"{dso_now:.0f}"
        dso_foot = f"{dso_now - dso_ly:+.0f} days vs a year ago ({dso_ly:.0f})" if not pd.isna(dso_ly) else "—"
    dso_spark = sparkline(DSO_TREND[key], BRAND["blue"], "rgba(0,112,242,0.10)")

    overdue = op[op["DaysOverdue"] > 0]
    od_total, open_total = overdue["AmountEUR"].sum(), op["AmountEUR"].sum()
    od_share = od_total / open_total if open_total else float("nan")
    if not len(op):
        od_val, od_unit = "—", ""
    elif od_total >= 1e6:
        od_val, od_unit = f"{od_total / 1e6:,.1f}", "M EUR"
    else:
        od_val, od_unit = f"{od_total / 1e3:,.0f}", "K EUR"
    od_foot = ("—" if pd.isna(od_share) else
               f"{od_share:.0%} of open AR · {len(overdue):,} items · {money(overdue.loc[overdue.DaysOverdue > 90, 'AmountEUR'].sum())} > 90 days")
    od_spark = sparkline(OD_TREND[key], BRAND["critical"], "rgba(231,101,0,0.12)")

    stock_val = stock["ValueEUR"].sum()
    rev90 = ar.loc[ar["PostingDate"] > TODAY - pd.Timedelta(days=90), "AmountEUR"].sum()
    dio = stock_val / (rev90 * COGS_RATIO / 90) if rev90 else float("nan")
    dio_val = "—" if pd.isna(dio) else f"{dio:.0f}"
    dio_foot = f"Stock on hand {money(stock_val)} across {stock['Plant'].nunique()} plants" if len(stock) else "—"
    dio_bar = progress_bar(dio / 120 * 100, state_color(dio, 60, 90), "Scale 0-120 days · amber > 60 · red > 90")

    slow = stock[stock["DaysSinceMovement"] > SLOW_DAYS]
    slow_val = slow["ValueEUR"].sum()
    slow_share = slow_val / stock_val if stock_val else float("nan")
    if len(slow):
        top_plant = slow.groupby("Plant")["ValueEUR"].sum().idxmax()
        slow_foot = (f"{slow_share:.0%} of stock value · largest: plant {top_plant} "
                     f"({PLANT_INFO[top_plant][0]})")
    else:
        slow_foot = "—"
    slow_txt = "—" if not len(stock) else (f"{slow_val / 1e6:,.1f}" if slow_val >= 1e6 else f"{slow_val / 1e3:,.0f}")
    slow_unit = "M EUR" if slow_val >= 1e6 else "K EUR"
    slow_bar = progress_bar(slow_share * 100 / 40 * 100, state_color(slow_share, 0.10, 0.25),
                            "Share of stock value · scale 0-40%")

    # --- AR aging (always all company codes; selection and bucket highlighted)
    grp = OPEN.groupby(["CompanyCode", "Bucket"], observed=False)["AmountEUR"]
    ag = grp.sum().unstack().reindex(index=CCS, columns=BUCKETS).fillna(0)
    cn = grp.size().unstack().reindex(index=CCS, columns=BUCKETS).fillna(0)
    if ag.values.sum() == 0:
        f_aging = empty_fig()
    else:
        ylab = [f"{c} · {CC_INFO[c][0]}" for c in CCS]
        f_aging = go.Figure()
        for b, col in zip(BUCKETS, BUCKET_COLORS):
            bf = 1 if bucket in (None, b) else 0.3
            f_aging.add_trace(go.Bar(
                y=ylab, x=ag[b], name=b, orientation="h", legendgroup=b,
                marker=dict(color=col, opacity=[(1 if c in sel else 0.3) * bf for c in CCS],
                            line=dict(color="white", width=1)),
                customdata=[[c, b, int(cn.loc[c, b]), ag.loc[c, b] / ag.loc[c].sum() if ag.loc[c].sum() else 0]
                            for c in CCS],
                hovertemplate="<b>%{y}</b><br>" + b + "<br>€%{x:,.0f} · %{customdata[3]:.0%} of open AR"
                              "<br>%{customdata[2]} items<extra></extra>"))
        tot = ag.sum(axis=1)
        f_aging.add_trace(go.Scatter(
            y=ylab, x=tot, mode="text", text=["  " + money(v) for v in tot], textposition="middle right",
            showlegend=False, hoverinfo="skip", cliponaxis=False, textfont=dict(color=BRAND["text"], size=12)))
        # call out the biggest > 90-day customer exposure
        o90 = OPEN[OPEN["DaysOverdue"] > 90]
        if len(o90):
            t = o90.groupby(["CompanyCode", "Customer", "CustomerName"])["AmountEUR"].sum().nlargest(1)
            (tcc, _, tname), tval = t.index[0], t.iloc[0]
            f_aging.add_annotation(
                x=tot[tcc] - ag.loc[tcc, BUCKETS[-1]] / 2, y=f"{tcc} · {CC_INFO[tcc][0]}",
                text=f"<b>{tname}</b><br>{money(tval)} more than 90 days late", showarrow=True, arrowhead=2,
                arrowcolor=BRAND["error"], ax=0, ay=-48, bgcolor="white", bordercolor=BRAND["error"],
                borderwidth=1, borderpad=4, font=dict(size=11, color=BRAND["error"]), align="left")
        f_aging.update_layout(barmode="stack", margin=dict(r=70, t=44, b=36), clickmode="event",
                              legend=dict(traceorder="normal"))
        f_aging.update_yaxes(autorange="reversed", showgrid=False)
        f_aging.update_xaxes(tickprefix="€", tickformat="~s", range=[0, tot.max() * 1.15])

    # --- DSO hero line chart with target band
    f_dso = go.Figure()
    f_dso.add_hrect(y0=0, y1=DSO_TARGET, fillcolor=BRAND["success"], opacity=0.08, line_width=0, layer="below",
                    annotation_text=f"Target ≤ {DSO_TARGET} d", annotation_position="bottom left",
                    annotation_font=dict(size=11, color=BRAND["success"]))
    for c in CCS:
        active = c in sel
        y = DSO_TREND[c]
        f_dso.add_trace(go.Scatter(
            x=y.index, y=y.values, mode="lines+markers" if active and len(sel) == 1 else "lines",
            name=f"{c} · {CC_SHORT[c]}", line=dict(color=CC_INFO[c][2], width=3 if active else 1.5),
            opacity=1 if active else 0.3, marker=dict(size=5), customdata=[c] * len(y),
            hovertemplate="<b>" + f"{c} · {CC_SHORT[c]}" + "</b>  %{y:.0f} days<extra></extra>"))
    last = DSO_TREND.index[-1]
    worst = DSO_TREND[CCS].iloc[-1].idxmax()
    ly = DSO_TREND.index[DSO_TREND.index.get_indexer([TODAY - pd.DateOffset(years=1)], method="nearest")[0]]
    f_dso.add_annotation(
        x=last, y=DSO_TREND.loc[last, worst],
        text=f"<b>{worst} · {CC_SHORT[worst]}</b> {DSO_TREND.loc[last, worst]:.0f} d<br>"
             f"{DSO_TREND.loc[last, worst] - DSO_TREND.loc[ly, worst]:+.0f} d vs a year ago",
        showarrow=True, arrowhead=2, ax=-80, ay=-10, arrowcolor=BRAND["error"], bgcolor="white",
        bordercolor=BRAND["error"], borderwidth=1, borderpad=4, font=dict(size=11, color=BRAND["error"]),
        align="left")
    f_dso.update_layout(
        hovermode="x unified", uirevision="dso", margin=dict(t=36, r=12, b=36))
    f_dso.update_yaxes(ticksuffix=" d", rangemode="tozero")
    f_dso.update_xaxes(
        showgrid=False, tickformat="%b %y", rangeselector=dict(
            buttons=[dict(count=6, label="6M", step="month", stepmode="backward"),
                     dict(count=1, label="YTD", step="year", stepmode="todate"),
                     dict(count=1, label="1Y", step="year", stepmode="backward"),
                     dict(step="all", label="All")],
            bgcolor="#F5F6F7", activecolor="#C2E0FF", bordercolor=BRAND["border"], borderwidth=1,
            font=dict(size=11), x=1, xanchor="right", y=1.0, yanchor="bottom"))

    # --- Inventory treemap: plant → material group, colour = share of value idle > 180 days
    if stock.empty:
        f_slow = empty_fig("No stock for this selection")
    else:
        s = stock.assign(idle=np.where(stock["DaysSinceMovement"] > SLOW_DAYS, stock["ValueEUR"], 0.0),
                         wd=stock["DaysSinceMovement"] * stock["ValueEUR"])

        def agg(by):
            a = s.groupby(by).agg(v=("ValueEUR", "sum"), idle=("idle", "sum"), wd=("wd", "sum"),
                                  n=("Material", "nunique")).reset_index()
            a["share"] = a["idle"] / a["v"]
            a["d"] = a["wd"] / a["v"]
            return a

        g, p = agg(["Plant", "MaterialGroup"]), agg("Plant")
        plabel = {pl: f"Plant {pl} · {PLANT_INFO[pl][0]}" for pl in p["Plant"]}
        ids = [plabel[x] for x in p["Plant"]] + [f"{plabel[a]}/{b}" for a, b in zip(g["Plant"], g["MaterialGroup"])]
        picked = None
        if plant in plabel:
            picked = plabel[plant] + (f"/{group}" if group else "")
        lw = [3 if i == picked else 1 for i in ids]
        lc = [BRAND["shell"] if i == picked else "white" for i in ids]
        f_slow = go.Figure(go.Treemap(
            ids=ids,
            labels=[plabel[x] for x in p["Plant"]] + list(g["MaterialGroup"]),
            parents=[""] * len(p) + [plabel[a] for a in g["Plant"]],
            values=list(p["v"]) + list(g["v"]),
            branchvalues="total",
            customdata=np.column_stack([list(p["share"]) + list(g["share"]), list(p["d"]) + list(g["d"]),
                                        list(p["idle"]) + list(g["idle"]), list(p["n"]) + list(g["n"])]),
            marker=dict(colors=list(p["share"]) + list(g["share"]), colorscale=IDLE_SCALE, cmin=0, cmax=0.7,
                        line=dict(color=lc, width=lw),
                        colorbar=dict(title=dict(text="Idle > 180 d", font=dict(size=11)), tickformat=".0%",
                                      thickness=10, len=0.7, x=1.0, tickfont=dict(size=10))),
            texttemplate="<b>%{label}</b><br>€%{value:,.3s}<br>%{customdata[0]:.0%} idle",
            hovertemplate="<b>%{label}</b><br>Stock value €%{value:,.0f}<br>Idle > 180 d: €%{customdata[2]:,.0f} "
                          "(%{customdata[0]:.0%})<br>Value-weighted idle time %{customdata[1]:.0f} days<br>"
                          "%{customdata[3]:.0f} materials<extra></extra>",
            tiling=dict(pad=2), pathbar=dict(visible=False), root=dict(color="white"),
            insidetextfont=dict(size=12), textposition="middle center", maxdepth=2))
        if len(g) and g["idle"].max() > 0:
            top = g.loc[g["idle"].idxmax()]
            f_slow.add_annotation(
                xref="paper", yref="paper", x=0, y=1.0, xanchor="left", yanchor="bottom", showarrow=False,
                text=f"<b>Largest idle exposure:</b> {PLANT_INFO[top.Plant][0]} · {top.MaterialGroup} · "
                     f"{money(top.idle)} ({top.share:.0%} of its stock)",
                font=dict(size=11, color=BRAND["error"]))
        f_slow.update_layout(margin=dict(l=0, r=0, t=26, b=0))

    # --- Order-to-cash: open order value not yet invoiced
    cats = ["Not yet delivered", "Partially delivered", "Delivered · not billed"]
    cat = np.select(
        [so["OverallDeliveryStatus"] == "A", so["OverallDeliveryStatus"] == "B",
         (so["OverallDeliveryStatus"] == "C") & (so["OverallOrdReltdBillgStatus"] != "C")],
        cats, "done")
    so = so.assign(cat=cat)
    so = so[so["cat"] != "done"]
    if so.empty:
        f_o2c = empty_fig()
    else:
        pv = so.pivot_table(index="cat", columns="SalesOrganization", values="AmountEUR", aggfunc="sum",
                            fill_value=0).reindex(index=cats, columns=sel, fill_value=0)
        pn = so.pivot_table(index="cat", columns="SalesOrganization", values="AmountEUR", aggfunc="count",
                            fill_value=0).reindex(index=cats, columns=sel, fill_value=0)
        cnt = so.groupby("cat").size().reindex(cats, fill_value=0)
        f_o2c = go.Figure([
            go.Bar(y=cats, x=pv[c], name=f"{c} · {CC_SHORT[c]}", orientation="h", customdata=pn[c],
                   marker=dict(color=CC_INFO[c][2] if len(sel) > 1 else BRAND["blue"],
                               opacity=[0.55, 0.55, 1], line=dict(color="white", width=1)),
                   hovertemplate=f"<b>%{{y}}</b><br>Sales org {c}: €%{{x:,.0f}} · %{{customdata}} orders"
                                 "<extra></extra>")
            for c in sel
        ])
        tot = pv.sum(axis=1)
        f_o2c.add_trace(go.Scatter(y=cats, x=tot, mode="text", showlegend=False, hoverinfo="skip",
                                   text=[f"  {money(v)} · {n} SO" for v, n in zip(tot, cnt)],
                                   textposition="middle right", cliponaxis=False))
        f_o2c.add_annotation(
            x=tot.iloc[2] / 2, y=cats[2], text="Invoice now: delivered, cash not requested", showarrow=True,
            arrowhead=2, ax=0, ay=-44, bgcolor="white", bordercolor=BRAND["critical"], borderwidth=1, borderpad=4,
            font=dict(size=11, color=BRAND["critical"]))
        f_o2c.update_layout(barmode="stack", showlegend=len(sel) > 1, margin=dict(r=120, t=44, b=36),
                            legend=dict(traceorder="normal"))
        f_o2c.update_yaxes(autorange="reversed", showgrid=False)
        f_o2c.update_xaxes(tickprefix="€", tickformat="~s", range=[0, tot.max() * 1.05 if tot.max() else 1])

    # --- Worklists (follow company code, bucket and plant/group filters)
    wl = op[op["Bucket"] == bucket] if bucket else overdue
    rows = worklist_rows(wl)
    od_sub = (f"{len(wl):,} items · {money(wl['AmountEUR'].sum())}" +
              (f" · top {len(rows)} shown" if len(wl) > len(rows) else "") +
              (f" · bucket {bucket}" if bucket else " · overdue only"))
    ms = slow
    if plant:
        ms = ms[ms["Plant"] == plant]
    if group:
        ms = ms[ms["MaterialGroup"] == group]
    mrows = material_rows(ms)
    mat_sub = f"{len(ms):,} stock rows · {money(ms['ValueEUR'].sum())} idle > {SLOW_DAYS} days"

    # --- filter chips
    chips = []
    if len(sel) == 1:
        chips.append(dmc.Badge(f"Company code {sel[0]}", variant="light", size="lg", color="sapblue"))
    if bucket:
        chips.append(dmc.Badge(f"Aging {bucket}", variant="light", size="lg", color="orange"))
    if plant:
        chips.append(dmc.Badge(f"Plant {plant} · {PLANT_INFO[plant][0]}" + (f" / {group}" if group else ""),
                               variant="light", size="lg", color="sapblue"))
    active = bool(chips)
    chips = dmc.Group(chips, gap="xs") if chips else dmc.Text(
        "None. Click an aging segment, a DSO line or an inventory tile.", size="xs", c="dimmed")

    return (
        dso_val, state_color(dso_now, 45, 60), "days", dso_foot, dso_spark,
        od_val, state_color(od_share, 0.15, 0.25), od_unit, od_foot, od_spark,
        dio_val, state_color(dio, 60, 90), "days", dio_foot, dio_bar,
        slow_txt, state_color(slow_share, 0.10, 0.25), slow_unit if len(stock) else "", slow_foot, slow_bar,
        f_aging, f_dso, f_slow, f_o2c, rows, od_sub, mrows, mat_sub, chips, not active,
    )


# ----------------------------------------------------------------------------- customer fact sheet
DELIV = {"A": ("Not delivered", "gray"), "B": ("Partly delivered", "orange"), "C": ("Delivered", "green")}
BILL = {"A": ("Not billed", "gray"), "B": ("Partly billed", "orange"), "C": ("Billed", "green")}


def mini_tile(label, value, sub, color=None):
    return html.Div(className="mini-tile", children=[
        dmc.Text(label, size="xs", c=BRAND["text_weak"]),
        dmc.Text(value, fz=24, fw=400, lh=1.2, c=color or BRAND["text"]),
        dmc.Text(sub, size="xs", c=BRAND["text_weak"]),
    ])


def link_btn(label, href, icon="tabler:external-link", variant="filled"):
    return html.A(dmc.Button(label, variant=variant, size="sm", leftSection=DashIconify(icon=icon, width=16)),
                  href=href, target="_blank", rel="noopener noreferrer", style={"textDecoration": "none"})


def small_table(head, body):
    return dmc.ScrollArea(h=230, children=dmc.Table(
        striped=True, highlightOnHover=True, fz="xs", verticalSpacing=4,
        children=[dmc.TableThead(dmc.TableTr([dmc.TableTh(h) for h in head])),
                  dmc.TableTbody([dmc.TableTr(r) for r in body])]))


def customer_detail(customer, cc, doc=None, fy=None):
    """Return (title, body) for the customer fact-sheet modal."""
    crow = CUST[CUST["Customer"] == customer]
    if crow.empty or cc not in CC_INFO:
        return "Customer", dmc.Text("No data for this customer.", c="dimmed")
    name, country = crow.iloc[0]["CustomerName"], crow.iloc[0]["Country"]
    cur = CC_INFO[cc][1]
    ar = AR[(AR["Customer"] == customer) & (AR["CompanyCode"] == cc)]
    op = OPEN[(OPEN["Customer"] == customer) & (OPEN["CompanyCode"] == cc)]
    od = op[op["DaysOverdue"] > 0]
    cl = ar[ar["ClearingDate"].notna()].assign(late=lambda x: (x["ClearingDate"] - x["NetDueDate"]).dt.days)
    peers = AR[(AR["CompanyCode"] == cc) & AR["ClearingDate"].notna()]
    peer_late = (peers["ClearingDate"] - peers["NetDueDate"]).dt.days.mean()
    avg_late = cl["late"].mean() if len(cl) else float("nan")
    paid_late = (cl["late"] > 0).mean() if len(cl) else float("nan")
    orders = SO[SO["SoldToParty"] == customer].sort_values("SalesOrderDate", ascending=False)
    pending = orders[(orders["OverallDeliveryStatus"] != "C") | (orders["OverallOrdReltdBillgStatus"] != "C")]
    over90 = od[od["DaysOverdue"] > 90]["AmountEUR"].sum()

    # aging buckets
    bk = op.groupby("Bucket", observed=False)["AmountEUR"].sum().reindex(BUCKETS).fillna(0)
    f_age = go.Figure(go.Bar(
        x=BUCKETS, y=bk.values, marker=dict(color=BUCKET_COLORS, line=dict(color="white", width=1)),
        text=[money(v) if v else "" for v in bk.values], textposition="outside", cliponaxis=False,
        customdata=op.groupby("Bucket", observed=False).size().reindex(BUCKETS).fillna(0).values,
        hovertemplate="<b>%{x}</b><br>€%{y:,.0f} · %{customdata} items<extra></extra>"))
    f_age.update_layout(margin=dict(t=18, l=4, r=4, b=4), height=250, bargap=0.2)
    f_age.update_yaxes(tickprefix="€", tickformat="~s", range=[0, max(bk.max() * 1.25, 1)])
    f_age.update_xaxes(tickfont=dict(size=10))
    # payment behaviour
    if len(cl):
        f_pay = go.Figure(go.Scatter(
            x=cl["ClearingDate"], y=cl["late"], mode="markers", name="Cleared items",
            marker=dict(color=FIORI_COLORS[0], opacity=0.7, size=np.clip(np.sqrt(cl["AmountEUR"]) / 45, 5, 18),
                        line=dict(color="white", width=0.5)),
            customdata=np.column_stack([cl["AccountingDocument"], cl["AmountEUR"]]),
            hovertemplate="Doc %{customdata[0]}<br>Paid %{x|%d %b %Y}: %{y:+.0f} days vs due<br>"
                          "€%{customdata[1]:,.0f}<extra></extra>"))
        f_pay.add_hline(y=0, line=dict(color=BRAND["success"], width=1.5),
                        annotation_text="on due date", annotation_position="bottom right",
                        annotation_font=dict(size=10, color=BRAND["success"]))
        f_pay.add_hline(y=avg_late, line=dict(color=BRAND["critical"], dash="dash", width=1.5),
                        annotation_text=f"avg {avg_late:+.0f} d", annotation_position="top left",
                        annotation_font=dict(size=10, color=BRAND["critical"]))
        f_pay.add_hline(y=peer_late, line=dict(color="#8396A8", dash="dot", width=1),
                        annotation_text=f"peers {peer_late:+.0f} d", annotation_position="top right",
                        annotation_font=dict(size=10, color="#556B82"))
        f_pay.update_layout(margin=dict(t=18, l=4, r=4, b=4), height=250, showlegend=False)
        f_pay.update_yaxes(ticksuffix=" d")
        f_pay.update_xaxes(showgrid=False, tickformat="%b %y")
    else:
        f_pay = empty_fig("No cleared items yet")
        f_pay.update_layout(height=250)

    # tables
    items = od.sort_values("DaysOverdue", ascending=False).head(8)
    if items.empty:
        items = op.sort_values("NetDueDate").head(8)
    item_rows = []
    for r in items.itertuples():
        hi = doc is not None and r.AccountingDocument == str(doc)
        item_rows.append([
            dmc.TableTd(dmc.Anchor(r.AccountingDocument,
                                   href=journal_entry_url(r.AccountingDocument, cc, r.FiscalYear),
                                   target="_blank", size="xs", fw=700 if hi else 400)),
            dmc.TableTd(f"{r.NetDueDate:%d %b %y}"),
            dmc.TableTd(dmc.Badge(f"{r.DaysOverdue}d" if r.DaysOverdue > 0 else "not due", size="sm",
                                  variant="filled" if r.DaysOverdue > 90 else "light",
                                  color="red" if r.DaysOverdue > 90 else "orange" if r.DaysOverdue > 0 else "gray")),
            dmc.TableTd(f"{r.AmountInCompanyCodeCurrency:,.0f} {cur}", style={"textAlign": "right"}),
        ])
    so_rows = []
    for r in pending.head(8).itertuples():
        d, b = DELIV[r.OverallDeliveryStatus], BILL[r.OverallOrdReltdBillgStatus]
        so_rows.append([
            dmc.TableTd(dmc.Anchor(r.SalesOrder, href=sales_order_url(r.SalesOrder), target="_blank", size="xs")),
            dmc.TableTd(f"{r.SalesOrderDate:%d %b %y}"),
            dmc.TableTd(dmc.Badge(d[0], size="sm", variant="light", color=d[1])),
            dmc.TableTd(dmc.Badge(b[0], size="sm", variant="light", color=b[1])),
            dmc.TableTd(f"{r.TotalNetAmount:,.0f} {r.TransactionCurrency}", style={"textAlign": "right"}),
        ])

    body = dmc.Stack(gap="md", children=[
        dmc.Group(justify="space-between", align="flex-start", children=[
            dmc.Stack(gap=4, children=[
                dmc.Group(gap="xs", children=[
                    dmc.Badge(f"Customer {customer}", variant="light", color="sapblue"),
                    dmc.Badge(f"Company code {cc} · {CC_INFO[cc][0]}", variant="outline", color="gray"),
                    dmc.Badge(country, variant="outline", color="gray"),
                    dmc.Badge(cur, variant="outline", color="gray"),
                ]),
                dmc.Text(f"{len(ar):,} invoices since Jan 2025 · {len(cl):,} cleared · {len(op):,} open",
                         size="xs", c="dimmed"),
            ]),
            dmc.Group(gap="xs", children=[
                link_btn("Customer in SAP Fiori", customer_url(customer), "tabler:user-search"),
                link_btn("Journal entry in SAP Fiori", journal_entry_url(doc, cc, fy), "tabler:file-invoice",
                         "light") if doc else None,
            ]),
        ]),
        dmc.SimpleGrid(cols={"base": 2, "md": 4}, spacing="sm", children=[
            mini_tile("Open receivables", money(op["AmountEUR"].sum()), f"{len(op)} open items"),
            mini_tile("Overdue", money(od["AmountEUR"].sum()),
                      f"{len(od)} items · {money(over90)} > 90 d",
                      BRAND["error"] if over90 > 0 else BRAND["text"]),
            mini_tile("Avg days late (cleared)", "—" if pd.isna(avg_late) else f"{avg_late:+.0f} d",
                      "—" if pd.isna(paid_late) else f"{paid_late:.0%} paid late · peers {peer_late:+.0f} d",
                      state_color(None if pd.isna(avg_late) else avg_late - peer_late, 3, 10)),
            mini_tile("Orders not fully billed", str(len(pending)),
                      money(pending["AmountEUR"].sum()) + " order value"),
        ]),
        dmc.SimpleGrid(cols={"base": 1, "md": 2}, spacing="md", children=[
            html.Div([dmc.Text("Open AR by aging bucket", fw=700, size="sm"),
                      dcc.Graph(figure=f_age, config={"displayModeBar": False})]),
            html.Div([dmc.Text("Payment behaviour: days vs due date at clearing", fw=700, size="sm"),
                      dcc.Graph(figure=f_pay, config={"displayModeBar": False})]),
        ]),
        dmc.SimpleGrid(cols={"base": 1, "md": 2}, spacing="md", children=[
            html.Div([dmc.Text("Open items" + (" (most overdue first)" if len(od) else ""), fw=700, size="sm", mb=4),
                      small_table(["Journal entry", "Net due", "Overdue", f"Amount ({cur})"], item_rows)
                      if item_rows else dmc.Text("No open items.", size="sm", c="dimmed")]),
            html.Div([dmc.Text("Related sales orders (not fully billed)", fw=700, size="sm", mb=4),
                      small_table(["Sales order", "Date", "Delivery", "Billing", "Net amount"], so_rows)
                      if so_rows else dmc.Text("All orders delivered and billed.", size="sm", c="dimmed")]),
        ]),
    ])
    return f"{name}", body


@callback(Output("cust-modal", "opened"), Output("cust-modal", "title"), Output("cust-body", "children"),
          Input("overdue-grid", "cellClicked"), prevent_initial_call=True)
def open_customer(cell):
    if not cell or cell.get("colId") == "Link":
        return no_update, no_update, no_update
    # dash-ag-grid's cellClicked carries rowId (from getRowId), not the row data: look the item up.
    d = cell.get("data") or {}
    if not d.get("Customer") and cell.get("rowId"):
        cc, doc, fy = str(cell["rowId"]).rsplit("-", 2)
        hit = OPEN[(OPEN["CompanyCode"].astype(str) == cc) & (OPEN["AccountingDocument"].astype(str) == doc)
                   & (OPEN["FiscalYear"].astype(str) == fy)]
        if not hit.empty:
            h = hit.iloc[0]
            d = {"Customer": h["Customer"], "CompanyCode": h["CompanyCode"],
                 "AccountingDocument": h["AccountingDocument"], "FiscalYear": int(h["FiscalYear"])}
    if not d.get("Customer"):
        return no_update, no_update, no_update
    title, body = customer_detail(d["Customer"], d.get("CompanyCode"), d.get("AccountingDocument"),
                                  d.get("FiscalYear"))
    return True, title, body


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 8076)))  # 8050 + app number
