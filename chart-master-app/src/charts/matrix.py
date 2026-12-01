"""2D grid / matrix trace types: heatmap, contour, carpet, contourcarpet,
scattercarpet, image — plus annotated-heatmap, dendrogram, quiver and
streamline variants."""

import numpy as np
import plotly.graph_objects as go

from src import data
from src.theme import finalize, hex_to_rgba, palette, scale

CATEGORY = "2D Grid & Matrix"


def build_heatmap():
    d = data.heatmap_data()
    fig = go.Figure(
        go.Heatmap(
            z=d["corr"],
            x=d["tickers"],
            y=d["tickers"],
            colorscale=scale("heatmap"),
            zmid=0,
            zmin=-1,
            zmax=1,
            text=[[f"{v:.2f}" for v in row] for row in d["corr"]],
            texttemplate="%{text}",
            textfont=dict(size=10, color="#212529"),
            colorbar=dict(title="Corr.", thickness=14, outlinewidth=0, len=0.85),
            hovertemplate="%{y} vs %{x}: %{z:.2f}<extra></extra>",
            xgap=3,
            ygap=3,
            hoverongaps=False,
        )
    )
    fig.update_layout(
        yaxis=dict(autorange="reversed"),
        xaxis=dict(side="top", tickangle=0),
        margin=dict(t=110),
    )
    return finalize(fig, "Heatmap — Synthetic Stock Return Correlation Matrix", subtitle=f"'{scale('heatmap')}' diverging colorscale · numeric cell annotations")


def build_contour():
    d = data.contour_data()
    fig = go.Figure(
        go.Contour(
            x=d["x"],
            y=d["y"],
            z=d["z"],
            colorscale=scale("contour"),
            reversescale=False,
            contours=dict(
                coloring="heatmap",
                showlabels=True,
                labelfont=dict(size=9, color="white"),
                start=-8, end=8, size=0.8,
            ),
            line=dict(width=0.6, smoothing=1.1, color="white"),
            ncontours=24,
            colorbar=dict(title="Amplitude", thickness=14, outlinewidth=0),
            hovertemplate="x: %{x:.2f}<br>y: %{y:.2f}<br>z: %{z:.2f}<extra></extra>",
        )
    )
    fig.update_layout(xaxis_title="x", yaxis_title="y")
    return finalize(fig, "Contour — Damped Radial Wave Function", subtitle=f"'{scale('contour')}' colorscale · explicit contour banding with inline labels")


def build_carpet():
    d = data.carpet_data()
    c1, c2 = palette("duo_orangeblue")
    fig = go.Figure(
        go.Carpet(
            a=d["a"],
            b=d["b"],
            x=d["x"],
            y=d["y"],
            aaxis=dict(title="Load (normalized)", startline=True, endline=True, showgrid=True,
                       gridcolor=hex_to_rgba(c1, 0.3), linecolor=c1, minorgridcount=4, tickfont=dict(color=c1)),
            baxis=dict(title="Speed (normalized)", startline=True, endline=True, showgrid=True,
                       gridcolor=hex_to_rgba(c2, 0.3), linecolor=c2, minorgridcount=3, tickfont=dict(color=c2)),
            color=c1,
            font=dict(size=10),
        )
    )
    return finalize(fig, "Carpet — Engineering Cheater-Plot Coordinate Grid", subtitle="Non-rectangular a/b coordinate grid with minor gridlines on both axes")


def build_contourcarpet():
    carpet = data.carpet_data()
    cc = data.contourcarpet_data(carpet)
    c1, c2 = palette("duo_orangeblue")
    fig = go.Figure()
    fig.add_trace(
        go.Carpet(
            carpet="carpet", a=carpet["a"], b=carpet["b"], x=carpet["x"], y=carpet["y"],
            aaxis=dict(showgrid=True, title="Load", linecolor=c1), baxis=dict(showgrid=True, title="Speed", linecolor=c2),
        )
    )
    fig.add_trace(
        go.Contourcarpet(
            a=carpet["a"], b=carpet["b"], z=cc["z"], carpet="carpet",
            colorscale=scale("contourcarpet"),
            contours=dict(showlabels=True, labelfont=dict(size=9, color="white"), start=15, end=30, size=1.5),
            line=dict(width=0.8, smoothing=1),
            colorbar=dict(title="Efficiency", thickness=14, outlinewidth=0),
        )
    )
    return finalize(fig, "Contour Carpet — Engine Efficiency over Load/Speed Grid", subtitle=f"'{scale('contourcarpet')}' colorscale draped over the carpet a/b grid")


