"""
App 3: Holiday Fulfillment Live (real-time streaming)
Summit & Pine Outfitters, fictional company for the Jumpstart 2027 webinar.

Replaces: an ops lead refreshing a warehouse spreadsheet every 15 minutes
during the December peak and pasting screenshots into Slack.

Demo beats:
  1. AI first pass   - prompt the agent to build a streaming app from a simulated order feed
  2. Real-time       - Dash 4.5 streaming callback (async generator + Patch), no dcc.Interval
  3. MCP             - "Which distribution center is falling behind right now?"
  4. Deploy          - Dash Enterprise next to the Sales Review, Restricted to the Ops group
  5. First step      - find one metric your team refreshes by hand and stream it instead
"""
from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime

import plotly.graph_objects as go
from dash import (Dash, Input, LocalSharedStorage, Output, Patch, RedisSharedStorage, State,
                  callback, clientside_callback, ctx, dcc, html, no_update)
from dash.mcp import mcp_enabled

from summit_data import COMPANY, DISTRIBUTION_CENTERS, fulfillment_snapshot

# Locally: in-memory storage. On Dash Enterprise: attach a Redis service and REDIS_URL is set for you.
storage = RedisSharedStorage() if os.environ.get("REDIS_URL") else LocalSharedStorage()

app = Dash(
    __name__,
    title="Holiday Fulfillment Live",
    enable_mcp=True,
    shared_storage=storage,
    update_title=None,
    external_stylesheets=[
        "https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap"
    ],
)
server = app.server

# Keep in sync with assets/style.css (same palette as App 1 and App 2)
FONT = "Public Sans, -apple-system, BlinkMacSystemFont, sans-serif"
INK, MUTED, GRID = "#0b0b0b", "#808782", "rgba(15, 35, 30, 0.07)"
DC_COLORS = {DISTRIBUTION_CENTERS[0]: "#1f6b57", DISTRIBUTION_CENTERS[1]: "#d99a1e"}  # pine, amber
# Hover modebar with the plotly.js v4.1 JSON download; the v4 "Share chart" (send to Plotly Cloud) button is off
# because this app is restricted to the Ops group.
GRAPH_CONFIG = {
    "displayModeBar": "hover", "displaylogo": False, "showSendToCloud": False,
    "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"], "modeBarButtonsToAdd": ["downloadjson"],
}
MAX_POINTS = 300  # keep the last 5 minutes on screen
STREAM_SECONDS = 15 * 60  # each stream runs 15 minutes, longer than any demo segment


# ---------------------------------------------------------------------------
# MCP tool. Streaming callbacks can't be MCP tools (they yield many results),
# so expose the same feed as a plain function the assistant can call.
# ---------------------------------------------------------------------------

@mcp_enabled(name="get_fulfillment_status", expose_docstring=True)
def get_fulfillment_status() -> dict:
    """Live status of Summit & Pine's two distribution centers right now:
    orders per minute, picks per minute, order backlog, and late-shipment risk (%).
    A center is 'falling behind' when orders per minute exceed picks per minute
    and late-shipment risk is above the alert threshold (default 40%)."""
    snap = fulfillment_snapshot()
    threshold = app.shared_storage.get("alert_threshold", 40)
    for dc, m in snap["centers"].items():
        m["status"] = "falling behind" if m["late_shipment_risk_pct"] >= threshold else "on track"
    snap["alert_threshold_pct"] = threshold
    return snap


# ---------------------------------------------------------------------------
# Layout pieces
# ---------------------------------------------------------------------------

def card_head(title: str, hint: str | None = None) -> html.Div:
    return html.Div(
        [html.Div(html.Span(title, className="section-title"), className="card-title"),
         html.Span(hint, className="hint") if hint else None],
        className="card-head",
    )


def empty_chart(unit: str, fmt: str = ",.0f") -> go.Figure:
    fig = go.Figure([
        go.Scatter(x=[], y=[], mode="lines", name=dc.split(" ")[0], line=dict(color=DC_COLORS[dc], width=2.2, shape="spline", smoothing=0.4),
                   hovertemplate=f"%{{y:{fmt}}} {unit}")
        for dc in DISTRIBUTION_CENTERS
    ])
    fig.update_layout(
        template="plotly_white", height=280, margin=dict(l=8, r=8, t=4, b=8), uirevision="keep",
        font=dict(family=FONT, color=MUTED, size=12), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0), hovermode="x unified",
        # plotly.js v4: hover labels float as cards without the pointer triangle
        hoverlabel=dict(bgcolor="#fff", bordercolor="#cfd3d1", font=dict(family=FONT, color=INK, size=12), showarrow=False),
    )
    fig.update_xaxes(type="date", tickformat="%H:%M:%S", showgrid=False, zeroline=False, linecolor=GRID, tickfont=dict(color=INK),
                     showspikes=True, spikecolor="#cfd3d1", spikethickness=1, spikedash="solid", spikemode="across",
                     unifiedhovertitle=dict(text="<b>%{x|%H:%M:%S}</b>"))  # plotly.js v4: custom unified hover title
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor="rgba(0,0,0,0)", rangemode="tozero", ticksuffix="")
    return fig


