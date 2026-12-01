"""Shared layout pieces: header (with the view tabs), time bar, KPI tiles and cards."""

from __future__ import annotations

import re

import dash_mantine_components as dmc
import pandas as pd
from dash import dcc, html
from dash_iconify import DashIconify

import data_store as ds
from why_plotly import header_buttons

NAV_ITEMS = [
    {"id": "nav-flows", "href": "/", "label": "Grid Flows", "hint": "Hourly power flows between grid operators"},
    {"id": "nav-wind", "href": "/wind-field", "label": "Wind Field", "hint": "Hub-height wind across the wind belt"},
]

def icon(name: str, size: int = 16, **kw) -> DashIconify:
    return DashIconify(icon=name, width=size, **kw)


def header() -> dmc.AppShellHeader:
    last = pd.Timestamp(ds.meta()["eia930_last_hour"]).tz_convert(ds.LOCAL_TZ)
    brand = dmc.Group(
        [
            html.Img(src="/assets/plotly-logo-white.svg", className="brand-logo", alt="Plotly"),
            html.Div(className="brand-divider"),
            html.Div(
                [
                    html.Div("Wind Energy Demo", className="brand-title"),
                    html.Div("Post-event review of the U.S. Lower 48 grid", className="brand-subtitle"),
                ]
            ),
        ],
        gap="md",
        wrap="nowrap",
    )
    tabs = html.Nav(
        [dcc.Link(item["label"], href=item["href"], id=item["id"], className="hdr-tab", title=item["hint"]) for item in NAV_ITEMS],
        className="hdr-tabs",
    )
    status = dmc.Group(
        [
            html.Div(html.Span(id="hdr-event", className="hdr-event"), className="hdr-pill"),
            html.Div(
                [html.Span("EIA-930 through", className="hdr-k"), html.Span(f"{last:%-d %b %Y}", className="hdr-v")],
                className="hdr-meta hide-md",
            ),
            # "View source" + "Why Plotly" (why_plotly.py; add_why_plotly is called with floating=False)
            html.Div(header_buttons("wind-energy-demo", className="hdr-btn"), className="hdr-actions"),
        ],
        gap="lg",
        wrap="nowrap",
    )
    left = dmc.Group([brand, tabs], gap=40, wrap="nowrap", h="100%")
    return dmc.AppShellHeader(dmc.Group([left, status], justify="space-between", h="100%", px="lg", wrap="nowrap"), className="app-header")


def time_bar() -> html.Div:
    # "Uri · Feb 2021" -> "Uri 2021": the header pill carries the full event name
    ev = [{"value": k, "label": re.sub(r" · [A-Za-z]{3} ", " ", ds.events()[k]["short"])} for k in ds.EVENT_ORDER]
    return html.Div(
        [
            dmc.SegmentedControl(id="event", data=ev, value=ds.EVENT_ORDER[0], className="event-switch", size="xs", radius="xl"),
            html.Div(className="tb-divider"),
            dmc.Group(
                [
                    dmc.ActionIcon(icon("tabler:player-skip-back-filled", 14), id="prev-btn", variant="subtle", color="charcoal", radius="xl", size="md"),
                    dmc.ActionIcon(icon("tabler:player-play-filled", 16), id="play-btn", variant="filled", color="charcoal", radius="xl", size="lg"),
                    dmc.ActionIcon(icon("tabler:player-skip-forward-filled", 14), id="next-btn", variant="subtle", color="charcoal", radius="xl", size="md"),
                ],
                gap=4,
                wrap="nowrap",
            ),
            html.Div(
                [
                    html.Div(id="hour-label", className="hour-label"),
                    dmc.Slider(id="hour-slider", min=0, max=1, step=1, value=0, size="sm", color="peach.5", label=None, updatemode="drag", className="hour-slider", thumbSize=14),
                ],
                className="tb-time",
            ),
            dmc.SegmentedControl(id="speed", data=[{"value": "900", "label": "1×"}, {"value": "450", "label": "2×"}, {"value": "220", "label": "4×"}], value="450", size="xs", radius="xl", className="speed-switch"),
        ],
        className="time-bar glass",
    )


def kpi(label: str, value_id: str, sub_id: str | None = None, accent: bool = False) -> html.Div:
    return html.Div(
        [
            html.Div(label, className="kpi-label"),
            html.Div("—", id=value_id, className="kpi-value"),
            html.Div("", id=sub_id, className="kpi-sub") if sub_id else None,
        ],
        className="kpi" + (" kpi-accent" if accent else ""),
    )


def card(children, className: str = "", **kw) -> html.Div:
    return html.Div(children, className=f"card {className}".strip(), **kw)


def card_title(title: str, subtitle: str | None = None, right=None) -> html.Div:
    return html.Div(
        [
            html.Div([html.Div(title, className="card-title"), html.Div(subtitle, className="card-sub") if subtitle else None]),
            right,
        ],
        className="card-head",
    )


def graph(id_: str, figure=None, className: str = "", config: dict | None = None, **kw) -> dcc.Graph:
    from theme import GRAPH_CONFIG

    return dcc.Graph(id=id_, figure=figure or {}, config={**GRAPH_CONFIG, **(config or {})}, className=className, **kw)