def build_scattercarpet():
    carpet = data.carpet_data()
    sc = data.scattercarpet_data(carpet)
    accent = palette("sorbet")[3]
    fig = go.Figure()
    fig.add_trace(
        go.Carpet(
            carpet="carpet", a=carpet["a"], b=carpet["b"], x=carpet["x"], y=carpet["y"],
            aaxis=dict(showgrid=True, title="Load"), baxis=dict(showgrid=True, title="Speed"),
        )
    )
    fig.add_trace(
        go.Scattercarpet(
            a=sc["a"], b=sc["b"], carpet="carpet",
            mode="markers+text",
            text=[f"T{i}" for i in range(len(sc["a"]))],
            textposition="top center",
            textfont=dict(size=9, color=accent),
            marker=dict(size=11, color=accent, symbol="diamond", opacity=0.9, line=dict(width=1.5, color="white")),
            hovertemplate="a=%{a:.2f} b=%{b:.2f}<extra></extra>",
        )
    )
    fig.update_layout(showlegend=False)
    return finalize(fig, "Scatter Carpet — Test Points on the Engineering Grid", subtitle="Labeled diamond markers placed by a/b carpet coordinates")


def build_image():
    img = data.image_data()
    fig = go.Figure(
        go.Image(
            z=img,
            colormodel="rgb",
            zsmooth=False,
            hovertemplate="x: %{x}<br>y: %{y}<br>rgb: %{z}<extra></extra>",
        )
    )
    fig.update_xaxes(showticklabels=False)
    fig.update_yaxes(showticklabels=False)
    fig.add_annotation(
        text="60×40 procedurally generated raster", x=0.5, y=-0.06, xref="paper", yref="paper",
        showarrow=False, font=dict(size=11, color="#868e96"),
    )
    return finalize(fig, "Image — Procedurally Generated RGB Raster", subtitle="Sinusoidal R/G channels + diagonal blue ramp with Gaussian noise")


def build_annotated_heatmap():
    d = data.annotated_heatmap_data()
    corr = d["corr"]
    n = len(d["features"])
    lower = np.where(np.tril(np.ones((n, n), dtype=bool)), np.round(corr, 2), np.nan)
    fig = go.Figure(
        go.Heatmap(
            z=lower, x=d["features"], y=d["features"],
            colorscale=scale("annotated_heatmap"), zmin=-1, zmax=1, zmid=0,
            texttemplate="%{z:.2f}", textfont=dict(size=12),
            xgap=3, ygap=3, hoverongaps=False,
            colorbar=dict(title="r", thickness=14, outlinewidth=0, tickvals=[-1, -0.5, 0, 0.5, 1]),
            hovertemplate="<b>%{y} × %{x}</b><br>Pearson r = %{z:.2f}<extra></extra>",
        )
    )
    fig.update_layout(
        xaxis=dict(showgrid=False, tickangle=-35, constrain="domain"),
        yaxis=dict(showgrid=False, autorange="reversed", scaleanchor="x", constrain="domain"),
        margin=dict(l=90),
    )
    return finalize(fig, "Annotated Heatmap — Weather Feature Correlations", subtitle=f"Lower-triangle correlation matrix · in-cell texttemplate labels · '{scale('annotated_heatmap')}' centered at 0", height=520)


