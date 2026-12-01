"""Specialty trace types: indicator, sankey, table — plus Gantt/timeline and
bullet-chart variants of bar."""

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src import data
from src.theme import finalize, hex_to_rgba, palette

CATEGORY = "Specialty"


def build_indicator():
    d = data.indicator_data()
    fig = go.Figure(
        go.Indicator(
            mode="number+delta+gauge",
            value=d["value"],
            number=dict(suffix="%", valueformat=".2f", font=dict(size=46, color="#7048e8")),
            delta=dict(reference=d["reference"], relative=False, valueformat=".2f",
                       increasing=dict(color="#0ca678"), decreasing=dict(color="#e03131"),
                       font=dict(size=18)),
            title=dict(text="Quarterly Growth Rate", font=dict(size=16, color="#495057")),
            gauge=dict(
                axis=dict(range=[0, 12], ticksuffix="%", tickcolor="#495057", tickwidth=1.5),
                bar=dict(color="#7048e8", thickness=0.75),
                bgcolor="white",
                borderwidth=1.5,
                bordercolor="rgba(148,163,184,0.4)",
                steps=[
                    dict(range=[0, 5], color="rgba(224,49,49,0.18)"),
                    dict(range=[5, 8], color="rgba(240,140,0,0.18)"),
                    dict(range=[8, 12], color="rgba(12,166,120,0.18)"),
                ],
                threshold=dict(line=dict(color="#f72585", width=4), thickness=0.9, value=d["target"]),
            ),
            domain=dict(x=[0, 1], y=[0, 1]),
        )
    )
    return finalize(fig, "Indicator — Quarterly Growth KPI Gauge", subtitle="Violet gauge bar, tri-color risk bands and a magenta target threshold line", height=440)


def build_sankey():
    d = data.sankey_data()
    n_sources = 5
    source_colors = palette("aurora")
    grid_color = "#4263eb"
    consumer_colors = palette("sorbet")[1:4]
    node_colors = source_colors[:n_sources] + [grid_color] + consumer_colors
    link_colors = [hex_to_rgba(source_colors[i], 0.45) for i in range(n_sources)] + [
        hex_to_rgba(grid_color, 0.4)
    ] * 3
    fig = go.Figure(
        go.Sankey(
            arrangement="snap",
            node=dict(
                label=d["labels"],
                color=node_colors,
                pad=20,
                thickness=20,
                line=dict(color="white", width=1.5),
                hovertemplate="%{label}: %{value} GWh<extra></extra>",
                x=[0.01, 0.01, 0.01, 0.01, 0.01, 0.5, 0.99, 0.99, 0.99],
                y=[0.05, 0.25, 0.5, 0.7, 0.9, 0.5, 0.15, 0.5, 0.85],
            ),
            link=dict(
                source=d["source"], target=d["target"], value=d["value"],
                color=link_colors,
                hovertemplate="%{source.label} \u2192 %{target.label}: %{value} GWh<extra></extra>",
            ),
            orientation="h",
            textfont=dict(size=12, color="#212529"),
        )
    )
    fig.update_layout(colorway=node_colors)
    return finalize(fig, "Sankey — Synthetic Energy Generation & Consumption Flow", subtitle="Per-source rainbow flows converging through the grid to three consumer sectors", height=480)


def build_table():
    d = data.table_data()
    rating_colors = {"A+": "#00b4d8", "A": "#06d6a0", "B+": "#ffd166", "B": "#ff6b6b"}
    row_colors = [rating_colors[r] for r in d["rating"]]
    row_fill = [hex_to_rgba(c, 0.2) for c in row_colors]
    header_colors = ["#5f0f40", "#9a031e", "#fb8b24", "#0f4c5c", "#3a0ca3"]
    fig = go.Figure(
        go.Table(
            columnwidth=[26, 30, 20, 14, 12],
            header=dict(
                values=["Name", "Role", "Department", "Tenure (yrs)", "Rating"],
                fill_color=header_colors,
                font=dict(color="white", size=13),
                align="left",
                height=36,
                line=dict(color="white", width=1),
            ),
            cells=dict(
                values=[d["names"], d["roles"], d["depts"], d["tenure"], d["rating"]],
                fill_color=[
                    ["#f8f9fa" if i % 2 == 0 else "white" for i in range(len(d["names"]))],
                ]
                * 4
                + [row_fill],
                font=dict(color=["#212529"] * 4 + [row_colors], size=12),
                align="left",
                height=32,
                format=[None, None, None, ".1f", None],
                line=dict(color="rgba(148,163,184,0.25)", width=1),
            ),
        )
    )
    return finalize(fig, "Table — Sample Employee Directory", subtitle="Per-column header gradient with rating-tinted rows", height=400)


