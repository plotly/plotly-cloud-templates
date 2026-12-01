"""Polar & alternative coordinate-system trace types: barpolar, scatterpolar,
scatterpolargl, scatterternary, scattersmith — plus polar-line and
ternary-line variants."""

import plotly.graph_objects as go

from src import data
from src.theme import finalize, palette, scale

CATEGORY = "Polar & Alternative Coordinates"


def build_barpolar():
    d = data.barpolar_data()
    colors = palette("citrus")
    fig = go.Figure()
    for i, (name, key) in enumerate([("Calm (0-10kt)", "calm"), ("Breezy (10-20kt)", "breezy"), ("Strong (20kt+)", "strong")]):
        fig.add_trace(
            go.Barpolar(
                r=d[key],
                theta=d["directions"],
                name=name,
                marker=dict(color=colors[i], line=dict(color="white", width=1.5)),
                opacity=0.88,
                hovertemplate=f"{name}<br>" + "%{theta}: %{r:.1f} obs<extra></extra>",
            )
        )
    fig.update_layout(
        polar=dict(
            radialaxis=dict(ticksuffix=" obs", angle=45, showgrid=True, gridcolor="rgba(148,163,184,0.3)"),
            angularaxis=dict(direction="clockwise", period=8, tickfont=dict(size=11)),
            bgcolor="rgba(0,0,0,0)",
            hole=0.05,
        ),
        barmode="stack",
        legend=dict(orientation="h", y=-0.1),
        colorway=colors,
    )
    return finalize(fig, "Bar Polar — Synthetic Wind Rose by Direction & Speed Bucket", subtitle="Stacked polar bars, clockwise from North, citrus-toned by wind-speed bucket")


def build_scatterpolar():
    d = data.scatterpolar_data()
    colors = palette("candy")
    symbols = ["circle", "diamond"]
    fig = go.Figure()
    for i, (name, key) in enumerate([("Product A", "product_a"), ("Product B", "product_b")]):
        fig.add_trace(
            go.Scatterpolar(
                r=d[key] + [d[key][0]],
                theta=d["categories"] + [d["categories"][0]],
                fill="toself",
                name=name,
                line=dict(color=colors[i], shape="spline", width=2.5, dash="solid" if i == 0 else "dash"),
                marker=dict(size=8, color=colors[i], symbol=symbols[i], line=dict(width=1, color="white")),
                opacity=0.72,
                hovertemplate="%{theta}: %{r}/10<extra></extra>",
            )
        )
    fig.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 10], showline=False, gridcolor="rgba(148,163,184,0.3)"),
                    angularaxis=dict(tickfont=dict(size=11))),
        colorway=colors,
    )
    return finalize(fig, "Scatter Polar — Product Feature Rating Radar", subtitle="Spline-smoothed radar with alternating dash styles and marker symbols")


def build_scatterpolargl():
    d = data.scatterpolargl_data()
    fig = go.Figure(
        go.Scatterpolargl(
            r=d["r"],
            theta=d["theta"],
            mode="markers",
            marker=dict(
                size=4,
                color=d["r"],
                colorscale=scale("scatterpolargl"),
                showscale=True,
                colorbar=dict(title="Gain (dB)", thickness=14, outlinewidth=0),
                opacity=0.65,
                line=dict(width=0),
            ),
        )
    )
    fig.update_layout(
        polar=dict(
            radialaxis=dict(showticklabels=True, gridcolor="rgba(148,163,184,0.25)"),
            angularaxis=dict(direction="counterclockwise", gridcolor="rgba(148,163,184,0.25)"),
            bgcolor="rgba(10,10,30,0.03)",
        )
    )
    fig.update_layout(showlegend=False)
    return finalize(fig, "Scatter Polar GL — 3,000-point Antenna Radiation Pattern", subtitle=f"WebGL rendering · '{scale('scatterpolargl')}' colorscale mapped to gain", height=520)


def build_scatterternary():
    d = data.scatterternary_data()
    colors = palette("tropical")
    color_map = {"Sandy": colors[0], "Loamy": colors[1], "Clay-rich": colors[2]}
    symbol_map = {"Sandy": "circle", "Loamy": "square", "Clay-rich": "diamond"}
    fig = go.Figure()
    for texture in ["Sandy", "Loamy", "Clay-rich"]:
        mask = d["texture"] == texture
        fig.add_trace(
            go.Scatterternary(
                a=d["sand"][mask], b=d["silt"][mask], c=d["clay"][mask],
                mode="markers",
                name=texture,
                marker=dict(size=9, color=color_map[texture], symbol=symbol_map[texture],
                            line=dict(width=1.2, color="white"), opacity=0.85),
                hovertemplate="Sand %{a:.0f}%<br>Silt %{b:.0f}%<br>Clay %{c:.0f}%<extra></extra>",
            )
        )
    fig.update_layout(
        ternary=dict(
            aaxis=dict(title="Sand %", min=0, gridcolor="rgba(148,163,184,0.3)"),
            baxis=dict(title="Silt %", min=0, gridcolor="rgba(148,163,184,0.3)"),
            caxis=dict(title="Clay %", min=0, gridcolor="rgba(148,163,184,0.3)"),
            sum=100, bgcolor="rgba(0,0,0,0)",
        ),
        colorway=colors,
        margin=dict(t=110),
    )
    return finalize(fig, "Scatter Ternary — Synthetic Soil Composition Samples", subtitle="Tropical palette with per-texture marker symbols across the sand/silt/clay simplex")


