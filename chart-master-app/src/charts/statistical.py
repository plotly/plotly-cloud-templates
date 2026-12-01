"""Statistical trace types: box, violin, histogram2d, histogram2dcontour, splom —
plus strip, ECDF, distplot and 2D-density-with-marginals variants."""

import numpy as np
import plotly.graph_objects as go

from src import data
from src.theme import finalize, hex_to_rgba, palette, scale

CATEGORY = "Statistical"


def build_box():
    d = data.box_data()
    colors = palette("cyberpunk")
    fig = go.Figure()
    for i, (name, values) in enumerate(d.items()):
        fig.add_trace(
            go.Box(
                y=values,
                name=name,
                boxmean="sd",
                boxpoints="all",
                jitter=0.4,
                pointpos=-1.8,
                notched=True,
                marker=dict(color=colors[i], outliercolor="#ff073a", size=5, symbol="circle-open"),
                line=dict(color=colors[i], width=2),
                fillcolor=colors[i],
                opacity=0.55,
                whiskerwidth=0.7,
                width=0.55,
            )
        )
    fig.update_layout(
        yaxis_title="Score (0-100)",
        boxmode="group",
        boxgap=0.3,
        showlegend=False,
        colorway=colors,
    )
    return finalize(
        fig, "Box Plot — Exam Scores by Class Section",
        subtitle="Notched · mean±SD diamond · every score jittered to the left of its box",
    )


def build_violin():
    d = data.violin_data()
    colors = palette("forest")
    fig = go.Figure()
    for i, (name, values) in enumerate(d.items()):
        fig.add_trace(
            go.Violin(
                y=values,
                name=name,
                box=dict(visible=True, width=0.12, fillcolor="white", line=dict(color="#343a40", width=1.2)),
                meanline=dict(visible=True, color="#e8590c", width=2),
                points="all",
                pointpos=0,
                jitter=0.45,
                marker=dict(size=3, color=colors[i], opacity=0.5, symbol="circle"),
                line=dict(color=colors[i], width=2),
                fillcolor=hex_to_rgba(colors[i], 0.35),
                width=0.8,
                side="both",
                bandwidth=3,
                scalemode="width",
                spanmode="soft",
            )
        )
    fig.update_layout(yaxis_title="Commute time (minutes)", violinmode="overlay", showlegend=False, colorway=colors)
    return finalize(fig, "Violin Plot — Commute Times by Department", subtitle="Soft-span KDE · embedded box + mean line · all sample points jittered")


def build_histogram2d():
    d = data.histogram2d_data()
    fig = go.Figure(
        go.Histogram2d(
            x=d["temp_c"],
            y=d["sales"],
            colorscale=scale("histogram2d"),
            nbinsx=35,
            nbinsy=35,
            zsmooth="best",
            colorbar=dict(title="Count", thickness=14, outlinewidth=0),
            hovertemplate="Temp: %{x:.1f}°C<br>Sales: %{y:.0f}<br>Count: %{z}<extra></extra>",
        )
    )
    fig.update_layout(xaxis_title="Temperature (°C)", yaxis_title="Ice-cream sales (units)")
    return finalize(fig, "2D Histogram — Temperature vs. Ice-Cream Sales", subtitle=f"Smoothed density · '{scale('histogram2d')}' colorscale")


def build_histogram2dcontour():
    d = data.histogram2dcontour_data()
    fig = go.Figure(
        go.Histogram2dContour(
            x=d["humidity"],
            y=d["rainfall"],
            colorscale=scale("histogram2dcontour"),
            contours=dict(showlabels=True, labelfont=dict(size=10, color="white"), coloring="fill"),
            line=dict(width=1, smoothing=1.3),
            ncontours=20,
            colorbar=dict(title="Density", thickness=14, outlinewidth=0),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=d["humidity"][:250],
            y=d["rainfall"][:250],
            mode="markers",
            marker=dict(size=3, color="white", opacity=0.4, symbol="circle"),
            showlegend=False,
            hoverinfo="skip",
        )
    )
    fig.update_layout(xaxis_title="Humidity (%)", yaxis_title="Rainfall (mm)")
    return finalize(fig, "2D Histogram Contour — Humidity vs. Rainfall Density", subtitle=f"'{scale('histogram2dcontour')}' colorscale · raw points dusted on top")


