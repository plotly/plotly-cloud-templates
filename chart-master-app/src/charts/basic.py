"""Basic cartesian trace types: bar, scatter, scattergl, pie, histogram — plus
the line, stacked-area and continuous-error-band variants of scatter."""

import numpy as np
import plotly.graph_objects as go

from src import data
from src.theme import finalize, hex_to_rgba, palette, scale

CATEGORY = "Basic Cartesian"


def build_bar():
    d = data.bar_data()
    colors = palette("sunset")
    fig = go.Figure()
    for i, product in enumerate(d["products"]):
        values = d["values"][product]
        fig.add_trace(
            go.Bar(
                x=d["regions"],
                y=values,
                name=product,
                orientation="v",
                marker=dict(
                    color=colors[i],
                    line=dict(color="white", width=1.5),
                    pattern=dict(shape=["", "/", "x"][i % 3], fillmode="overlay", fgcolor="white", size=7, solidity=0.18),
                    cornerradius=8,
                    opacity=0.92,
                ),
                text=[f"${v}k" for v in values],
                textposition="outside",
                textfont=dict(size=11, color="#495057"),
                error_y=dict(type="data", array=[v * 0.06 for v in values], color="rgba(0,0,0,0.35)", thickness=1.2),
                hovertemplate="<b>%{x}</b><br>" + product + ": $%{y}k<extra></extra>",
                offsetgroup=product,
            )
        )
    best_region = d["regions"][int(np.argmax(d["values"]["Software"]))]
    fig.add_annotation(
        x=best_region, y=max(d["values"]["Software"]) * 1.06, text="🔥 top performer", showarrow=True,
        arrowhead=2, ax=0, ay=-35, yshift=18, font=dict(size=11, color="#e8590c"),
    )
    fig.update_layout(
        barmode="group",
        bargap=0.25,
        bargroupgap=0.1,
        xaxis_title="Region",
        yaxis_title="Revenue ($k, ±6% error)",
        legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="right", x=1),
        colorway=colors,
    )
    return finalize(
        fig, "Bar — Quarterly Revenue by Region & Product Line",
        subtitle="Grouped bars · patterned fills · outside labels · 6% synthetic error bars · callout annotation",
    )


def build_scatter():
    d = data.scatter_data()
    colors = palette("aurora")
    symbols = ["circle", "diamond", "star"]
    fig = go.Figure()
    for i, (name, s) in enumerate(d.items()):
        fig.add_trace(
            go.Scatter(
                x=s["x"],
                y=s["y"],
                mode="markers",
                name=name,
                marker=dict(
                    size=s["size"] * 7,
                    color=colors[i],
                    opacity=0.78,
                    line=dict(width=1.5, color="white"),
                    symbol=symbols[i % 3],
                    sizemode="diameter",
                ),
                text=[f"petal length {p:.2f} cm" for p in s["size"]],
                hovertemplate="Sepal length: %{x:.2f} cm<br>Sepal width: %{y:.2f} cm<br>%{text}<extra></extra>",
            )
        )
        slope, intercept = np.polyfit(s["x"], s["y"], 1)
        xs = np.array([s["x"].min(), s["x"].max()])
        fig.add_trace(
            go.Scatter(
                x=xs, y=slope * xs + intercept, mode="lines",
                line=dict(color=colors[i], width=2, dash="dot"),
                showlegend=False, hoverinfo="skip", opacity=0.6,
            )
        )
    fig.update_layout(
        xaxis_title="Sepal length (cm)",
        yaxis_title="Sepal width (cm)",
        legend_title="Species",
        colorway=colors,
    )
    return finalize(
        fig, "Scatter — Synthetic Flower Measurements", subtitle="Bubble size = petal length · per-species symbols · dotted linear-fit trend lines",
    )


def build_scattergl():
    d = data.scattergl_data()
    fig = go.Figure(
        go.Scattergl(
            x=d["x"],
            y=d["y"],
            mode="markers",
            marker=dict(
                size=5,
                color=d["density"],
                colorscale=scale("scattergl"),
                showscale=True,
                colorbar=dict(title="Radius", thickness=14, outlinewidth=0),
                opacity=0.7,
                line=dict(width=0),
                cmin=float(np.percentile(d["density"], 2)),
                cmax=float(np.percentile(d["density"], 98)),
            ),
            hovertemplate="x: %{x:.1f}<br>y: %{y:.1f}<extra></extra>",
        )
    )
    fig.update_layout(
        xaxis_title="x", yaxis_title="y",
        plot_bgcolor="rgba(10,10,30,0.03)",
    )
    fig.update_layout(showlegend=False)
    return finalize(
        fig, "Scattergl — 6,000-point WebGL Spiral Point Cloud",
        subtitle=f"GPU-accelerated rendering · '{scale('scattergl')}' colorscale mapped to radius",
        height=520,
    )