def build_scattersmith():
    d = data.scattersmith_data()
    accent = palette("mono_violet")[2]
    fig = go.Figure(
        go.Scattersmith(
            real=d["real"], imag=d["imag"],
            mode="markers+lines",
            marker=dict(size=8, color=d["freq"], colorscale=scale("scattersmith"), showscale=True,
                        colorbar=dict(title="GHz", thickness=14, outlinewidth=0), symbol="circle",
                        line=dict(width=1, color="white")),
            line=dict(color=accent, width=1.5, dash="dot"),
            hovertemplate="Re: %{real:.2f}<br>Im: %{imag:.2f}<extra></extra>",
        )
    )
    fig.update_layout(showlegend=False)
    return finalize(fig, "Scatter Smith — Synthetic RF Impedance Sweep", subtitle=f"'{scale('scattersmith')}' colorscale mapped to sweep frequency")


def build_line_polar():
    d = data.line_polar_data()
    colors = palette("ocean")[:2] + ["#e8590c", "#f7b32b"]
    fig = go.Figure()
    for i, (city, temps) in enumerate(d["temps"].items()):
        fig.add_trace(
            go.Scatterpolar(
                r=list(temps) + [temps[0]], theta=d["months"] + [d["months"][0]],
                name=city, mode="lines+markers",
                line=dict(color=colors[i], width=2.4),
                marker=dict(size=6, color=colors[i], line=dict(width=1, color="white")),
                hovertemplate="<b>" + city + "</b> %{theta}: %{r:.1f} °C<extra></extra>",
            )
        )
    fig.update_layout(
        polar=dict(
            radialaxis=dict(range=[-15, 35], ticksuffix=" °C", angle=90, tickangle=90, gridcolor="rgba(148,163,184,0.3)"),
            angularaxis=dict(direction="clockwise", rotation=90, gridcolor="rgba(148,163,184,0.3)"),
            hole=0.08,
        ),
        legend=dict(orientation="h", yanchor="bottom", y=-0.15, xanchor="center", x=0.5),
        margin=dict(t=110),
    )
    return finalize(fig, "Polar Line — Monthly Mean Temperature by City", subtitle="Unfilled closed scatterpolar loops on a clockwise calendar · negative radial range · Sydney's seasons are flipped", height=520)


def build_line_ternary():
    d = data.line_ternary_data()
    cosmic = palette("cosmic")
    colors = [cosmic[0], cosmic[2], cosmic[4], cosmic[1]]
    fig = go.Figure()
    for i, (batch, comp) in enumerate(d["paths"].items()):
        fig.add_trace(
            go.Scatterternary(
                a=comp[:, 0], b=comp[:, 1], c=comp[:, 2], name=batch,
                mode="lines+markers",
                line=dict(color=colors[i], width=2.2, shape="spline"),
                marker=dict(size=[11] + [4] * (len(comp) - 1), color=colors[i], symbol=["star"] + ["circle"] * (len(comp) - 1),
                            line=dict(width=0.8, color="white")),
                customdata=d["t"],
                hovertemplate="<b>" + batch + "</b> · t=%{customdata:.1f} h<br>A %{a:.1f}% · B %{b:.1f}% · C %{c:.1f}%<extra></extra>",
            )
        )
    a, b, c = d["eq"]
    fig.add_trace(go.Scatterternary(
        a=[a], b=[b], c=[c], mode="markers+text", text=["equilibrium"], textposition="bottom center",
        marker=dict(size=14, symbol="x", color="#212529"), name="Equilibrium", showlegend=False,
    ))
    fig.update_layout(
        ternary=dict(
            aaxis=dict(title="Component A %", min=0, gridcolor="rgba(148,163,184,0.3)"),
            baxis=dict(title="Component B %", min=0, gridcolor="rgba(148,163,184,0.3)"),
            caxis=dict(title="Component C %", min=0, gridcolor="rgba(148,163,184,0.3)"),
            sum=100, bgcolor="rgba(0,0,0,0)",
        ),
        legend=dict(orientation="h", yanchor="top", y=-0.12, xanchor="center", x=0.5),
        margin=dict(t=120),
    )
    return finalize(fig, "Ternary Line — Mixture Composition Converging to Equilibrium", subtitle="Spline scatterternary paths from four starting batches (★) converging on one equilibrium point", height=520)


CHARTS = [
    dict(id="barpolar", title="Bar Polar", category=CATEGORY, trace_type="barpolar", build=build_barpolar,
         description="Citrus-toned stacked polar bars forming a synthetic wind rose across eight compass directions."),
    dict(id="scatterpolar", title="Scatter Polar", category=CATEGORY, trace_type="scatterpolar",
         build=build_scatterpolar,
         description="Candy-colored radar/spider chart comparing two products across six rated features."),
    dict(id="scatterpolargl", title="Scatter Polar GL", category=CATEGORY, trace_type="scatterpolargl",
         build=build_scatterpolargl,
         description="WebGL polar scatter simulating a 3-lobed antenna radiation pattern across 3,000 points."),
    dict(id="scatterternary", title="Scatter Ternary", category=CATEGORY, trace_type="scatterternary",
         build=build_scatterternary,
         description="Tropical-toned ternary diagram of synthetic soil sand/silt/clay composition samples."),
    dict(id="scattersmith", title="Scatter Smith", category=CATEGORY, trace_type="scattersmith",
         build=build_scattersmith,
         description="Smith-chart sweep of synthetic RF impedance measurements, colored by frequency."),
    dict(id="line_polar", title="Polar Line Chart", category=CATEGORY, trace_type="scatterpolar", build=build_line_polar,
         description="Variant · Unfilled polar line loops of monthly temperature per city on a clockwise calendar axis."),
    dict(id="line_ternary", title="Ternary Line Chart", category=CATEGORY, trace_type="scatterternary", build=build_line_ternary,
         description="Variant · Composition paths of four mixture batches converging to equilibrium in a ternary simplex."),
]
