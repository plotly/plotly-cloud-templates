"""
Downtime Reason Coding

A Dash app that writes back to a database. Line stops arrive from the PLCs with only
an alarm code. An operator picks a category, reason and action for each one in an
AG Grid and saves them to SQLite. The report tab then reads the database back, so it
shows every visitor's saved stops, yours included.

The plant and its stops are synthetic, see plant.py. Storage and its safety limits
are in db.py.
"""

import uuid
from collections import defaultdict

import dash
import dash_ag_grid as dag
import dash_mantine_components as dmc
from dash import Input, Output, State, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate
from dash_iconify import DashIconify

import db
import plant
from why_plotly import add_why_plotly, header_buttons

APP_FOLDER = "downtime-reason-coding"
BATCH_SIZE = 5

# Colours, kept in sync with assets/style.css
MUTED = "#7a8494"
FONT = "Barlow, system-ui, sans-serif"
# One fixed colour per category, in this order (validated categorical slots 1-6)
CAT_COLORS = {
    "Mechanical": "#257de0",
    "Electrical": "#f47230",
    "Material": "#00b894",
    "Changeover": "#f2a600",
    "Quality": "#ee7fac",
    "People": "#008a17",
}
THEME = {"fontFamily": FONT, "primaryColor": "teal", "defaultRadius": "md",
         "fontFamilyMonospace": "JetBrains Mono, ui-monospace, monospace"}

app = dash.Dash(
    __name__,
    title="Downtime Reason Coding",
    suppress_callback_exceptions=True,  # the "See it in the report" button is created by a callback
    external_stylesheets=[
        "https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600;700"
        "&family=JetBrains+Mono:wght@400;500&display=swap"
    ],
)
server = app.server


# ---------- the classify grid ----------

# The three columns the operator fills in. Each cell is a native <select>
# (SelectCell in assets/dashAgGridComponentFunctions.js), so there's no free text.
EDIT_COL = {"cellRenderer": "SelectCell", "cellClass": "edit-cell", "minWidth": 150, "flex": 1}

CLASSIFY_COLS = [
    {"field": "stopped_at", "headerName": "Stopped (UTC)", "width": 126,
     "valueFormatter": {"function": "params.value.slice(11)"}},
    {"field": "line", "headerName": "Line", "width": 112},
    {"field": "machine", "headerName": "Machine", "width": 110},
    {"field": "alarm", "headerName": "PLC alarm", "minWidth": 160, "flex": 1.2, "cellClass": "mono-cell",
     "tooltipField": "alarm"},
    {"field": "minutes", "headerName": "Min", "width": 66, "type": "rightAligned"},
    EDIT_COL | {"field": "category", "headerName": "Category",
                "cellRendererParams": {"values": plant.CATEGORIES},
                "valueSetter": {"function": "setCategory(params)"}},
    # options come from the row's category, via dashGridOptions.context.reasons
    EDIT_COL | {"field": "reason", "headerName": "Reason", "minWidth": 190,
                "cellRendererParams": {"dependsOn": "category"}},
    EDIT_COL | {"field": "action", "headerName": "Action taken", "minWidth": 180,
                "cellRendererParams": {"values": plant.ACTIONS}},
    {"colId": "status", "headerName": "Status", "width": 126,
     "valueGetter": {"function": "rowStatus(params)"},
     "cellRenderer": "StatusPill"},
]

classify_grid = dag.AgGrid(
    id="classify-grid",
    className="ag-theme-alpine dt-grid",
    columnDefs=CLASSIFY_COLS,
    rowData=[],
    getRowId="params.data.event_id",
    defaultColDef={"sortable": False, "resizable": True, "suppressMovable": True},
    dashGridOptions={
        "domLayout": "autoHeight",
        "animateRows": False,
        "rowHeight": 46,
        "headerHeight": 40,
        "tooltipShowDelay": 300,
        "context": {"reasons": plant.REASONS},
    },
    style={"width": "100%"},
)