def build_pie():
    d = data.pie_data()
    colors = palette("citrus") + palette("tropical")
    fig = go.Figure(
        go.Pie(
            labels=d["labels"],
            values=d["values"],
            hole=0.45,
            pull=[0.08 if v == max(d["values"]) else 0.01 for v in d["values"]],
            rotation=25,
            direction="clockwise",
            sort=False,
            marker=dict(colors=colors, line=dict(color="white", width=3)),
            textinfo="label+percent",
            textposition="outside",
            textfont=dict(size=12),
            insidetextorientation="radial",
            hovertemplate="<b>%{label}</b><br>%{percent} of visits<extra></extra>",
        )
    )
    fig.update_layout(
        annotations=[dict(text="Browser<br><b>Share</b>", x=0.5, y=0.5, font_size=17, showarrow=False)],
        colorway=colors,
    )
    return finalize(fig, "Pie — Global Browser Market Share", subtitle="Donut · pulled leading slice · radial outside labels")


def build_histogram():
    d = data.histogram_data()
    c1, c2 = palette("duo_pinkteal")
    fig = go.Figure()
    fig.add_trace(
        go.Histogram(
            x=d["female_cm"], name="Female",
            marker=dict(color=c1, line=dict(color="white", width=0.5)),
            opacity=0.75, xbins=dict(start=140, end=200, size=2),
            histnorm="probability density",
        )
    )
    fig.add_trace(
        go.Histogram(
            x=d["male_cm"], name="Male",
            marker=dict(color=c2, line=dict(color="white", width=0.5)),
            opacity=0.75, xbins=dict(start=140, end=200, size=2),
            histnorm="probability density",
        )
    )
    for arr, c, label in [(d["female_cm"], c1, "Female mean"), (d["male_cm"], c2, "Male mean")]:
        fig.add_vline(
            x=float(np.mean(arr)), line=dict(color=c, width=2, dash="dash"),
            annotation=dict(text=label, font=dict(color=c, size=11)),
        )
    fig.update_layout(
        barmode="overlay", bargap=0.02,
        xaxis_title="Height (cm)", yaxis_title="Probability density",
        colorway=[c1, c2],
    )
    return finalize(fig, "Histogram — Simulated Adult Height Distribution", subtitle="Overlaid densities · dashed mean-line annotations per group")


def build_line():
    d = data.line_data()
    cp = palette("cyberpunk")
    colors = [cp[0], cp[1], cp[4], cp[3]]
    dashes = ["solid", "solid", "dot", "dash"]
    fig = go.Figure()
    for i, (name, values) in enumerate(d["series"].items()):
        fig.add_trace(
            go.Scatter(
                x=d["months"], y=values, name=name,
                mode="lines+markers",
                line=dict(color=colors[i], width=2.6, shape="spline", smoothing=0.6, dash=dashes[i]),
                marker=dict(size=5, color=colors[i], line=dict(width=1, color="white")),
                hovertemplate="<b>" + name + "</b><br>%{x|%b %Y}: %{y:.1f}k MAU<extra></extra>",
            )
        )
    fig.add_vline(x=d["months"][d["launch_idx"]], line=dict(color="rgba(100,100,100,0.5)", dash="dash", width=1))
    fig.add_annotation(x=d["months"][d["launch_idx"]], y=1, yref="paper", text="v2 launch", showarrow=False, yanchor="bottom", font=dict(size=11))
    fig.update_layout(
        hovermode="x unified",
        xaxis=dict(title="Month", rangeslider=dict(visible=True, thickness=0.08)),
        yaxis_title="Monthly active users (k)",
        legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="right", x=1),
        colorway=colors,
    )
    return finalize(fig, "Line — Monthly Active Users per App", subtitle="Spline lines · mixed dash styles · unified hover · range slider · launch marker")