def idle_chart(unit: str) -> go.Figure:
    """What a chart shows before the first Go live: no axes, just a prompt."""
    fig = empty_chart(unit)
    fig.update_xaxes(visible=False, showspikes=False)
    fig.update_yaxes(visible=False)
    fig.update_layout(showlegend=False, hovermode=False)
    fig.add_annotation(text="Click <b>Go live</b> to start streaming", x=0.5, y=0.5, xref="paper", yref="paper",
                       showarrow=False, font=dict(size=13, color=MUTED))
    return fig


def dc_card(i: int, dc: str) -> html.Section:
    return html.Section(
        [
            html.Div([html.Span(className="swatch", style={"background": DC_COLORS[dc]}), dc], className="label"),
            html.Div([html.Span("—", id=f"dc{i}-backlog", className="value"), html.Span("orders in backlog", className="unit")],
                     className="value-row"),
            html.Div(html.Div("Waiting for the stream. Click Go live.", className="dc-waiting"), id=f"dc{i}-detail"),
        ],
        className="card dc",
    )


def dc_detail(m: dict, threshold: float) -> list:
    """Stats row and late-shipment risk meter for one center at one tick."""
    risk = m["late_shipment_risk_pct"]
    cls = "down" if risk >= threshold else "up"
    net = m["picks_per_min"] - m["orders_per_min"]
    return [
        html.Div(
            [
                html.Div([html.Div("Orders in", className="stat-label"), html.Div(f"{m['orders_per_min']}/min", className="stat-value")],
                         className="stat"),
                html.Div([html.Div("Picked", className="stat-label"), html.Div(f"{m['picks_per_min']}/min", className="stat-value")],
                         className="stat"),
                html.Div([html.Div("Net", className="stat-label"),
                          html.Div(f"{net:+}/min", className="stat-value " + ("up" if net >= 0 else "down"))], className="stat"),
            ],
            className="stats",
        ),
        html.Div(
            [
                html.Div([html.Span("Late-shipment risk"),
                          html.Span(f"{risk:.0f}%" + (" · over threshold" if cls == "down" else ""), className=f"risk-pill {cls}")],
                         className="risk-head"),
                html.Div([html.Div(className=f"meter-fill {cls}", style={"width": f"{risk}%"}),
                          html.Div(className="meter-mark", style={"left": f"calc({threshold}% - 1px)"},
                                   title=f"Alert threshold {threshold}%")], className="meter"),
                html.Div([html.Span("0%"), html.Span(f"alert at {threshold}%"), html.Span("100%")], className="meter-scale"),
            ]
        ),
    ]


def alert_row(time: str, dc: str, bad: bool, text: str, note: str = "") -> html.Div:
    return html.Div(
        [html.Span(time, className="alert-time"), html.Span("!" if bad else "✓", className="alert-icon"),
         html.Span([html.B(dc), f" {text}", html.Span(f" {note}", className="alert-note") if note else None])],
        className="alert " + ("bad" if bad else "ok"),
    )


# (feature, streaming callbacks, WebSocket callbacks)
CALLBACK_COMPARISON = [
    ("Write it with", "async def + yield", "async def + set_props()"),
    ("Transport", "One open HTTP response", "WebSocket"),
    ("Backend", "Flask, FastAPI or Quart", "FastAPI or Quart only"),
    ("Starts", "On an Input (a click)", "Can start on page load"),
    ("Reads the page mid-run", "No, inputs fixed at start", "Yes, ws.get_prop()"),
]