def classify_panel():
    return html.Div([
        html.Div([
            html.Div([
                html.H2("Stops waiting for a reason", className="panel-title"),
                html.P(
                    "These stops just came in from the line PLCs with only an alarm code. Use the "
                    "yellow dropdowns to pick a category, reason and action, then save them to the "
                    "database. Every visitor gets their own batch.",
                    className="panel-sub",
                ),
            ]),
            html.Div([
                dmc.Button("New batch", id="new-batch", variant="default",
                           leftSection=DashIconify(icon="tabler:refresh", width=16)),
                dmc.Button("Save to database", id="save-btn",
                           leftSection=DashIconify(icon="tabler:database-import", width=17)),
            ], className="panel-actions"),
        ], className="panel-head"),
        classify_grid,
        html.Div(id="save-feedback", className="save-feedback"),
    ], className="card")


# ---------- the report ----------

REPORT_COLS = [
    {"field": "by", "headerName": "Saved by", "width": 132, "cellRenderer": "SourcePill"},
    {"field": "saved_at", "headerName": "Saved (UTC)", "width": 108,
     "valueFormatter": {"function": "params.value.slice(11, 19)"}},
    {"field": "stopped_at", "headerName": "Stopped (UTC)", "width": 124,
     "valueFormatter": {"function": "params.value.slice(11)"}},
    {"field": "line", "headerName": "Line", "width": 136},
    {"field": "machine", "headerName": "Machine", "width": 124},
    {"field": "minutes", "headerName": "Min", "width": 76, "type": "rightAligned"},
    {"field": "category", "headerName": "Category", "width": 130, "cellRenderer": "CategoryDot"},
    {"field": "reason", "headerName": "Reason", "minWidth": 190, "flex": 1},
    {"field": "action", "headerName": "Action taken", "minWidth": 170, "flex": 1},
    {"field": "event_id", "headerName": "Event id", "width": 130, "cellClass": "mono-cell"},
]

report_grid = dag.AgGrid(
    id="report-grid",
    className="ag-theme-alpine dt-grid",
    columnDefs=REPORT_COLS,
    rowData=[],
    getRowId="params.data.event_id",
    defaultColDef={"sortable": True, "resizable": True, "filter": True},
    dashGridOptions={"animateRows": False, "rowHeight": 38, "headerHeight": 38, "pagination": True,
                     "paginationPageSize": 15, "paginationPageSizeSelector": False,
                     "rowClassRules": {"mine-row": "params.data.by === 'You'"}},
    style={"height": "620px", "width": "100%"},
)

def report_panel():
    return html.Div([
        html.Div(id="query-strip", className="query-strip"),
        html.Div([
            html.Div([
                html.H2("Your stops, read back from the database", className="panel-title"),
                html.P("Rows saved from this page, as the database returns them.", className="panel-sub"),
            ], className="panel-head-text"),
            html.Div(id="mine-list"),
        ], className="card"),
        html.Div(id="kpis", className="kpis"),
        html.Div([
            html.Div([
                html.Div([
                    html.H3("Every row in the events table", className="chart-title"),
                    html.P("Your rows are highlighted. Other visitors' saves appear as they happen.",
                           className="chart-sub"),
                ]),
                dmc.SegmentedControl(
                    id="row-scope", value="all", size="sm", color="teal",
                    data=[{"label": "All rows", "value": "all"}, {"label": "Only mine", "value": "mine"}],
                ),
            ], className="chart-head"),
            report_grid,
        ], className="card"),
    ], className="report")


def kpi(label, value, note=None):
    return html.Div([
        html.Div(label, className="kpi-label"),
        html.Div(value, className="kpi-value"),
        html.Div(note, className="kpi-note") if note else None,
    ], className="kpi")