def build_area():
    d = data.area_data()
    colors = ["#495057", "#adb5bd", "#9c36b5", "#1c7ed6", "#20c997", "#fab005"]
    fig = go.Figure()
    for i, (source, share) in enumerate(d["shares"].items()):
        fig.add_trace(
            go.Scatter(
                x=d["years"], y=share, name=source,
                mode="lines", stackgroup="mix", groupnorm="percent",
                line=dict(width=0.6, color=colors[i], shape="spline"),
                fillcolor=hex_to_rgba(colors[i], 0.78),
                hovertemplate="<b>" + source + "</b> %{x}: %{y:.1f}%<extra></extra>",
            )
        )
    fig.add_vrect(x0=d["forecast_from"], x1=d["years"][-1], fillcolor="rgba(255,255,255,0.25)", line_width=0,
                  annotation_text="forecast", annotation_position="top left")
    fig.update_layout(
        hovermode="x unified",
        xaxis_title="Year", yaxis=dict(title="Share of electricity generation", ticksuffix="%", range=[0, 100]),
        legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="center", x=0.5, traceorder="reversed"),
    )
    return finalize(fig, "Stacked Area — Synthetic Electricity Generation Mix", subtitle="100%-normalized stack groups · translucent fills · shaded forecast region")


def build_error_band():
    d = data.error_band_data()
    colors = palette("tropical")
    fig = go.Figure()
    for i, (lr, run) in enumerate(d["runs"].items()):
        upper, lower = run["mean"] + run["std"], run["mean"] - run["std"]
        fig.add_trace(
            go.Scatter(
                x=list(d["epochs"]) + list(d["epochs"][::-1]),
                y=list(upper) + list(lower[::-1]),
                fill="toself", fillcolor=hex_to_rgba(colors[i * 2], 0.2),
                line=dict(width=0), hoverinfo="skip", showlegend=False, legendgroup=lr,
            )
        )
        fig.add_trace(
            go.Scatter(
                x=d["epochs"], y=run["mean"], name=lr, legendgroup=lr,
                mode="lines", line=dict(color=colors[i * 2], width=2.5),
                customdata=run["std"],
                hovertemplate="<b>" + lr + "</b> · epoch %{x}<br>loss %{y:.3f} ± %{customdata:.3f}<extra></extra>",
            )
        )
    best = min(d["runs"], key=lambda k: d["runs"][k]["mean"][-1])
    fig.add_annotation(x=d["epochs"][-1], y=np.log10(d["runs"][best]["mean"][-1]), text=f"best: {best}", showarrow=True, arrowhead=2, ax=-30, ay=45)
    fig.update_layout(
        xaxis_title="Epoch", yaxis=dict(title="Validation loss (log)", type="log"),
        legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="center", x=0.5),
    )
    return finalize(fig, "Continuous Error Band — Training Loss over 8 Seeds", subtitle="Mean line ± 1σ band built from a closed `fill='toself'` polygon · log y-axis")


CHARTS = [
    dict(id="bar", title="Bar Chart", category=CATEGORY, trace_type="bar", build=build_bar,
         description="Patterned, grouped bars comparing revenue across regions and product lines, with error bars and a callout annotation on the top performer."),
    dict(id="scatter", title="Scatter Chart", category=CATEGORY, trace_type="scatter", build=build_scatter,
         description="Bubble scatter of synthetic flower measurements across three species, each with its own marker symbol and a dotted linear trend line."),
    dict(id="scattergl", title="WebGL Scatter", category=CATEGORY, trace_type="scattergl", build=build_scattergl,
         description="GPU-accelerated scatter rendering a 6,000-point spiral point cloud, colored by radial distance with a clipped colorbar."),
    dict(id="pie", title="Pie / Donut Chart", category=CATEGORY, trace_type="pie", build=build_pie,
         description="Donut chart of global browser market share with a pulled leading slice and radially-oriented outside labels."),
    dict(id="histogram", title="Histogram", category=CATEGORY, trace_type="histogram", build=build_histogram,
         description="Overlaid probability-density histograms of simulated adult heights by gender, with dashed mean-line markers."),
    dict(id="line", title="Line Chart", category=CATEGORY, trace_type="scatter", build=build_line,
         description="Variant · Multi-series spline line chart of monthly active users with unified hover, a range slider and a launch marker."),
    dict(id="area", title="Stacked Area Chart", category=CATEGORY, trace_type="scatter", build=build_area,
         description="Variant · 100%-normalized stacked area chart of an electricity generation mix, with a shaded forecast region."),
    dict(id="error_band", title="Continuous Error Band", category=CATEGORY, trace_type="scatter", build=build_error_band,
         description="Variant · Mean training-loss curves across seeds with ±1σ shaded bands on a log axis."),
]