def build_splom():
    d = data.splom_data()
    dims = [
        dict(label="MPG", values=d["mpg"]),
        dict(label="Horsepower", values=d["horsepower"]),
        dict(label="Weight (lb)", values=d["weight_lb"]),
        dict(label="0-60 (s)", values=d["accel_0_60"]),
    ]
    colors = ["#7048e8", "#f08c00", "#0ca678"]
    color_map = {"USA": colors[0], "Japan": colors[1], "EU": colors[2]}
    symbol_map = {"USA": "circle", "Japan": "diamond", "EU": "square"}
    fig = go.Figure()
    for origin in ["USA", "Japan", "EU"]:
        mask = d["origin"] == origin
        fig.add_trace(
            go.Splom(
                dimensions=[dict(label=dd["label"], values=np.asarray(dd["values"])[mask]) for dd in dims],
                diagonal=dict(visible=False),
                showupperhalf=False,
                name=origin,
                marker=dict(
                    color=color_map[origin], size=6, opacity=0.75, symbol=symbol_map[origin],
                    line=dict(width=0.75, color="white"),
                ),
            )
        )
    fig.update_layout(height=620, legend_title="Origin", colorway=colors)
    return finalize(fig, "Scatter Plot Matrix — Synthetic Vehicle Specs by Origin", subtitle="Per-origin color + marker symbol across four correlated specs", height=620)


def build_strip():
    d = data.strip_data()
    colors = palette("aurora")
    fig = go.Figure()
    for i, (server, latency) in enumerate(d["latency"].items()):
        fig.add_trace(
            go.Box(
                y=latency, name=server,
                boxpoints="all", jitter=0.55, pointpos=0,
                fillcolor="rgba(0,0,0,0)", line=dict(color="rgba(0,0,0,0)"),
                marker=dict(color=colors[i], size=6, opacity=0.75, line=dict(width=0.6, color="white")),
                hoveron="points",
                hovertemplate="<b>%{x}</b><br>%{y:.0f} ms<extra></extra>",
            )
        )
    fig.add_hline(y=d["slo"], line=dict(color="#e03131", dash="dash", width=1.5),
                  annotation_text=f"SLO {d['slo']} ms", annotation_position="top right")
    fig.update_layout(showlegend=False, xaxis_title="Region", yaxis_title="Request latency (ms)")
    return finalize(fig, "Strip — Request Latency by Region", subtitle="Box traces with invisible boxes and jittered points (px.strip-style) · SLO threshold line")


def build_ecdf():
    d = data.ecdf_data()
    colors = palette("sorbet")
    fig = go.Figure()
    for i, (courier, days) in enumerate(d["days"].items()):
        x = np.sort(days)
        y = np.arange(1, len(x) + 1) / len(x)
        on_time = (days <= d["target"]).mean()
        fig.add_trace(
            go.Scatter(
                x=x, y=y, name=f"{courier} ({on_time:.0%} on time)",
                mode="lines", line=dict(color=colors[i], width=2.5, shape="hv"),
                hovertemplate="<b>" + courier + "</b><br>%{y:.0%} delivered within %{x:.1f} days<extra></extra>",
            )
        )
    fig.add_vline(x=d["target"], line=dict(color="rgba(100,100,100,0.6)", dash="dot"),
                  annotation_text=f"{d['target']:.0f}-day promise", annotation_position="bottom right")
    fig.update_layout(
        xaxis_title="Delivery time (days)", yaxis=dict(title="Cumulative share of parcels", tickformat=".0%", range=[0, 1.02]),
        legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="center", x=0.5),
    )
    return finalize(fig, "ECDF — Parcel Delivery Times by Courier", subtitle="Empirical cumulative distributions as step lines (line_shape='hv') · promise threshold")


def build_distplot():
    d = data.distplot_data()
    colors = ["#7209b7", "#f72585", "#4cc9f0"]
    fig = go.Figure()
    for i, (group, scores) in enumerate(d["groups"].items()):
        c = colors[i]
        fig.add_trace(go.Histogram(
            x=scores, name=group, legendgroup=group, histnorm="probability density",
            xbins=dict(start=20, end=105, size=3), marker=dict(color=c, line=dict(width=0.5, color="white")),
            opacity=0.45, hovertemplate="<b>" + group + "</b><br>%{x}: %{y:.3f}<extra></extra>",
        ))
        fig.add_trace(go.Scatter(
            x=d["grid"], y=d["kde"][group], legendgroup=group, showlegend=False,
            mode="lines", line=dict(color=c, width=2.5), hoverinfo="skip",
        ))
        fig.add_trace(go.Scatter(
            x=scores, y=[group] * len(scores), legendgroup=group, showlegend=False,
            mode="markers", marker=dict(symbol="line-ns-open", size=10, color=c, opacity=0.6),
            xaxis="x", yaxis="y2", hovertemplate="%{x:.1f}<extra>" + group + "</extra>",
        ))
    fig.update_layout(
        barmode="overlay",
        xaxis=dict(title="Exam score", anchor="y2"),
        yaxis=dict(title="Density", domain=[0.28, 1]),
        yaxis2=dict(domain=[0, 0.2], showticklabels=False, showgrid=False),
        legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="center", x=0.5),
    )
    return finalize(fig, "Distplot — Exam Scores by Cohort", subtitle="Histogram + Gaussian KDE curve + rug strip (figure_factory.create_distplot-style), hand-built")


