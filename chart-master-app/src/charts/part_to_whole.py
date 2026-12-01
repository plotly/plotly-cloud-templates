"""Part-to-whole & hierarchical trace types: funnel, funnelarea, waterfall,
sunburst, treemap, icicle."""

import plotly.graph_objects as go

from src import data
from src.theme import finalize, palette

CATEGORY = "Part-to-Whole & Hierarchy"


def build_funnel():
    d = data.funnel_data()
    colors = palette("ember")
    fig = go.Figure(
        go.Funnel(
            y=d["stages"],
            x=d["values"],
            orientation="h",
            textposition="inside",
            textinfo="value+percent initial+percent previous",
            textfont=dict(color="white", size=12),
            opacity=0.92,
            marker=dict(
                color=colors[: len(d["stages"])],
                line=dict(width=2.5, color="white"),
            ),
            connector=dict(fillcolor="rgba(233,105,20,0.12)", line=dict(color="rgba(233,105,20,0.4)", width=2, dash="dot")),
        )
    )
    drop_off = 100 * (1 - d["values"][-1] / d["values"][0])
    fig.add_annotation(
        x=d["values"][-1], y=d["stages"][-1], text=f"{drop_off:.0f}% total drop-off", showarrow=True,
        arrowhead=2, ax=60, ay=-35, font=dict(size=11, color=colors[-1]),
    )
    fig.update_layout(colorway=colors, showlegend=False, margin=dict(l=130))
    return finalize(
        fig, "Funnel — E-commerce Conversion Pipeline",
        subtitle="Value + percent-of-initial + percent-of-previous labels · dotted connectors · drop-off callout",
    )


def build_funnelarea():
    d = data.funnelarea_data()
    colors = palette("berry")
    fig = go.Figure(
        go.Funnelarea(
            labels=d["stages"],
            values=d["values"],
            textinfo="label+value+percent",
            textfont=dict(size=12, color="white"),
            baseratio=0.2,
            aspectratio=1.15,
            scalegroup="recruitment",
            marker=dict(colors=colors[: len(d["stages"])], line=dict(color="white", width=3)),
            opacity=0.95,
        )
    )
    fig.update_layout(
        annotations=[dict(text=f"<b>{d['values'][0]:,}</b> applicants →<br><b>{d['values'][-1]}</b> offers", x=0.98, y=0.04,
                          xanchor="right", yanchor="bottom", align="right", font_size=13, showarrow=False)],
        colorway=colors,
    )
    return finalize(fig, "Funnel Area — Recruitment Pipeline", subtitle="Area-encoded stage sizes with a corner annotation on applicants vs. offers")


def build_waterfall():
    d = data.waterfall_data()
    fig = go.Figure(
        go.Waterfall(
            x=d["x"],
            y=d["y"],
            measure=d["measure"],
            connector=dict(line=dict(color="rgba(148,163,184,0.6)", width=1.5, dash="dot")),
            increasing=dict(marker=dict(color="#0ca678", line=dict(color="white", width=1))),
            decreasing=dict(marker=dict(color="#e03131", line=dict(color="white", width=1))),
            totals=dict(marker=dict(color="#4263eb", line=dict(color="white", width=1))),
            textposition="outside",
            textfont=dict(size=11, weight=600),
            text=[f"{'+' if v > 0 else '−'}${abs(v):.0f}k" if m == "relative" else "" for v, m in zip(d["y"], d["measure"])],
            width=0.6,
            connector_visible=True,
        )
    )
    net = sum(v for v, m in zip(d["y"], d["measure"]) if m == "relative")
    start = d["y"][0]
    end = start + net
    fig.data[0].text = tuple(f"${start:.0f}k" if m == "absolute" else (f"${end:.0f}k" if m == "total" else t)
                             for t, m in zip(fig.data[0].text, d["measure"]))
    fig.add_annotation(
        x=d["x"][-1], y=end, text=f"Net change: {'+' if net >= 0 else '−'}${abs(net):.0f}k", showarrow=False,
        yshift=40, font=dict(size=12, color="#4263eb", weight=600),
    )
    fig.update_layout(yaxis_title="$ thousands", showlegend=False)
    return finalize(fig, "Waterfall — Quarterly Profit Bridge", subtitle="Increasing/decreasing/total bars with outside value labels and a net-change annotation")