def mine_list(rows):
    if not rows:
        return html.Div([
            DashIconify(icon="tabler:database-off", width=22, color=MUTED),
            html.Span("You haven't saved any stops from this page yet. Code a few on the "
                      "Classify tab and they'll show up here."),
        ], className="empty")
    return html.Div([
        html.Div([
            html.Div([
                html.Span(className="swatch", style={"background": CAT_COLORS[r["category"]]}),
                html.Span(r["reason"], className="mine-reason"),
                html.Span(f"{r['minutes']} min", className="mine-min"),
            ], className="mine-top"),
            html.Div(f"{r['line']} · {r['machine']} · stopped {r['stopped_at'][11:]}", className="mine-meta"),
            html.Div([html.Span(r["category"]), " → ", html.Span(r["action"])], className="mine-meta"),
            html.Div([
                DashIconify(icon="tabler:circle-check-filled", width=14, color="#0e7c5a"),
                html.Span(f"In database · saved {r['saved_at'][11:]} UTC"),
            ], className="mine-foot", title=f"events.event_id = {r['event_id']}"),
        ], className="mine-card")
        for r in rows
    ], className="mine-grid")


# ---------- layout ----------

def storage_badge():
    if db.PERSISTENT:
        return dmc.Tooltip(
            dmc.Badge("Persistent filesystem · downtime.db", variant="light", color="teal",
                      leftSection=DashIconify(icon="tabler:database", width=13), className="store-badge"),
            label=f"SQLite at {db.DB_PATH}, on a Plotly Cloud persistent filesystem. Saves survive "
                  "restarts and are shared by every instance of the app.", multiline=True, w=280)
    return dmc.Tooltip(
        dmc.Badge("Local disk · data_local/downtime.db", variant="light", color="orange",
                  leftSection=DashIconify(icon="tabler:database", width=13), className="store-badge"),
        label="DATA_DIR isn't set, so the database is on local disk. On Plotly Cloud, attach a "
              "persistent filesystem at /data and set DATA_DIR=/data.", multiline=True, w=280)


def layout():
    header = dmc.AppShellHeader(
        html.Div([
            html.Div([
                html.Div(DashIconify(icon="tabler:bottle", width=22, color="#fff"), className="brand-mark"),
                html.Div([
                    html.Div("Downtime Reason Coding", className="brand-title"),
                    html.Div("Riverside bottling plant · 3 lines", className="brand-sub"),
                ]),
            ], className="brand"),
            html.Div([
                storage_badge(),
                html.Div(header_buttons(APP_FOLDER, className="header-btn"), className="header-actions"),
            ], className="header-right"),
        ], className="header-inner"),
        className="header",
    )
    tabs = dmc.Tabs(
        [
            dmc.TabsList([
                dmc.TabsTab("1 · Classify stops", value="classify",
                            leftSection=DashIconify(icon="tabler:pencil", width=16)),
                dmc.TabsTab("2 · Downtime report (live from database)", value="report",
                            leftSection=DashIconify(icon="tabler:chart-bar", width=16)),
            ], className="tabs-list"),
            dmc.TabsPanel(classify_panel(), value="classify", pt="lg"),
            dmc.TabsPanel(report_panel(), value="report", pt="lg"),
        ],
        id="tabs", value="classify", variant="outline",
    )
    return dmc.MantineProvider(
        dmc.AppShell([
            header,
            dmc.AppShellMain(html.Div(tabs, className="page")),
            dcc.Store(id="session", data=uuid.uuid4().hex),
            dcc.Store(id="batch", data=plant.new_batch(BATCH_SIZE)),
            dcc.Store(id="db-version", data=0),
            dcc.Interval(id="poll", interval=10_000),
        ], header={"height": 64}, padding=0),
        theme=THEME,
    )


app.layout = layout
add_why_plotly(app, APP_FOLDER, floating=False)


# ---------- callbacks ----------