def build_density_marginals():
    d = data.density_marginals_data()
    x, y = d["sleep_hours"], d["focus_score"]
    c = "#7048e8"
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="markers", name="People",
        marker=dict(size=4, color=c, opacity=0.35), hovertemplate="%{x:.1f} h sleep · focus %{y:.0f}<extra></extra>",
    ))
    fig.add_trace(go.Histogram2dContour(
        x=x, y=y, name="Density", colorscale=scale("density_marginals"), reversescale=False,
        contours=dict(coloring="lines", showlabels=False), line=dict(width=1.6), ncontours=12, showscale=False,
        hoverinfo="skip",
    ))
    fig.add_trace(go.Histogram(x=x, yaxis="y2", marker=dict(color=c, line=dict(width=0.5, color="white")), opacity=0.7, nbinsx=40, showlegend=False, hovertemplate="%{x}: %{y}<extra></extra>"))
    fig.add_trace(go.Histogram(y=y, xaxis="x2", marker=dict(color=c, line=dict(width=0.5, color="white")), opacity=0.7, nbinsy=40, showlegend=False, hovertemplate="%{y}: %{x}<extra></extra>"))
    fig.update_layout(
        showlegend=False, bargap=0.05,
        xaxis=dict(title="Sleep (hours)", domain=[0, 0.82], showgrid=False),
        yaxis=dict(title="Focus score", domain=[0, 0.8], showgrid=False),
        xaxis2=dict(domain=[0.84, 1], showticklabels=False, showgrid=False),
        yaxis2=dict(domain=[0.82, 1], showticklabels=False, showgrid=False),
    )
    return finalize(fig, "2D Density with Marginals — Sleep vs. Focus", subtitle="Scatter + histogram2dcontour lines + marginal histograms on a manual axis-domain grid", height=520)


CHARTS = [
    dict(id="box", title="Box Plot", category=CATEGORY, trace_type="box", build=build_box,
         description="Notched box plots of exam scores per class section with mean/SD diamonds and jittered suspected-outlier points."),
    dict(id="violin", title="Violin Plot", category=CATEGORY, trace_type="violin", build=build_violin,
         description="Soft-span violin plots with embedded box + mean line and every jittered sample point for commute times by department."),
    dict(id="histogram2d", title="2D Histogram", category=CATEGORY, trace_type="histogram2d", build=build_histogram2d,
         description="Smoothed binned-density heatmap of temperature versus ice-cream sales."),
    dict(id="histogram2dcontour", title="2D Histogram Contour", category=CATEGORY, trace_type="histogram2dcontour",
         build=build_histogram2dcontour,
         description="Labeled filled contours of humidity versus rainfall density, with raw sample points dusted on top."),
    dict(id="splom", title="Scatter Plot Matrix (SPLOM)", category=CATEGORY, trace_type="splom", build=build_splom,
         description="Pairwise scatter matrix of four synthetic vehicle specs, colored and symbol-coded by country of origin."),
    dict(id="strip", title="Strip Plot", category=CATEGORY, trace_type="box", build=build_strip,
         description="Variant · Jittered strip plot of request latency per region, built from box traces with hidden boxes, plus an SLO line."),
    dict(id="ecdf", title="ECDF Plot", category=CATEGORY, trace_type="scatter", build=build_ecdf,
         description="Variant · Empirical cumulative distribution step lines comparing courier delivery times against a delivery promise."),
    dict(id="distplot", title="Distplot", category=CATEGORY, trace_type="histogram", build=build_distplot,
         description="Variant · Overlaid density histograms with numpy-computed KDE curves and a rug strip, one per exam cohort."),
    dict(id="density_marginals", title="2D Density + Marginals", category=CATEGORY, trace_type="histogram2dcontour", build=build_density_marginals,
         description="Variant · Bivariate scatter with density contour lines and marginal histograms on both axes."),
]