def explainer_drawer() -> html.Div:
    """Side panel that explains how the page stays live. Opened from the header button."""
    return html.Div(
        [
            html.Div(id="drawer-scrim", className="drawer-scrim", n_clicks=0),
            html.Aside(
                [
                    html.Div(
                        [
                            html.Div([html.Div("Under the hood", className="drawer-kicker"),
                                      html.H2("How this page stays live", className="drawer-title")]),
                            html.Button("×", id="drawer-close", className="drawer-close", title="Close", n_clicks=0),
                        ],
                        className="drawer-head",
                    ),
                    html.Div(
                        [
                            html.Div(
                                [
                                    html.H3("Release schedule", className="drawer-h3"),
                                    html.Ol(
                                        [
                                            html.Li([html.Span("Feb 2026", className="tl-date"), html.Span("Dash 4.0")]),
                                            html.Li([html.Span("Jun 2026", className="tl-date"),
                                                     html.Span("Dash 4.2 · WebSocket callbacks (FastAPI)")]),
                                            html.Li([html.Span("Jun 2026", className="tl-date"),
                                                     html.Span(["Dash 4.3 · MCP with ", html.Code("enable_mcp=True")])]),
                                            html.Li([html.Span("Oct 2026", className="tl-date"),
                                                     html.Span("Dash 4.5 · streaming callbacks")], className="now"),
                                        ],
                                        className="timeline",
                                    ),
                                ]
                            ),
                            html.Div(
                                [
                                    html.H3("Streaming vs WebSocket callbacks", className="drawer-h3"),
                                    html.P("Both push updates to the browser while the callback is still running, "
                                           "with no polling and no dcc.Interval.", className="src-body"),
                                    html.Div(
                                        html.Table(
                                            [
                                                html.Thead(html.Tr([html.Th(""), html.Th("Streaming", className="hl"),
                                                                    html.Th("WebSocket")])),
                                                html.Tbody([html.Tr([html.Td(f, className="feat"), html.Td(s, className="hl"),
                                                                     html.Td(w)])
                                                            for f, s, w in CALLBACK_COMPARISON]),
                                            ],
                                            className="cmp-table",
                                        ),
                                        className="table-scroll",
                                    ),
                                    html.Ul(
                                        [
                                            html.Li([html.B("This app streams: "),
                                                     "it runs on Flask under gunicorn and starts on the Go live click."]),
                                            html.Li([html.B("Pick WebSocket when: "),
                                                     "the page must be live on load or the loop must keep reading the page."]),
                                        ],
                                        className="src-notes",
                                    ),
                                ]
                            ),
                            html.Div(["Docs: dash.plotly.com/streaming-callbacks"], className="drawer-foot"),
                        ],
                        className="drawer-body",
                    ),
                ],
                className="drawer",
                **{"aria-label": "How this page stays live"},
            ),
        ],
        id="drawer-root",
        className="drawer-root",
    )


def layout():
    return html.Div(
        [
            dcc.Store(id="session", data=str(uuid.uuid4())),  # one id per open tab, for the stop button
            dcc.Store(id="threshold-saved"),
            html.Header(
                html.Div(
                    [
                        html.Div(
                            [
                                html.Div([COMPANY, html.Span("/", className="sep"), "Operations", html.Span("/", className="sep"),
                                          "Distribution centers"], className="crumbs"),
                                html.H1("Holiday fulfillment live", className="title"),
                                html.Div("Order intake and picking at both distribution centers, streamed second by second during the "
                                         "December peak. Replaces the 15-minute spreadsheet refresh.", className="summary"),
                            ]
                        ),
                        html.Button([html.Span("⚡", className="btn-icon"), "How it streams"], id="drawer-open",
                                    className="btn btn-glass", n_clicks=0),
                    ],
                    className="header-inner",
                ),
                className="header",
            ),
            explainer_drawer(),
            html.Main(
                [
                    html.Section(
                        [
                            card_head("Live feed", "Each run streams for 15 minutes. Stop ends it for this tab only."),
                            html.Div(
                                [
                                    html.Div([html.Button("Go live", id="start", className="btn btn-primary"),
                                              html.Button("Stop", id="stop", className="btn btn-soft-bad")],
                                             className="stream-actions"),
                                    html.Div(
                                        [html.Label("Alert when late-shipment risk is at or above", htmlFor="threshold", className="field-label"),
                                         dcc.Slider(10, 90, 5, value=40, id="threshold", allow_direct_input=False,
                                                    marks={v: f"{v}%" for v in (10, 30, 50, 70, 90)},
                                                    tooltip={"placement": "top", "template": "{value}%"})],
                                        className="threshold",
                                    ),
                                    html.Span("Not streaming", id="live-status", className="status idle"),
                                ],
                                className="stream-bar",
                            ),
                        ],
                        className="card",
                    ),
                    html.Div([dc_card(0, DISTRIBUTION_CENTERS[0]), dc_card(1, DISTRIBUTION_CENTERS[1])], className="grid-1-1"),
                    html.Div(
                        [
                            html.Section([card_head("Orders per minute", "Last 5 minutes, both centers"),
                                          dcc.Graph(id="orders", figure=idle_chart("orders/min"), config=GRAPH_CONFIG)],
                                         className="card"),
                            html.Section([card_head("Order backlog", "Orders received but not yet picked"),
                                          dcc.Graph(id="backlog", figure=idle_chart("orders waiting"), config=GRAPH_CONFIG)],
                                         className="card"),
                        ],
                        className="grid-1-1",
                    ),
                    html.Section([card_head("Alerts", "Newest first"), html.Div(id="alerts", className="feed")], className="card"),
                    html.Footer("Summit & Pine Outfitters and every number here are simulated. MCP endpoint: <app-url>/_mcp",
                                className="foot"),
                ],
                className="main",
            ),
        ]
    )