@app.callback(
    Output("classify-grid", "rowData"),
    Output("save-feedback", "children"),
    Output("db-version", "data"),
    Input("batch", "data"),
    Input("save-btn", "n_clicks"),
    Input("new-batch", "n_clicks"),
    State("classify-grid", "rowData"),
    State("session", "data"),
    State("db-version", "data"),
)
def classify(batch, _save, _new, rows, session, version):
    trigger = ctx.triggered_id
    if trigger == "new-batch":
        return plant.new_batch(BATCH_SIZE), None, no_update
    if trigger != "save-btn":
        return batch, None, no_update

    rows = rows or []
    ready = [r for r in rows if not r.get("saved") and r.get("category") and r.get("reason") and r.get("action")]
    saved, msg, info = db.save(ready, session)
    if not saved:
        return no_update, dmc.Alert(msg, color="orange", variant="light",
                                    icon=DashIconify(icon="tabler:alert-circle")), no_update

    ids = set(saved)
    rows = [r | {"saved": True} if r["event_id"] in ids else r for r in rows]
    feedback = dmc.Alert(
        html.Div([
            html.Div([
                html.Div(msg, className="fb-title"),
                html.Code(f"INSERT INTO events … VALUES (…)  ·  {info['rows']} row{'s' * (info['rows'] != 1)}"
                          f"  ·  {info['ms']:.0f} ms  ·  {info['at'][11:]} UTC", className="fb-sql"),
            ]),
            dmc.Button("See it in the report", id="go-report", variant="filled", color="teal", size="xs",
                       rightSection=DashIconify(icon="tabler:arrow-right", width=14)),
        ], className="fb-row"),
        color="teal", variant="light", icon=DashIconify(icon="tabler:database-check"),
    )
    return rows, feedback, (version or 0) + 1


@app.callback(Output("tabs", "value"), Input("go-report", "n_clicks"), prevent_initial_call=True)
def go_report(n):
    if not n:
        raise PreventUpdate
    return "report"


@app.callback(
    Output("query-strip", "children"),
    Output("mine-list", "children"),
    Output("kpis", "children"),
    Output("report-grid", "rowData"),
    Output("row-scope", "data"),
    Input("tabs", "value"),
    Input("db-version", "data"),
    Input("poll", "n_intervals"),
    State("session", "data"),
)
def refresh_report(tab, _version, _poll, session):
    if tab != "report":
        raise PreventUpdate
    rows, ms, at = db.report()
    for r in rows:
        r["by"] = "You" if r["session"] == session else "Another visitor"
        r.pop("session")
    mine = [r for r in rows if r["by"] == "You"]

    strip = [
        DashIconify(icon="tabler:database-search", width=18, className="qs-icon"),
        html.Code("SELECT * FROM events ORDER BY saved_at DESC", className="qs-sql"),
        html.Span(f"{len(rows)} rows · {ms:.0f} ms · read at {at[11:]} UTC", className="qs-meta"),
        html.Span("Refreshes every 10 s", className="qs-live"),
    ]

    total = sum(r["minutes"] for r in rows)
    by_reason = defaultdict(int)
    for r in rows:
        by_reason[r["reason"]] += r["minutes"]
    top_reason, top_min = max(by_reason.items(), key=lambda kv: kv[1]) if by_reason else ("–", 0)
    kpis = [
        kpi("Coded stops", f"{len(rows)}", f"newest {db.MAX_ROWS} are kept"),
        kpi("Downtime explained", f"{total / 60:.1f} h", f"{total:,} minutes"),
        kpi("Your saves", f"{len(mine)}", f"{sum(r['minutes'] for r in mine)} minutes" if mine else "none yet"),
        kpi("Biggest loss", top_reason, f"{top_min} min · {top_min / total:.0%} of the total" if total else None),
    ]
    return (strip, mine_list(mine), kpis, rows,
            [{"label": f"All rows ({len(rows)})", "value": "all"},
             {"label": f"Only mine ({len(mine)})", "value": "mine"}])


@app.callback(Output("report-grid", "filterModel"), Input("row-scope", "value"))
def filter_scope(scope):
    if scope == "mine":
        return {"by": {"filterType": "text", "type": "equals", "filter": "You"}}
    return {}


if __name__ == "__main__":
    app.run(debug=True, port=8061)