def build_gantt():
    d = data.gantt_data()
    phase_colors = dict(zip(["Research", "Design", "Engineering", "Launch"], palette("sorbet")[:4]))
    ms_per_day = 24 * 60 * 60 * 1000
    rows = d["rows"]
    tasks = [r["task"] for r in rows]
    fig = go.Figure()
    for phase, color in phase_colors.items():
        phase_rows = [r for r in rows if r["phase"] == phase]
        customdata = [[r["start"], r["end"], r["days"], r["progress"], r["owner"]] for r in phase_rows]
        fig.add_trace(go.Bar(
            y=[r["task"] for r in phase_rows], x=[r["days"] * ms_per_day for r in phase_rows], base=[r["start"] for r in phase_rows],
            orientation="h", name=phase, legendgroup=phase,
            marker=dict(color=hex_to_rgba(color, 0.35), line=dict(color=color, width=1.5), cornerradius=6),
            customdata=customdata,
            hovertemplate="<b>%{y}</b><br>%{customdata[0]} → %{customdata[1]} (%{customdata[2]} d)"
                          "<br>%{customdata[3]}% done · owner %{customdata[4]}<extra>" + phase + "</extra>",
        ))
        fig.add_trace(go.Bar(
            y=[r["task"] for r in phase_rows], x=[r["days"] * ms_per_day * r["progress"] / 100 for r in phase_rows],
            base=[r["start"] for r in phase_rows], orientation="h", legendgroup=phase, showlegend=False,
            marker=dict(color=color, cornerradius=6), width=0.35, hoverinfo="skip",
            text=[f"{r['progress']}%" if r["progress"] else "" for r in phase_rows], textposition="inside", insidetextanchor="start",
            textfont=dict(color="white", size=10),
        ))
    fig.add_vline(x=d["today"], line=dict(color="#e03131", width=1.5, dash="dash"))
    fig.add_annotation(x=d["today"], y=1, yref="paper", text="today", showarrow=False, yanchor="bottom", font=dict(color="#e03131", size=11))
    fig.update_layout(
        barmode="overlay",
        xaxis=dict(type="date", title=None, tickformat="%b %d", dtick=7 * ms_per_day, tickangle=0, showgrid=True),
        yaxis=dict(categoryorder="array", categoryarray=tasks, autorange="reversed", title=None),
        legend=dict(orientation="h", yanchor="top", y=-0.12, xanchor="center", x=0.5),
        margin=dict(l=130),
    )
    return finalize(fig, "Gantt / Timeline — Product Launch Plan", subtitle="Horizontal bars with date `base` + ms durations (px.timeline-style) · progress overlay · today marker", height=500)


def build_bullet():
    d = data.bullet_data()
    kpis = d["kpis"]
    band_colors = ["#dee2e6", "#ced4da", "#adb5bd"]
    measure, target = "#343a40", "#e8590c"
    fig = make_subplots(rows=len(kpis), cols=1, vertical_spacing=0.06)
    for row, kpi in enumerate(kpis, start=1):
        lows = [0] + kpi["ranges"][:-1]
        for b, (lo, hi) in enumerate(zip(lows, kpi["ranges"])):
            fig.add_trace(go.Bar(
                y=[kpi["name"]], x=[hi - lo], base=[lo], orientation="h", width=0.8,
                marker=dict(color=band_colors[b]), name=["poor", "fair", "good"][b], legendgroup=f"band{b}",
                showlegend=row == 1, hovertemplate=f"{['poor', 'fair', 'good'][b]}: {lo:g}–{hi:g}{kpi['unit']}<extra></extra>",
            ), row=row, col=1)
        on_track = kpi["actual"] >= kpi["target"]
        fig.add_trace(go.Bar(
            y=[kpi["name"]], x=[kpi["actual"]], orientation="h", width=0.3,
            marker=dict(color=measure if on_track else "#c92a2a"), name="actual", legendgroup="actual", showlegend=row == 1,
            hovertemplate=f"actual: {kpi['actual']:g}{kpi['unit']} ({'on' if on_track else 'off'} target)<extra></extra>",
        ), row=row, col=1)
        fig.add_trace(go.Scatter(
            y=[kpi["name"]], x=[kpi["target"]], mode="markers",
            marker=dict(symbol="line-ns", size=26, line=dict(width=3.5, color=target)),
            name="target", legendgroup="target", showlegend=row == 1,
            hovertemplate=f"target: {kpi['target']:g}{kpi['unit']}<extra></extra>",
        ), row=row, col=1)
        fig.update_xaxes(range=[0, kpi["ranges"][-1]], showgrid=False, ticksuffix="%" if kpi["unit"] == "%" else "", row=row, col=1)
        fig.update_yaxes(showgrid=False, row=row, col=1)
    fig.update_layout(
        barmode="overlay", bargap=0,
        legend=dict(orientation="h", yanchor="top", y=-0.08, xanchor="center", x=0.5),
        margin=dict(l=110),
    )
    return finalize(fig, "Bullet Chart — Quarterly KPI Scorecard", subtitle="Layered range bands + measure bar + target tick per row (figure_factory.create_bullet-style) · red when off target", height=520)


CHARTS = [
    dict(id="indicator", title="Indicator / Gauge", category=CATEGORY, trace_type="indicator",
         build=build_indicator,
         description="Violet number + delta + angular gauge KPI card with tri-color risk bands and a magenta threshold line."),
    dict(id="sankey", title="Sankey", category=CATEGORY, trace_type="sankey", build=build_sankey,
         description="Rainbow flow diagram from five synthetic energy sources through the grid to three consumer sectors."),
    dict(id="table", title="Table", category=CATEGORY, trace_type="table", build=build_table,
         description="Styled data table of a sample employee directory with a multicolor header gradient and per-row rating tints."),
    dict(id="gantt", title="Gantt / Timeline", category=CATEGORY, trace_type="bar", build=build_gantt,
         description="Variant · Project timeline of horizontal date-based bars grouped by phase, with progress overlays and a 'today' marker."),
    dict(id="bullet", title="Bullet Chart", category=CATEGORY, trace_type="bar", build=build_bullet,
         description="Variant · A KPI scorecard where each row shows qualitative range bands, an actual-value bar and a target tick."),
]
