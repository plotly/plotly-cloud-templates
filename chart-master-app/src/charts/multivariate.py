"""Multivariate exploratory trace types: parcats, parcoords."""

import plotly.graph_objects as go

from src import data
from src.theme import finalize, scale

CATEGORY = "Multivariate"


def build_parcats():
    d = data.parcats_data()
    color_map = {"Low": 0, "Medium": 1, "High": 2}
    colors = [color_map[s] for s in d["satisfaction"]]
    fig = go.Figure(
        go.Parcats(
            dimensions=[
                dict(label="Department", values=d["dept"]),
                dict(label="Plan", values=d["plan"], categoryarray=["Free", "Pro", "Enterprise"]),
                dict(label="Satisfaction", values=d["satisfaction"], categoryarray=["Low", "Medium", "High"]),
            ],
            line=dict(
                color=colors,
                colorscale=[[0, "#f72585"], [0.5, "#ffd166"], [1, "#00f5d4"]],
                shape="hspline",
                hovertemplate="%{count} customers<extra></extra>",
            ),
            arrangement="freeform",
            bundlecolors=True,
            hoveron="color",
            labelfont=dict(size=13, color="#343a40"),
            tickfont=dict(size=11, color="#495057"),
            counts=1,
        )
    )
    fig.update_layout(margin=dict(t=110))
    return finalize(fig, "Parallel Categories — Customer Satisfaction by Department & Plan", subtitle="Magenta→amber→teal ribbon coloring by satisfaction level · bundled flows", height=520)


def build_parcoords():
    d = data.parcoords_data()
    fig = go.Figure(
        go.Parcoords(
            dimensions=[
                dict(label="MPG", values=d["mpg"], range=[d["mpg"].min(), d["mpg"].max()],
                     tickformat=".0f"),
                dict(label="Horsepower", values=d["horsepower"], tickformat=".0f"),
                dict(label="Weight (lb)", values=d["weight"], tickformat=",.0f"),
                dict(label="Price ($)", values=d["price"], tickformat="$,.0f"),
                dict(
                    label="0-60 (s)", values=d["accel_0_60"],
                    constraintrange=[d["accel_0_60"].min(), d["accel_0_60"].mean()],
                    tickformat=".1f",
                ),
            ],
            line=dict(
                color=d["price"],
                colorscale=scale("parcoords"),
                showscale=True,
                colorbar=dict(title="Price ($)", thickness=14, outlinewidth=0),
                cmin=float(d["price"].min()),
                cmax=float(d["price"].max()),
            ),
            labelangle=-18,
            labelside="bottom",
            unselected=dict(line=dict(color="rgba(148,163,184,0.15)")),
        )
    )
    fig.update_layout(margin=dict(t=120))
    return finalize(fig, "Parallel Coordinates — Synthetic Vehicle Specs", subtitle=f"'{scale('parcoords')}' colorscale by price · active brush constraint on 0-60 time", height=520)


CHARTS = [
    dict(id="parcats", title="Parallel Categories", category=CATEGORY, trace_type="parcats", build=build_parcats,
         description="Bundled ribbon diagram linking department, plan tier and satisfaction level for 400 synthetic users, colored magenta-to-teal."),
    dict(id="parcoords", title="Parallel Coordinates", category=CATEGORY, trace_type="parcoords",
         build=build_parcoords,
         description="Five-axis parallel coordinates of synthetic vehicle specs in a Tealrose colorscale with an active range constraint."),
]