def build_sunburst():
    d = data.sunburst_data()
    colors = palette("cosmic") + palette("citrus")
    fig = go.Figure(
        go.Sunburst(
            labels=d["labels"],
            parents=d["parents"],
            values=d["values"],
            branchvalues="total",
            marker=dict(colors=colors, line=dict(width=1.5, color="white")),
            textfont=dict(size=12, color="white"),
            textinfo="label+percent parent",
            hovertemplate="<b>%{label}</b><br>Headcount: %{value}<br>%{percentParent:.0%} of parent<extra></extra>",
            insidetextorientation="radial",
            maxdepth=3,
            rotation=15,
        )
    )
    fig.update_layout(colorway=colors)
    return finalize(fig, "Sunburst — Company Org Chart by Headcount", subtitle="Radial hierarchy with rotation, parent-percent hover detail and max-depth clipping", height=560)


def build_treemap():
    d = data.treemap_data()
    colors = palette("tropical") + palette("ocean")
    fig = go.Figure(
        go.Treemap(
            labels=d["labels"],
            parents=d["parents"],
            values=d["values"],
            branchvalues="remainder",
            marker=dict(colors=colors, cornerradius=10, line=dict(width=2, color="white"), pad=dict(t=28, l=4, r=4, b=4)),
            textfont=dict(size=13, color="white"),
            textinfo="label+value+percent parent",
            pathbar=dict(visible=True, thickness=22),
            tiling=dict(packing="squarify", squarifyratio=1.3),
            hovertemplate="<b>%{label}</b><br>$%{value}k<br>%{percentParent:.0%} of parent<extra></extra>",
        )
    )
    fig.update_layout(colorway=colors)
    return finalize(fig, "Treemap — Retail Sales by Category", subtitle="Squarified tiling with rounded corners and a breadcrumb pathbar", height=560)


def build_icicle():
    d = data.icicle_data()
    colors = palette("cyberpunk") + palette("ocean")
    fig = go.Figure(
        go.Icicle(
            labels=d["labels"],
            parents=d["parents"],
            values=d["values"],
            branchvalues="total",
            root_color="rgba(148,163,184,0.25)",
            marker=dict(colors=colors, line=dict(width=1.5, color="white")),
            textfont=dict(size=12, color="white"),
            textinfo="label+value+percent parent",
            tiling=dict(orientation="v", flip="y", pad=3),
            pathbar=dict(visible=True, thickness=20),
        )
    )
    fig.update_layout(colorway=colors)
    return finalize(fig, "Icicle — Website Page-View Hierarchy", subtitle="Vertically flipped tiling with a breadcrumb pathbar and parent-percent labels", height=560)


CHARTS = [
    dict(id="funnel", title="Funnel", category=CATEGORY, trace_type="funnel", build=build_funnel,
         description="Horizontal ember-toned funnel tracking an e-commerce conversion pipeline, annotated with total drop-off."),
    dict(id="funnelarea", title="Funnel Area", category=CATEGORY, trace_type="funnelarea", build=build_funnelarea,
         description="Berry-toned area-encoded funnel visualizing a recruitment pipeline, with a centered applicant-count annotation."),
    dict(id="waterfall", title="Waterfall", category=CATEGORY, trace_type="waterfall", build=build_waterfall,
         description="Profit bridge waterfall from starting cash to ending cash, with a net-change annotation."),
    dict(id="sunburst", title="Sunburst", category=CATEGORY, trace_type="sunburst", build=build_sunburst,
         description="Cosmic-and-citrus radial hierarchy of a company org chart sized by headcount."),
    dict(id="treemap", title="Treemap", category=CATEGORY, trace_type="treemap", build=build_treemap,
         description="Tropical-and-ocean squarified treemap of retail sales by product category, with a breadcrumb pathbar."),
    dict(id="icicle", title="Icicle", category=CATEGORY, trace_type="icicle", build=build_icicle,
         description="Cyberpunk-neon icicle diagram of a website's page-view hierarchy, flipped and breadcrumbed."),
]