def build_dendrogram():
    d = data.dendrogram_data()
    colors = palette("citrus")
    threshold = d["threshold"]
    # Each sub-tree that sits below the cut line is one cluster: its root is the
    # tallest link under the cut, and every link whose leaves fall inside the
    # root's leaf span belongs to it.
    below = sorted((s for s in d["segments"] if s["height"] < threshold), key=lambda s: -s["height"])
    roots = []
    def inside(seg, root):
        return root["span"][0] <= seg["span"][0] and seg["span"][1] <= root["span"][1]

    for seg in below:
        if not any(inside(seg, r) for r in roots):
            roots.append(seg)
    roots.sort(key=lambda r: r["span"][0])
    fig = go.Figure()
    for seg in d["segments"]:
        idx = next((i for i, r in enumerate(roots) if inside(seg, r)), None)
        if seg["height"] >= threshold or idx is None:
            color, cluster = "rgba(134,142,150,0.9)", "above cut"
        else:
            color, cluster = colors[idx % len(colors)], f"Cluster {idx + 1}"
        fig.add_trace(go.Scatter(
            x=seg["x"], y=seg["y"], mode="lines", line=dict(color=color, width=2.2),
            name=cluster, showlegend=False,
            hovertemplate=f"{cluster}<br>merge height {seg['height']:.2f}<extra></extra>",
        ))
    fig.add_hline(y=threshold, line=dict(color="#e03131", dash="dash", width=1.4),
                  annotation_text=f"cut at {threshold:.1f} → {len(roots)} clusters", annotation_position="top right")
    leaf_x = [5 + 10 * i for i in range(len(d["leaf_order"]))]
    fig.update_layout(
        xaxis=dict(tickvals=leaf_x, ticktext=[d["labels"][i] for i in d["leaf_order"]], showgrid=False, zeroline=False, title="Sample"),
        yaxis=dict(title="Average-linkage distance", zeroline=False),
    )
    return finalize(fig, "Dendrogram — Hierarchical Clustering of Expression Profiles", subtitle="Numpy average-linkage → U-shaped scatter links (figure_factory.create_dendrogram-style) · colored below the cut")


def build_quiver():
    d = data.quiver_data()
    x, y, u, v = d["x"], d["y"], d["u"], d["v"]
    mag = np.hypot(u, v)
    scale_len = 0.18 / np.percentile(mag, 90)
    ex, ey = x + u * scale_len, y + v * scale_len
    angle = np.arctan2(v, u)
    head = 0.35 * np.hypot(ex - x, ey - y)
    bins = np.quantile(mag, [0, 1 / 3, 2 / 3, 1])
    colors = ["#74c0fc", "#4263eb", "#5f3dc4"]
    labels = ["slow", "medium", "fast"]
    fig = go.Figure()
    for b in range(3):
        mask = (mag >= bins[b]) & (mag <= bins[b + 1]) if b == 2 else (mag >= bins[b]) & (mag < bins[b + 1])
        xs, ys = [], []
        for x0, y0, x1, y1, a, h in zip(x[mask], y[mask], ex[mask], ey[mask], angle[mask], head[mask]):
            xs += [x0, x1, None, x1 - h * np.cos(a - 0.45), x1, x1 - h * np.cos(a + 0.45), None]
            ys += [y0, y1, None, y1 - h * np.sin(a - 0.45), y1, y1 - h * np.sin(a + 0.45), None]
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=colors[b], width=1.6), name=f"{labels[b]} flow", hoverinfo="skip"))
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="markers", marker=dict(size=3, color="rgba(73,80,87,0.5)"), showlegend=False,
        customdata=np.stack([u, v, mag], axis=1),
        hovertemplate="(%{x:.2f}, %{y:.2f})<br>u=%{customdata[0]:.2f}, v=%{customdata[1]:.2f}<br>|v|=%{customdata[2]:.2f}<extra></extra>",
    ))
    for vx, vy, strength in d["vortices"]:
        fig.add_annotation(x=vx, y=vy, text="⟲" if strength > 0 else "⟳", showarrow=False, font=dict(size=22, color="#e8590c"))
    fig.update_layout(
        xaxis=dict(title="x", zeroline=False, showgrid=False, constrain="domain"),
        yaxis=dict(title="y", zeroline=False, showgrid=False, scaleanchor="x", constrain="domain"),
        legend=dict(orientation="h", yanchor="top", y=-0.15, xanchor="center", x=0.5),
    )
    return finalize(fig, "Quiver — Two Counter-Rotating Vortices", subtitle="Arrow glyphs as None-separated scatter segments (figure_factory.create_quiver-style) · binned by speed", height=500)