app.layout = layout

# Open and close the explainer in the browser; no server round trip.
clientside_callback(
    """
    function(openClicks, closeClicks, scrimClicks) {
        const id = dash_clientside.callback_context.triggered_id;
        return id === "drawer-open" ? "drawer-root open" : "drawer-root";
    }
    """,
    Output("drawer-root", "className"),
    Input("drawer-open", "n_clicks"),
    Input("drawer-close", "n_clicks"),
    Input("drawer-scrim", "n_clicks"),
    prevent_initial_call=True,
)


@callback(Output("threshold-saved", "data"), Input("threshold", "value"), mcp_enabled=False)
def save_threshold(value):
    # Shared so the MCP tool uses the same threshold the ops lead set on screen.
    ctx.shared_storage.set("alert_threshold", value)
    return value


@callback(Output("stop", "n_clicks"), Input("stop", "n_clicks"), State("session", "data"), prevent_initial_call=True, mcp_enabled=False)
def stop_stream(_, session):
    ctx.shared_storage.set(f"stop:{session}", True, ttl=60)
    return no_update


@callback(
    Output("orders", "figure"),
    Output("backlog", "figure"),
    Output("dc0-backlog", "children"), Output("dc0-detail", "children"),
    Output("dc1-backlog", "children"), Output("dc1-detail", "children"),
    Output("alerts", "children"),
    Output("live-status", "children"), Output("live-status", "className"),
    Input("start", "n_clicks"),
    State("session", "data"),
    State("threshold", "value"),
    prevent_initial_call=True,
    mcp_enabled=False,
)
async def stream_feed(_, session, threshold):
    """Dash 4.5 streaming callback: each yield goes straight to the browser."""
    ctx.shared_storage.delete(f"stop:{session}")
    # First frame: reset charts and log.
    yield (empty_chart("orders/min"), empty_chart("orders waiting"), "—", no_update, "—", no_update, [],
           "Live", "status live")

    alerted = {dc: False for dc in DISTRIBUTION_CENTERS}
    for _tick in range(STREAM_SECONDS):
        if ctx.shared_storage.get(f"stop:{session}"):
            yield (no_update,) * 7 + ("Stopped", "status stopped")
            return

        snap = fulfillment_snapshot(datetime.now())
        threshold = ctx.shared_storage.get("alert_threshold", threshold)
        now = snap["timestamp"]

        orders_patch, backlog_patch, log_patch = Patch(), Patch(), Patch()
        cards = []
        for i, dc in enumerate(DISTRIBUTION_CENTERS):
            m = snap["centers"][dc]
            # Append one point per series instead of resending the whole figure.
            orders_patch["data"][i]["x"].append(now)
            orders_patch["data"][i]["y"].append(m["orders_per_min"])
            backlog_patch["data"][i]["x"].append(now)
            backlog_patch["data"][i]["y"].append(m["backlog"])
            if _tick >= MAX_POINTS:  # drop the oldest point so the window scrolls
                for p in (orders_patch, backlog_patch):
                    del p["data"][i]["x"][0]
                    del p["data"][i]["y"][0]

            risk = m["late_shipment_risk_pct"]
            cards += [f"{m['backlog']:,}", dc_detail(m, threshold)]

            if risk >= threshold and not alerted[dc]:
                log_patch.prepend(alert_row(now[11:], dc, True, f"late-shipment risk {risk:.0f}% (backlog {m['backlog']:,}).",
                                            "Consider moving pickers from the other center."))
                alerted[dc] = True
            elif risk < threshold * 0.75 and alerted[dc]:
                log_patch.prepend(alert_row(now[11:], dc, False, f"recovered, late-shipment risk {risk:.0f}%."))
                alerted[dc] = False

        yield orders_patch, backlog_patch, *cards, log_patch, "Live", "status live"
        await asyncio.sleep(1)

    yield (no_update,) * 7 + ("Stream ended", "status idle")


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 8063)))