def build_streamline():
    d = data.streamline_data()
    lo, hi = min(d["speeds"]), max(d["speeds"])
    fig = go.Figure()
    for (xs, ys), speed in zip(d["lines"], d["speeds"]):
        t = (speed - lo) / (hi - lo or 1)
        color = f"rgba({int(12 + 200 * t)},{int(133 - 60 * t)},{int(153 + 60 * t)},0.9)"
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="lines", line=dict(color=color, width=1.8, shape="spline"), showlegend=False,
            hovertemplate=f"peak speed {speed:.2f}<extra></extra>",
        ))
        mid = len(xs) // 2
        if mid > 2:
            fig.add_annotation(x=xs[mid + 1], y=ys[mid + 1], ax=xs[mid - 1], ay=ys[mid - 1], xref="x", yref="y", axref="x", ayref="y",
                               showarrow=True, arrowhead=2, arrowsize=1.1, arrowwidth=1.4, arrowcolor=color, text="")
    r = d["radius"]
    fig.add_shape(type="circle", x0=-r, y0=-r, x1=r, y1=r, fillcolor="rgba(73,80,87,0.85)", line=dict(color="#212529", width=1))
    fig.add_annotation(x=0, y=0, text="cylinder", showarrow=False, font=dict(color="white", size=11))
    fig.update_layout(
        xaxis=dict(title="x", range=[-3, 3], zeroline=False, showgrid=False, constrain="domain"),
        yaxis=dict(title="y", range=[-2, 2], zeroline=False, showgrid=False, scaleanchor="x", constrain="domain"),
    )
    return finalize(fig, "Streamline — Potential Flow Around a Cylinder", subtitle="Numpy RK2-integrated streamlines (figure_factory.create_streamline-style) · colored by peak speed · direction arrows", height=480)


CHARTS = [
    dict(id="heatmap", title="Heatmap", category=CATEGORY, trace_type="heatmap", build=build_heatmap,
         description="Diverging teal-rose correlation matrix of seven synthetic stock return series, with numeric cell labels."),
    dict(id="contour", title="Contour", category=CATEGORY, trace_type="contour", build=build_contour,
         description="Rainbow-filled, labeled contour bands of a damped radial wave function."),
    dict(id="carpet", title="Carpet", category=CATEGORY, trace_type="carpet", build=build_carpet,
         description="Distorted orange/blue coordinate grid ('cheater plot') for load vs. speed with minor gridlines."),
    dict(id="contourcarpet", title="Contour Carpet", category=CATEGORY, trace_type="contourcarpet",
         build=build_contourcarpet,
         description="Jet-colored engine efficiency contours draped over the carpet coordinate grid."),
    dict(id="scattercarpet", title="Scatter Carpet", category=CATEGORY, trace_type="scattercarpet",
         build=build_scattercarpet,
         description="Labeled diamond test points scattered on the carpet coordinate grid."),
    dict(id="image", title="Image", category=CATEGORY, trace_type="image", build=build_image,
         description="A procedurally generated RGB raster rendered pixel-for-pixel with a caption annotation."),
    dict(id="annotated_heatmap", title="Annotated Heatmap", category=CATEGORY, trace_type="heatmap", build=build_annotated_heatmap,
         description="Variant · Lower-triangle correlation matrix with in-cell value labels on a diverging colorscale centered at zero."),
    dict(id="dendrogram", title="Dendrogram", category=CATEGORY, trace_type="scatter", build=build_dendrogram,
         description="Variant · Average-linkage hierarchical clustering tree, colored per cluster below a dashed cut line."),
    dict(id="quiver", title="Quiver Plot", category=CATEGORY, trace_type="scatter", build=build_quiver,
         description="Variant · Vector-field arrows around two counter-rotating vortices, grouped into slow, medium and fast bins."),
    dict(id="streamline", title="Streamline Plot", category=CATEGORY, trace_type="scatter", build=build_streamline,
         description="Variant · Streamlines of ideal flow around a cylinder, integrated with numpy and colored by peak speed."),
]
