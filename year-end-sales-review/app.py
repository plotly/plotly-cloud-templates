"""
App 2: Year-End Sales Review (BI replacement)
Summit & Pine Outfitters, fictional company for the Jumpstart 2027 webinar.

Replaces: the Monday-morning Excel export that finance emails to 40 people,
plus the paid BI seats nobody logs into.

Demo beats:
  1. AI first pass             - Claude builds the first draft from sales_clean + a plain-language prompt
  2. Advanced visualizations   - upgrade the first-draft charts with plotly.py v7 / plotly.js v4:
                                 quiver (store momentum), unified hover titles,
                                 hover across stacked subplots, fill gradients, oklch() colors, arrow-less
                                 hover labels, texttemplate fallbacks, legend title click, JSON download button
  3. MCP                       - ask "how did Winter do in the Pacific region?" from Claude, ChatGPT, or Copilot
  4. Deploy                    - Dash Enterprise, Restricted to the Finance group
  5. First step                - pick one recurring report and rebuild it as an app
"""
from __future__ import annotations

import os

import pandas as pd
import plotly
import plotly.graph_objects as go
from dash import Dash, Input, Output, callback, dcc, html
from dash.mcp import mcp_enabled
from plotly.offline import get_plotlyjs_version

from summit_data import COMPANY, sales_history

app = Dash(
    __name__,
    title="Year-End Sales Review",
    enable_mcp=True,
    update_title=None,
    external_stylesheets=[
        "https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap"
    ],
)
server = app.server
PLOTLYJS_VERSION = get_plotlyjs_version()

# Keep in sync with assets/style.css (same palette as App 1)
FONT = "Public Sans, -apple-system, BlinkMacSystemFont, sans-serif"
INK, MUTED, GRID = "#0b0b0b", "#808782", "rgba(15, 35, 30, 0.07)"
PINE = ["#1f6b57", "#d99a1e", "#7fa88f", "#b8322f", "#8a7f6e", "#3e7cb1"]  # accent, amber, sage, red, stone, blue
ACCENT, GOOD, BAD = "#1f6b57", "#2f8a55", "#b8322f"
LY_GREY = "#c2c7c4"
REGION_COLORS = {"Online": "#1f6b57", "Mountain": "#7fa88f", "Pacific": "#3e7cb1", "Northeast": "#c2b28f"}  # same as App 1
# Diverging scale for growth in oklch (plotly.js v4 parses CSS Color 4): red -> warm white -> pine
DIVERGING = [[0, "oklch(0.55 0.16 27)"], [0.5, "oklch(0.97 0.012 95)"], [1, "oklch(0.50 0.10 165)"]]

# Charts show the modebar on hover with the v4.1 "Download plot as JSON" button. The v4 "Share chart"
# (send to Plotly Cloud) button is switched off: this app is restricted to the Finance group.
GRAPH_CONFIG = {
    "displayModeBar": "hover", "displaylogo": False, "showSendToCloud": False,
    "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"], "modeBarButtonsToAdd": ["downloadjson"],
}
SPARK_CONFIG = {"staticPlot": True}

METRICS = {
    "revenue": {"label": "Revenue", "prefix": "$", "fmt": ",.0f"},
    "gross_profit": {"label": "Gross profit", "prefix": "$", "fmt": ",.0f"},
    "units": {"label": "Units", "prefix": "", "fmt": ",.0f"},
}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
AS_OF = pd.Timestamp("2026-12-09")

# In production this reads the sales_clean table that App 1 publishes.
SALES = sales_history()
SALES["year"] = SALES["date"].dt.year
SALES["month"] = SALES["date"].dt.month
SALES["week"] = SALES["date"].dt.isocalendar().week.clip(upper=52).astype(int)
# Year-to-date windows that line up: Jan 1 to Dec 9 in both years.
SALES["in_ytd"] = SALES["date"].dt.day_of_year <= AS_OF.day_of_year
SALES["half"] = SALES["month"].map(lambda m: "H1" if m <= 6 else "H2")

REGIONS = sorted(SALES["region"].unique())
CATEGORIES = sorted(SALES["category"].unique())


def filtered(regions: list[str] | None, categories: list[str] | None) -> pd.DataFrame:
    df = SALES
    if regions:
        df = df[df["region"].isin(regions)]
    if categories:
        df = df[df["category"].isin(categories)]
    return df


def ytd_totals(df: pd.DataFrame) -> dict:
    out = {}
    for yr in (2025, 2026):
        d = df[(df["year"] == yr) & df["in_ytd"]]
        out[yr] = {
            "revenue": d["revenue"].sum(),
            "gross_profit": d["gross_profit"].sum(),
            "units": int(d["units"].sum()),
        }
        out[yr]["margin_pct"] = 100 * out[yr]["gross_profit"] / out[yr]["revenue"] if out[yr]["revenue"] else 0
    return out


def pct(now: float, before: float) -> float:
    return 100 * (now / before - 1) if before else 0.0


def money(v: float) -> str:
    return f"${v / 1e6:,.2f}M" if abs(v) >= 1e6 else f"${v / 1e3:,.0f}K"


def rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)}, {alpha})"


def style(fig: go.Figure, height: int = 320) -> go.Figure:
    fig.update_layout(
        template="plotly_white", height=height, margin=dict(l=8, r=8, t=4, b=8), colorway=PINE,
        font=dict(family=FONT, color=MUTED, size=12), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        legend_title=None, legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0),
        # v4: hover labels float as cards, without the pointer triangle
        hoverlabel=dict(bgcolor="#fff", bordercolor="#cfd3d1", font=dict(family=FONT, color=INK, size=12), showarrow=False),
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=GRID, tickfont=dict(color=INK))
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor="rgba(0,0,0,0)")
    return fig


def card_head(title: str, hint: str | None = None) -> html.Div:
    return html.Div(
        [html.Div(html.Span(title, className="section-title"), className="card-title"),
         html.Span(hint, className="hint") if hint else None],
        className="card-head",
    )


# ---------------------------------------------------------------------------
# MCP tools: give AI assistants the numbers directly, in finance's definitions
# ---------------------------------------------------------------------------

@mcp_enabled(name="get_ytd_sales_summary", expose_docstring=True)
def get_ytd_sales_summary(region: str = "All", category: str = "All") -> dict:
    """Year-to-date (Jan 1 - Dec 9) revenue, gross profit, margin %, and units for 2026 vs 2025.
    region: All, Mountain, Pacific, Northeast, or Online.
    category: All, Camping, Apparel, Climbing, Winter, or Water."""
    t = ytd_totals(filtered(None if region == "All" else [region], None if category == "All" else [category]))
    return {
        "region": region,
        "category": category,
        "period": "2026-01-01 to 2026-12-09 vs same period 2025",
        "revenue_2026": round(t[2026]["revenue"]),
        "revenue_2025": round(t[2025]["revenue"]),
        "revenue_growth_pct": round(pct(t[2026]["revenue"], t[2025]["revenue"]), 1),
        "gross_margin_pct_2026": round(t[2026]["margin_pct"], 1),
        "gross_margin_pct_2025": round(t[2025]["margin_pct"], 1),
        "units_2026": t[2026]["units"],
    }


@mcp_enabled(name="top_subcategories", expose_docstring=True)
def top_subcategories(n: int = 5, metric: str = "revenue") -> list:
    """Top n subcategories by 2026 year-to-date metric (revenue, gross_profit, or units)."""
    d = SALES[(SALES["year"] == 2026) & SALES["in_ytd"]]
    top = d.groupby(["category", "subcategory"], as_index=False)[metric].sum().nlargest(n, metric)
    return top.round(0).to_dict("records")


@mcp_enabled(name="store_momentum", expose_docstring=True)
def store_momentum(region: str = "All") -> list:
    """Revenue growth vs 2025 for each store in H1 (Jan-Jun) and H2 (Jul 1 - Dec 9), and the change between them.
    A positive acceleration_pts means the store is growing faster in the second half.
    region: All, Mountain, Pacific, Northeast, or Online."""
    m = momentum_table(filtered(None if region == "All" else [region], None), "revenue")
    return m[["store_name", "region", "growth_H1", "growth_H2", "acceleration_pts", "share_H2"]].round(1).to_dict("records")


# ---------------------------------------------------------------------------
# Figure builders
# ---------------------------------------------------------------------------

def momentum_table(df: pd.DataFrame, metric: str) -> pd.DataFrame:
    """Per store: share of the selection and YoY growth, first half vs second half."""
    d = df[df["in_ytd"]]
    g = d.groupby(["store_name", "region", "half", "year"])[metric].sum().unstack("year").reset_index()
    g["growth"] = 100 * (g[2026] / g[2025] - 1)
    g["share"] = 100 * g[2026] / g.groupby("half")[2026].transform("sum")
    w = g.pivot_table(index=["store_name", "region"], columns="half", values=["growth", "share", 2026]).reset_index()
    w.columns = ["_".join(str(c) for c in col if c != "") for col in w.columns]
    w["acceleration_pts"] = w["growth_H2"] - w["growth_H1"]
    return w


def sparkline(series_ty: pd.Series, series_ly: pd.Series, color: str) -> go.Figure:
    lo = min(series_ty.min(), series_ly.min())
    hi = max(series_ty.max(), series_ly.max())
    fig = go.Figure([
        go.Scatter(y=series_ly.values, mode="lines", line=dict(color=LY_GREY, width=1.2), hoverinfo="skip"),
        go.Scatter(
            y=series_ty.values, mode="lines", line=dict(color=color, width=1.8, shape="spline", smoothing=0.6),
            fill="tozeroy",
            # fill that fades out towards the axis
            fillgradient=dict(type="vertical", start=lo, stop=hi,
                              colorscale=[[0, "rgba(255,255,255,0)"], [1, rgba(color, 0.28)]]),
            hoverinfo="skip",
        ),
    ])
    pad = (hi - lo) * 0.15 or 1
    fig.update_layout(
        height=46, margin=dict(l=0, r=0, t=2, b=0), showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(visible=False), yaxis=dict(visible=False, range=[lo - pad, hi + pad]),
    )
    return fig


def monthly_figure(df: pd.DataFrame, metric: str) -> go.Figure:
    meta = METRICS[metric]
    m = df.groupby(["year", "month"])[metric].sum()
    ly = m.loc[2025].reindex(range(1, 13), fill_value=0)
    ty = m.loc[2026].reindex(range(1, 13), fill_value=0)

    # Dec 2026 is 9 days in: project it from last year's Dec shape, and compare Dec like-for-like.
    dec = df[df["month"] == 12]
    dec_ly_first9 = dec[(dec["year"] == 2025) & dec["in_ytd"]][metric].sum()
    dec_ty_first9 = dec[dec["year"] == 2026][metric].sum()
    dec_proj = dec_ty_first9 * (ly[12] / dec_ly_first9) if dec_ly_first9 else 0
    yoy = [pct(ty[i], ly[i]) for i in range(1, 12)] + [pct(dec_ty_first9, dec_ly_first9)]

    x = pd.date_range("2026-01-01", periods=12, freq="MS")
    hv = f"%{{y:{meta['prefix']}{',.3s' if meta['prefix'] else ',.0f'}}}"
    fig = go.Figure([
        go.Scatter(x=x, y=ly.values, name="2025", legendgroup="ly", mode="lines+markers",
                   line=dict(color=LY_GREY, width=2), marker=dict(size=5), hovertemplate=hv),
        go.Scatter(x=x[:11], y=ty.values[:11], name="2026", legendgroup="ty",
                   mode="lines+markers", line=dict(color=ACCENT, width=3), marker=dict(size=7),
                   fill="tonexty", fillcolor="rgba(0,0,0,0)", hovertemplate=hv),
        go.Scatter(x=x[10:], y=[ty[11], dec_proj], name="2026 projected", legendgroup="ty", showlegend=False, mode="lines+markers",
                   line=dict(color=ACCENT, width=3, dash="dot"), marker=dict(symbol="circle-open", size=9),
                   hovertemplate=hv),
        go.Bar(x=x, y=yoy, name="YoY %", yaxis="y2", showlegend=False,
               marker=dict(color=[GOOD if v >= 0 else BAD for v in yoy], cornerradius=3),
               text=[f"{v:+.0f}%" for v in yoy], textposition="outside", cliponaxis=False,
               textfont=dict(size=10, color=MUTED), hovertemplate="%{y:+.1f}% vs 2025"),
    ])
    # Area between the two years, shaded with a vertical gradient
    fig.data[1].update(fillgradient=dict(type="vertical", colorscale=[[0, "rgba(31,107,87,0)"], [1, "rgba(31,107,87,0.16)"]]))
    fig.add_annotation(x=x[11], y=dec_proj, text="Dec projected<br>from first 9 days", showarrow=True, ax=-64, ay=-26,
                       font=dict(size=11, color=MUTED), arrowcolor=MUTED, arrowwidth=1)
    style(fig, 400)
    fig.update_layout(
        hovermode="x unified",
        hoversubplots="axis",  # one hover box covers the line panel and the YoY bars below it
        yaxis=dict(domain=[0.34, 1], tickprefix=meta["prefix"], tickformat="~s"),
        yaxis2=dict(domain=[0, 0.22], ticksuffix="%", gridcolor=GRID, zeroline=True, zerolinecolor="#cfd3d1",
                    zerolinelayer="below traces", tickfont=dict(size=10), nticks=3),
        xaxis=dict(anchor="y2", tickformat="%b", dtick="M1", showspikes=True, spikecolor="#cfd3d1", spikethickness=1, spikedash="solid",
                   spikemode="across",
                   # v4: custom title for the unified hover box
                   unifiedhovertitle=dict(text="<b>%{x|%B}</b>  ·  2026 vs 2025")),
        # click "2026" hides actual + projected together; double-click isolates just one (v4.1 groupdoubleclick);
        # clicking the legend title toggles every series
        legend=dict(groupclick="togglegroup", groupdoubleclick="toggleitem", titleclick="toggle", tracegroupgap=0,
                    title=dict(text=f"<b>{meta['label']}</b>  ", font=dict(color=INK))),
        bargap=0.45,
    )
    fig.add_annotation(xref="paper", yref="paper", x=0, y=0.29, text="YoY change", showarrow=False, xanchor="left",
                       font=dict(size=10, color=MUTED))
    return fig


def bridge_figure(df: pd.DataFrame, metric: str) -> go.Figure:
    meta = METRICS[metric]
    by_cat = df[df["in_ytd"]].groupby(["category", "year"])[metric].sum().unstack(fill_value=0)
    by_cat["chg"] = by_cat[2026] - by_cat[2025]
    by_cat = by_cat.sort_values("chg", ascending=False)
    ly, ty = by_cat[2025].sum(), by_cat[2026].sum()
    fig = go.Figure(go.Waterfall(
        x=["2025"] + list(by_cat.index) + ["2026"],
        measure=["absolute"] + ["relative"] * len(by_cat) + ["total"],
        y=[ly] + list(by_cat["chg"]) + [0],
        text=[""] + [f"{pct(r[2026], r[2025]):+.1f}%" for _, r in by_cat.iterrows()] + [f"{pct(ty, ly):+.1f}%"],
        texttemplate="%{text}", textposition="outside", textfont=dict(size=10, color=MUTED), cliponaxis=False,
        customdata=["2025 YTD total"] + ["change vs 2025"] * len(by_cat) + ["2026 YTD total"],
        hovertemplate=f"<b>%{{x}}</b><br>%{{y:{meta['prefix']},.0f}} %{{customdata}}<extra></extra>",
        increasing={"marker": {"color": PINE[2]}}, decreasing={"marker": {"color": BAD}},
        totals={"marker": {"color": ACCENT}}, connector={"line": {"color": LY_GREY, "width": 1}},
    ))
    style(fig, 400)
    fig.update_xaxes(tickangle=-35)
    fig.update_yaxes(tickprefix=meta["prefix"], tickformat="~s", range=[min(ly, ty) * 0.9, max(ty, ly) * 1.04])
    return fig


def place_labels(tails: list, heads: list, names: list, xr: list, yr: list,
                 plot_px: tuple[int, int] = (470, 290)) -> list[tuple[float, float, str, str]]:
    """Pick a spot for each store label that covers no arrow, no start circle and no other label.

    Works in approximate screen pixels (the plot area of a half-width card) so collisions are judged
    the way they look. Returns the label's centre offset from its arrow head in pixels (dx right, dy up)."""
    pw, ph = plot_px
    def px(x, y):
        return ((x - xr[0]) / (xr[1] - xr[0]) * pw, (y - yr[0]) / (yr[1] - yr[0]) * ph)

    T = [px(*t) for t in tails]
    H = [px(*h) for h in heads]

    def seg_dist(p, a, b):
        ax, ay = a; bx, by = b; dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
        return ((p[0] - ax - t * dx) ** 2 + (p[1] - ay - t * dy) ** 2) ** 0.5

    def crosses(p1, p2, q1, q2) -> bool:
        def orient(a, b, c):
            return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        d1, d2 = orient(q1, q2, p1), orient(q1, q2, p2)
        d3, d4 = orient(p1, p2, q1), orient(p1, p2, q2)
        return d1 * d2 < 0 and d3 * d4 < 0

    def box_hits_segment(box, a, b, pad):
        x0, y0, x1, y1 = box
        if seg_dist(((x0 + x1) / 2, (y0 + y1) / 2), a, b) > ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5 / 2 + pad:
            return False  # quick reject
        for k in range(21):  # sample the segment
            qx, qy = a[0] + (b[0] - a[0]) * k / 20, a[1] + (b[1] - a[1]) * k / 20
            if x0 - pad <= qx <= x1 + pad and y0 - pad <= qy <= y1 + pad:
                return True
        return False

    placed, out = [], []
    for i, name in enumerate(names):
        # one-line label, plus a two-line version for multi-word names so they fit tighter gaps
        variants = [(name, 6.4 * len(name) + 4, 15)]
        if " " in name:
            a, b = name.rsplit(" ", 1) if len(name.rsplit(" ", 1)[1]) > 3 else name.split(" ", 1)
            variants.append((f"{a}<br>{b}", 6.4 * max(len(a), len(b)) + 4, 29))
        hx, hy = H[i]
        # direction the arrow travels; prefer continuing past the head, then sideways, then anything else
        dx, dy = hx - T[i][0], hy - T[i][1]
        cands = []
        for r in (8, 14, 22, 32, 44, 58, 74, 92):
            d = round(r * 0.7)
            for ox, oy in [(r, 0), (-r, 0), (0, r), (0, -r), (d, d), (d, -d), (-d, d), (-d, -d)]:
                along = (ox * dx + oy * dy) / ((dx * dx + dy * dy) ** 0.5 or 1)
                for vi, v in enumerate(variants):
                    cands.append((r - 0.3 * along + (0 if oy == 0 else 2) + 5 * vi, ox, oy, v))
        cands.sort(key=lambda c: c[0])
        others = [p for k, p in enumerate(T + H) if k % len(H) != i]
        best = None
        for cost, ox, oy, (text, w, h) in cands:
            # anchor the box on the side facing away from the head
            bx0 = hx + ox if ox > 0 else hx + ox - w if ox < 0 else hx - w / 2
            by0 = hy + oy if oy > 0 else hy + oy - h if oy < 0 else hy - h / 2
            box = (bx0, by0, bx0 + w, by0 + h)
            if box[0] < 0 or box[2] > pw or box[1] < 0 or box[3] > ph:
                continue
            bad = 0
            bad += 10 * sum(box_hits_segment(box, T[k], H[k], 4) for k in range(len(H)))
            bad += 10 * sum(box[0] - 5 <= c[0] <= box[2] + 5 and box[1] - 5 <= c[1] <= box[3] + 5 for c in (T[i], H[i]))
            bad += 10 * sum(not (box[2] + 3 < q[0] or q[2] + 3 < box[0] or box[3] + 2 < q[1] or q[3] + 2 < box[1]) for q in placed)
            # keep clear of other stores' circles and heads, or the label reads as theirs
            bad += 3 * sum(box[0] - 14 <= c[0] <= box[2] + 14 and box[1] - 14 <= c[1] <= box[3] + 14 for c in others)
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            if max(abs(ox), abs(oy)) > 14:
                # a leader line must not cut across another store's arrow (heads are drawn ~6px past the shaft end)
                def ext(j):
                    vx, vy = H[j][0] - T[j][0], H[j][1] - T[j][1]
                    n = (vx * vx + vy * vy) ** 0.5 or 1
                    return (T[j][0], T[j][1]), (H[j][0] + 6 * vx / n, H[j][1] + 6 * vy / n)
                bad += 5 * sum(crosses((hx, hy), (cx, cy), *ext(j)) for j in range(len(H)) if j != i)
                bad += 5 * sum(crosses((hx, hy), (cx, cy), (q[0], q[1]), (q[2], q[3])) or
                               crosses((hx, hy), (cx, cy), (q[0], q[3]), (q[2], q[1])) for q in placed)
                bad += 2 * sum(seg_dist(c, (hx, hy), (cx, cy)) < 10 for c in others)
            if best is None or (bad, cost) < best[0]:
                best = ((bad, cost), (box, ox, oy, text))
            if bad == 0:
                break
        if best is None:
            text, w, h = variants[-1]
            best = (None, ((hx + 12, hy - h / 2, hx + 12 + w, hy + h / 2), 12, 0, text))
        choice = best[1]
        box, ox, oy, text = choice
        placed.append(box)
        out.append(((box[0] + box[2]) / 2 - hx, (box[1] + box[3]) / 2 - hy, max(abs(ox), abs(oy)) > 14, text))
    return out


ARROW_SCALE = 1.8  # momentum arrows are drawn longer than the raw H1 -> H2 move so the direction is easy to read


def quiver_figure(df: pd.DataFrame, metric: str) -> go.Figure:
    m = momentum_table(df, metric)
    # where each drawn arrow ends (the scaled H2 position); labels attach here
    m["head_x"] = m["share_H1"] + ARROW_SCALE * (m["share_H2"] - m["share_H1"])
    m["head_y"] = m["growth_H1"] + ARROW_SCALE * m["acceleration_pts"]
    fig = go.Figure()
    fig.add_hline(y=0, line=dict(color="#cfd3d1", width=1))
    fig.add_trace(go.Scatter(
        x=m["share_H1"], y=m["growth_H1"], mode="markers", showlegend=False, hoverinfo="skip",
        marker=dict(size=7, color="#fff", line=dict(color=MUTED, width=1.4)),
    ))
    # v4 quiver: one arrow per store, from its Jan-Jun position to its Jul-Dec position
    fig.add_trace(go.Quiver(
        x=m["share_H1"], y=m["growth_H1"], u=m["share_H2"] - m["share_H1"], v=m["acceleration_pts"],
        anchor="tail", lengthmode="raw", arrowref="data", lengthfactor=ARROW_SCALE, showlegend=False,
        marker=dict(color=m["acceleration_pts"], colorscale=DIVERGING, cmid=0, arrowsize=1.6, line=dict(width=2.6),
                    showscale=False),
        customdata=m[["store_name", "growth_H1", "growth_H2", "share_H2"]].values,
        hovertemplate="<b>%{customdata[0]}</b><br>Growth H1 %{customdata[1]:+.1f}% → H2 %{customdata[2]:+.1f}%"
                      "<br>Share of sales %{customdata[3]:.1f}%<extra></extra>",
    ))
    style(fig, 360)
    xs = pd.concat([m["share_H1"], m["head_x"]])
    ys = pd.concat([m["growth_H1"], m["head_y"], pd.Series([0.0])])
    xpad, ypad = max(xs.max() - xs.min(), 2) * 0.22, max(ys.max() - ys.min(), 2) * 0.18
    xr, yr = [xs.min() - xpad, xs.max() + xpad], [ys.min() - ypad, ys.max() + ypad]
    # Store names as annotations pinned to each arrow head, placed clear of every arrow and label
    spots = place_labels(list(zip(m["share_H1"], m["growth_H1"])), list(zip(m["head_x"], m["head_y"])),
                         list(m["store_name"]), xr, yr)
    for (_, x, y), (cx, cy, far, name) in zip(m[["store_name", "head_x", "head_y"]].values, spots):
        if far:  # moved away from its arrow: draw a thin leader line back to the arrow head
            fig.add_annotation(x=x, y=y, text=name, showarrow=True, arrowhead=0, arrowwidth=0.8, arrowcolor="#b9bdba",
                               ax=cx, ay=-cy, standoff=3, font=dict(size=11, color=INK))
        else:
            fig.add_annotation(x=x, y=y, text=name, showarrow=False, xshift=cx, yshift=cy, xanchor="center",
                               yanchor="middle", font=dict(size=11, color=INK))
    fig.update_xaxes(title_text="Share of 2026 sales", ticksuffix="%", showgrid=True, gridcolor=GRID, range=xr)
    fig.update_yaxes(title_text="Growth vs 2025", ticksuffix="%", range=yr)
    return fig


def heatmap_figure(df: pd.DataFrame, metric: str) -> go.Figure:
    d = df[df["in_ytd"]]
    p = d.groupby(["category", "month", "year"])[metric].sum().unstack("year")
    g = (100 * (p[2026] / p[2025] - 1)).unstack("month").reindex(columns=range(1, 13))
    ty = p[2026].unstack("month").reindex(columns=range(1, 13))
    order = g.mean(axis=1).sort_values().index  # best category on top
    g, ty = g.loc[order], ty.loc[order]
    lim = max(5, float(g.abs().max().max()))
    fig = go.Figure(go.Heatmap(
        z=g.values, x=[m if i < 11 else "Dec*" for i, m in enumerate(MONTHS)], y=list(g.index),
        customdata=ty.values, colorscale=DIVERGING, zmid=0, zmin=-lim, zmax=lim, xgap=3, ygap=3,
        texttemplate="%{z:+.0f}%", texttemplatefallback="–", textfont=dict(size=11),
        hovertemplate=f"<b>%{{y}} · %{{x}}</b><br>%{{z:+.1f}}% vs 2025<br>%{{customdata:{METRICS[metric]['prefix']},.0f}} in 2026<extra></extra>",
        hovertemplatefallback="<b>%{y} · %{x}</b><br>No sales<extra></extra>",
        colorbar=dict(thickness=8, outlinewidth=0, ticksuffix="%", len=0.9, tickfont=dict(size=10)),
    ))
    style(fig, 250)
    fig.update_xaxes(side="top", linecolor="rgba(0,0,0,0)")
    fig.update_yaxes(gridcolor="rgba(0,0,0,0)", tickfont=dict(color=INK))
    return fig


def mix_figure(df: pd.DataFrame, metric: str) -> go.Figure:
    """Treemap built node by node so every box (subcategory, category and the total) gets its exact
    gross margin and YoY change, rather than plotly express's value-weighted average."""
    meta = METRICS[metric]
    cols = list(dict.fromkeys([metric, "revenue", "gross_profit"]))
    d = df[df["in_ytd"]]
    levels = [
        d.groupby(["year", "category", "subcategory"])[cols].sum().reset_index()
         .assign(id=lambda x: "All/" + x["category"] + "/" + x["subcategory"], label=lambda x: x["subcategory"],
                 parent=lambda x: "All/" + x["category"]),
        d.groupby(["year", "category"])[cols].sum().reset_index()
         .assign(id=lambda x: "All/" + x["category"], label=lambda x: x["category"], parent="All"),
        d.groupby(["year"])[cols].sum().reset_index().assign(id="All", label="All categories", parent=""),
    ]
    nodes = pd.concat(levels, ignore_index=True)
    w = nodes.pivot_table(index=["id", "label", "parent"], columns="year", values=cols, aggfunc="sum").reset_index()
    ty, ly = w[(metric, 2026)], w[(metric, 2025)]
    margin = 100 * w[("gross_profit", 2026)] / w[("revenue", 2026)]
    yoy = 100 * (ty / ly - 1)
    total = ty[w["id"] == "All"].iloc[0]
    by_id = dict(zip(w["id"], ty))
    share = [
        "" if pid == "" else
        f"{100 * v / total:.1f}% of total" if pid == "All" else
        f"{100 * v / by_id[pid]:.1f}% of {pid.split('/')[-1]} · {100 * v / total:.1f}% of total"
        for pid, v in zip(w["parent"], ty)
    ]

    unit = "" if meta["prefix"] else " units"
    fig = go.Figure(go.Treemap(
        ids=w["id"], labels=w["label"], parents=w["parent"], values=ty, branchvalues="total",
        marker=dict(colors=margin, colorscale=[BAD, "#f4ecd8", ACCENT], line=dict(color="#fff", width=1.5),
                    colorbar=dict(title=dict(text="GM %"), thickness=8, outlinewidth=0, ticksuffix="%"), showscale=True),
        customdata=pd.DataFrame({"m": margin, "y": yoy, "ly": ly, "share": share}).values,
        texttemplate=f"%{{label}}<br>{meta['prefix']}%{{value:,.0f}}{unit}",
        hovertemplate=(
            "<b>%{label}</b>  <span style='color:#808782'>%{parent}</span><br>"
            f"{meta['label']} 2026: <b>{meta['prefix']}%{{value:,.0f}}{unit}</b><br>"
            "vs 2025: <b>%{customdata[1]:+.1f}%</b>  (was " + meta["prefix"] + "%{customdata[2]:,.0f}" + unit + ")<br>"
            "Gross margin: <b>%{customdata[0]:.1f}%</b><br>"
            "<span style='color:#808782'>%{customdata[3]}</span>"
            "<extra></extra>"
        ),
        root_color="rgba(0,0,0,0)", tiling=dict(pad=2), sort=True,
    ))
    return style(fig, 400)


def store_table(df: pd.DataFrame) -> html.Table:
    s = df[df["in_ytd"]].groupby(["store_name", "region", "year"])[["revenue", "gross_profit"]].sum().unstack("year")
    st = pd.DataFrame({
        "store": [i[0] for i in s.index], "region": [i[1] for i in s.index],
        "rev": s[("revenue", 2026)].values,
        "yoy": 100 * (s[("revenue", 2026)] / s[("revenue", 2025)] - 1).values,
        "gm": 100 * (s[("gross_profit", 2026)] / s[("revenue", 2026)]).values,
    }).sort_values("rev", ascending=False)
    mom = momentum_table(df, "revenue").set_index("store_name")["acceleration_pts"]
    top = st["rev"].max()
    rows = []
    for r in st.itertuples(index=False):
        acc = mom.get(r.store, 0)
        arrow, cls = ("↗", "up") if acc > 0.5 else ("↘", "down") if acc < -0.5 else ("→", "flat")
        rows.append(html.Tr([
            html.Td([html.Span(className="dot", style={"background": REGION_COLORS[r.region]}), r.store], className="store"),
            html.Td(r.region, className="region"),
            html.Td(html.Div([html.Div(className="bar-fill", style={"width": f"{100 * r.rev / top:.1f}%"}),
                              html.Span(money(r.rev), className="bar-label")], className="bar"), className="bar-cell"),
            html.Td(f"{r.yoy:+.1f}%", className="num " + ("up" if r.yoy >= 0 else "down")),
            html.Td(html.Span(f"{arrow} {acc:+.1f}", className=f"trend {cls}"), className="num",
                    title="Change in YoY growth, Jul-Dec vs Jan-Jun (pts)"),
            html.Td(f"{r.gm:.1f}%", className="num"),
        ]))
    return html.Table(
        [html.Thead(html.Tr([html.Th("Store"), html.Th("Region"), html.Th("Revenue 2026"), html.Th("YoY", className="num"),
                             html.Th("H2 vs H1", className="num"), html.Th("GM %", className="num")])),
         html.Tbody(rows)],
        className="data-table",
    )


def insights(df: pd.DataFrame) -> list:
    d = df[df["in_ytd"]]
    by_store = d.groupby(["store_name", "year"])["revenue"].sum().unstack()
    chg = by_store[2026] - by_store[2025]
    total_chg = chg.sum()
    lead = chg.idxmax()
    by_cat = d.groupby(["category", "year"])["revenue"].sum().unstack()
    cat_g = 100 * (by_cat[2026] / by_cat[2025] - 1)
    mom = momentum_table(df, "revenue").set_index("store_name")["acceleration_pts"]
    sub = d[d["year"] == 2026].groupby("subcategory")[["gross_profit", "revenue"]].sum()
    sub_m = (100 * sub["gross_profit"] / sub["revenue"]).sort_values()

    items = [
        ("Biggest contributor", lead,
         f"{money(chg[lead])} of the {money(total_chg)} change ({100 * chg[lead] / total_chg:.0f}%)" if total_chg > 0
         else f"{money(chg[lead])} change, the best of any store"),
        ("Fastest category", cat_g.idxmax(), f"{cat_g.max():+.1f}% vs 2025; slowest is {cat_g.idxmin()} at {cat_g.min():+.1f}%"),
        ("Losing momentum", mom.idxmin(), f"Growth {mom.min():+.1f} pts lower since July" if mom.min() < 0
         else "Every store is growing faster in H2"),
        ("Margin range", f"{sub_m.index[-1]} {sub_m.iloc[-1]:.0f}%", f"Lowest is {sub_m.index[0]} at {sub_m.iloc[0]:.0f}%"),
    ]
    return [html.Div([html.Div(k, className="label"), html.Div(v, className="insight-value"), html.Div(t, className="hint")],
                     className="insight") for k, v, t in items]


# ---------------------------------------------------------------------------
# "What's new in Plotly" drawer, opened from the header. Lists every recent
# plotly.py / plotly.js feature the charts above use, with the line that uses it.
# Versions are from the plotly.js and plotly.py changelogs.
# ---------------------------------------------------------------------------

# (group title, release note, [features]); each feature: name, version, where, what, try, code
WHATS_NEW = [
    ("New in plotly.py 7 · plotly.js 4", "plotly.py 7.0 bundles plotly.js 4.0 (Aug 2026); 7.1 bundles 4.1 (Sep 2026).", [
        dict(name="go.Quiver", version="plotly.js 4.0", where="Store momentum",
             what="A new trace type that draws vector fields as arrows. Each store gets one arrow from its "
                  "Jan–Jun position to its Jul–Dec position, colored by how much its growth sped up.",
             tip="Hover an arrow for the store's H1 → H2 growth.",
             code='go.Quiver(\n    x=m["share_H1"], y=m["growth_H1"],\n    u=m["share_H2"] - m["share_H1"],\n'
                  '    v=m["acceleration_pts"],\n    anchor="tail", lengthfactor=1.8,\n'
                  '    marker=dict(color=m["acceleration_pts"],\n                colorscale=DIVERGING, cmid=0),\n)'),
        dict(name="oklch() and CSS Color 4", version="plotly.js 4.0", where="Growth calendar, Store momentum",
             what="plotly.js 4 parses colors with culori, so any CSS color string works, including oklch(). "
                  "The red → pine growth scale is set in oklch, so both ends look equally strong.",
             tip="Compare a −10% cell with a +10% cell: same visual weight.",
             code='DIVERGING = [\n    [0,   "oklch(0.55 0.16 27)"],   # red\n'
                  '    [0.5, "oklch(0.97 0.012 95)"],  # warm white\n    [1,   "oklch(0.50 0.10 165)"],  # pine\n]'),
        dict(name="Download plot as JSON button", version="plotly.js 4.1", where="Every chart's toolbar",
             what="An opt-in modebar button that saves the figure (data and layout) as JSON, ready to "
                  "load back with plotly.io.read_json or hand to a colleague.",
             tip="Hover a chart, then click the JSON icon in the toolbar.",
             code='GRAPH_CONFIG = {\n    "modeBarButtonsToAdd": ["downloadjson"],\n    ...\n}'),
        dict(name="legend.groupdoubleclick", version="plotly.js 4.1", where="Monthly performance",
             what="Sets what a double-click does to a legend group. Clicking “2026” hides the actual and "
                  "projected lines together; double-clicking isolates just that one item.",
             tip="Double-click “2026” in the legend.",
             code='legend=dict(groupclick="togglegroup",\n            groupdoubleclick="toggleitem")'),
        dict(name="“Share chart” button, turned off", version="plotly.js 4.0", where="Every chart's toolbar",
             what="plotly.js 4 shows a button that uploads a chart to Plotly Cloud for a share link. "
                  "It's switched off here: this app is restricted to the Finance group, so the data stays put.",
             tip=None,
             code='GRAPH_CONFIG = {"showSendToCloud": False, ...}'),
    ]),
    ("Added in the plotly.js 3.x releases", "plotly.js 3.1 to 3.4, Aug 2025 to Feb 2026 (plotly.py 6.3 to 6.6).", [
        dict(name="unifiedhovertitle", version="plotly.js 3.1", where="Monthly performance",
             what="Formats the title of a unified hover box. It reads “March · 2026 vs 2025” instead of a raw date.",
             tip="Hover any month.",
             code='xaxis=dict(unifiedhovertitle=dict(\n    text="<b>%{x|%B}</b>  ·  2026 vs 2025"))'),
        dict(name="hoverlabel.showarrow", version="plotly.js 3.1", where="Every chart",
             what="Hides the triangle that points from a hover label to its point, so labels float as clean cards.",
             tip=None,
             code='hoverlabel=dict(bgcolor="#fff", showarrow=False)'),
        dict(name="zerolinelayer", version="plotly.js 3.1", where="Monthly performance (YoY bars)",
             what="Chooses whether an axis zero line is drawn above or below the traces. "
                  "Here it sits behind the YoY bars so it doesn't cut through them.",
             tip=None,
             code='yaxis2=dict(zeroline=True,\n             zerolinelayer="below traces")'),
        dict(name="texttemplatefallback · hovertemplatefallback", version="plotly.js 3.2", where="Growth calendar",
             what="Text to show when a template's value is missing. Cells with no comparison show “–” "
                  "instead of “NaN%”, and their hover says “No sales”.",
             tip=None,
             code='go.Heatmap(\n    texttemplate="%{z:+.0f}%",\n    texttemplatefallback="–",\n'
                  '    hovertemplatefallback="<b>%{y} · %{x}</b><br>No sales",\n)'),
        dict(name="legend.titleclick", version="plotly.js 3.4", where="Monthly performance",
             what="Clicking the legend title toggles every series at once.",
             tip="Click “Revenue” at the start of the legend.",
             code='legend=dict(titleclick="toggle",\n            title=dict(text="<b>Revenue</b>"))'),
    ]),
    ("Earlier additions, used here too", "plotly.js 2.29 to 2.31, early 2024 (plotly.py 5.19 to 5.21).", [
        dict(name="fillgradient", version="plotly.js 2.30", where="KPI sparklines, Monthly performance",
             what="Fills the area under a line with a gradient instead of a flat color. The sparklines fade "
                  "out toward the axis, and the gap between 2025 and 2026 is lightly shaded.",
             tip=None,
             code='go.Scatter(fill="tozeroy", fillgradient=dict(\n    type="vertical",\n'
                  '    colorscale=[[0, "rgba(255,255,255,0)"],\n                [1, rgba(color, 0.28)]]))'),
        dict(name="hoversubplots", version="plotly.js 2.31", where="Monthly performance",
             what="One hover covers every subplot that shares the x axis: the line panel and the YoY bars below it.",
             tip="Hover a month and watch both panels.",
             code='fig.update_layout(hovermode="x unified",\n                  hoversubplots="axis")'),
        dict(name="marker.cornerradius", version="plotly.js 2.29", where="Monthly performance (YoY bars)",
             what="Rounds the corners of bars.",
             tip=None,
             code='go.Bar(marker=dict(cornerradius=3, ...))'),
    ]),
]


def code_block(text: str) -> html.Pre:
    return html.Pre(html.Code(text), className="code-block")


def feature_card(f: dict) -> html.Div:
    return html.Div(
        [
            html.Div([html.Code(f["name"], className="feat-name"), html.Span(f["version"], className="feat-ver")],
                     className="feat-head"),
            html.Div(["Used in ", html.B(f["where"])], className="feat-where"),
            html.P(f["what"], className="feat-what"),
            html.Div(["Try it: ", f["tip"]], className="feat-try") if f["tip"] else None,
            code_block(f["code"]),
        ],
        className="feat-card",
    )


def whats_new_drawer() -> html.Div:
    groups = []
    for title, note, feats in WHATS_NEW:
        groups.append(html.Div([html.H3(title, className="drawer-h3"), html.P(note, className="feat-note"),
                                html.Div([feature_card(f) for f in feats], className="feat-list")]))
    return html.Div(
        [
            html.Div(id="drawer-scrim", className="drawer-scrim", n_clicks=0),
            html.Aside(
                [
                    html.Div(
                        [html.Div([html.Div("Under the hood", className="drawer-kicker"),
                                   html.H2("What's new in Plotly", className="drawer-title")]),
                         html.Button("×", id="drawer-close", className="drawer-close", title="Close", n_clicks=0)],
                        className="drawer-head",
                    ),
                    html.Div(
                        [
                            html.Div([html.Span(f"plotly.py {plotly.__version__}", className="release-pill"),
                                      html.Span(f"bundles plotly.js {PLOTLYJS_VERSION}", className="release-date")],
                                     className="release"),
                            html.P(["Every chart on this page is plain ", html.Code("plotly.graph_objects"),
                                    ". These are the recent features they use, with the line of ", html.Code("app.py"),
                                    " that switches each one on. Nothing here needs JavaScript."],
                                   className="drawer-lead"),
                            *groups,
                            html.Div("Release notes: github.com/plotly/plotly.js/releases · plotly.com/python",
                                     className="drawer-foot"),
                        ],
                        className="drawer-body",
                    ),
                ],
                className="drawer", **{"aria-label": "What's new in Plotly"},
            ),
        ],
        id="drawer-root", className="drawer-root",
    )


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def kpi(id_: str, label: str) -> html.Div:
    return html.Div(
        [html.Div(label, className="label"), html.Div(id=f"{id_}-value", className="value"), html.Div(id=f"{id_}-delta", className="delta"),
         dcc.Graph(id=f"{id_}-spark", config=SPARK_CONFIG, className="spark")],
        className="card kpi",
    )


def chart_card(title: str, hint: str, graph_id: str, extra: list | None = None) -> html.Section:
    return html.Section([card_head(title, hint), dcc.Graph(id=graph_id, config=GRAPH_CONFIG), *(extra or [])], className="card")


dashboard = html.Div(
    [
        html.Section(
            [
                card_head("Filters", "Leave empty to include everything"),
                html.Div(
                    [
                        html.Div([html.Label("Region", htmlFor="region", className="field-label"),
                                  dcc.Dropdown(REGIONS, [], id="region", multi=True, placeholder="All regions")], className="field"),
                        html.Div([html.Label("Category", htmlFor="category", className="field-label"),
                                  dcc.Dropdown(CATEGORIES, [], id="category", multi=True, placeholder="All categories")], className="field"),
                        html.Div([html.Label("Measure charts by", className="field-label"),
                                  dcc.RadioItems([{"label": v["label"], "value": k} for k, v in METRICS.items()], "revenue",
                                                 id="metric", inline=True, className="seg")], className="field"),
                    ],
                    className="controls",
                ),
            ],
            className="card",
        ),
        html.Div([kpi("rev", "Revenue YTD"), kpi("gm", "Gross margin"), kpi("units", "Units sold"), kpi("proj", "Projected FY 2026")],
                 className="kpi-grid"),
        html.Section([card_head("What changed", "Generated from the current filters"), html.Div(id="insights", className="insights")],
                     className="card"),
        html.Div(
            [
                chart_card("Monthly performance", "Hover a month to compare both years and the YoY bar", "monthly"),
                chart_card("What drove the change", "YTD change by category", "bridge"),
            ],
            className="grid-2-1",
        ),
        chart_card("Growth calendar", "YoY change by category and month. *Dec compares Dec 1–9 in both years", "heatmap"),
        html.Div(
            [
                chart_card("Store momentum", "Each arrow runs from Jan–Jun to Jul–Dec", "quiver",
                           [html.Div("Up = growth is speeding up. Right = the store is taking a bigger share of sales. "
                                     "Arrows are drawn 1.8× the actual move; hover for exact values.",
                                     className="hint chart-foot")]),
                html.Section([card_head("Stores", "Year to date, sorted by revenue"), html.Div(id="stores", className="table-wrap")],
                             className="card fill"),
            ],
            className="grid-1-1",
        ),
        chart_card("Revenue mix", "Sized by the selected measure, colored by gross margin", "mix"),
    ],
    className="stack",
)

app.layout = html.Div(
    [
        dcc.Location(id="url"),
        whats_new_drawer(),
        html.Header(
            html.Div(
                [
                    html.Div(
                        [
                            html.Div([COMPANY, html.Span("/", className="sep"), "Finance", html.Span("/", className="sep"), "sales_clean"],
                                     className="crumbs"),
                            html.H1("Year-end sales review", className="title"),
                            html.Div(f"Year to date through {AS_OF:%b %-d, %Y}, compared with the same days in 2025. "
                                     "Replaces the weekly Excel export. Data refreshes nightly from the POS pipeline.",
                                     className="summary"),
                        ]
                    ),
                    html.Div(
                        [html.Span([html.B(f"plotly.py {plotly.__version__}"), f" · plotly.js {PLOTLYJS_VERSION}"], className="meta-pill mono"),
                         html.Span([html.B("MCP"), " /_mcp"], className="meta-pill mono"),
                         html.Button([html.Span("✦", className="btn-icon"), "What's new in Plotly"], id="drawer-open",
                                     className="btn btn-glass", n_clicks=0)],
                        className="header-meta",
                    ),
                ],
                className="header-inner",
            ),
            className="header",
        ),
        html.Main(
            [
                dashboard,
                html.Footer("Summit & Pine Outfitters and every number here are fictional. MCP endpoint: <app-url>/_mcp", className="foot"),
            ],
            className="main",
        ),
    ]
)


def delta(now: float, before: float, pts: bool = False) -> html.Span:
    diff = now - before if pts else pct(now, before)
    cls = "up" if diff >= 0 else "down"
    unit = " pts" if pts else "%"
    return html.Span(f"{'▲' if diff >= 0 else '▼'} {abs(diff):.1f}{unit} vs 2025", className=cls)


@callback(
    Output("rev-value", "children"), Output("rev-delta", "children"), Output("rev-spark", "figure"),
    Output("gm-value", "children"), Output("gm-delta", "children"), Output("gm-spark", "figure"),
    Output("units-value", "children"), Output("units-delta", "children"), Output("units-spark", "figure"),
    Output("proj-value", "children"), Output("proj-delta", "children"), Output("proj-spark", "figure"),
    Output("insights", "children"),
    Output("monthly", "figure"), Output("bridge", "figure"), Output("quiver", "figure"),
    Output("heatmap", "figure"), Output("mix", "figure"), Output("stores", "children"),
    Input("region", "value"), Input("category", "value"), Input("metric", "value"),
)
def update_dashboard(regions: list[str], categories: list[str], metric: str):
    """Year-end sales review for the selected regions and categories (empty = all), charts measured by metric
    (revenue, gross_profit, or units)."""
    metric = metric if metric in METRICS else "revenue"
    df = filtered(regions, categories)
    t = ytd_totals(df)
    ty, ly = t[2026], t[2025]

    # Projection: YTD plus last year's Dec 10-31, grown at this year's YTD rate.
    rest_ly = df[(df["year"] == 2025) & ~df["in_ytd"]]["revenue"].sum()
    growth = ty["revenue"] / ly["revenue"] if ly["revenue"] else 1
    projected = ty["revenue"] + rest_ly * growth
    full_ly = df[df["year"] == 2025]["revenue"].sum()

    # Weekly series for the KPI sparklines (2026 YTD weeks vs the same weeks of 2025)
    full_weeks = df["week"] < AS_OF.isocalendar().week  # the current week is only partly done
    wk = df[df["in_ytd"] & full_weeks].groupby(["year", "week"])[["revenue", "gross_profit", "units"]].sum()
    w26, w25 = wk.loc[2026], wk.loc[2025].reindex(wk.loc[2026].index, fill_value=0)
    gm26, gm25 = 100 * w26["gross_profit"] / w26["revenue"], 100 * w25["gross_profit"] / w25["revenue"]
    cum25_full = df[df["year"] == 2025].groupby("week")["revenue"].sum().cumsum()
    cum26 = w26["revenue"].cumsum()
    cum26_proj = pd.concat([cum26, cum26.iloc[-1] + (cum25_full - cum25_full.loc[cum26.index[-1]]).loc[cum26.index[-1] + 1:] * growth])

    return (
        f"${ty['revenue'] / 1e6:,.2f}M", delta(ty["revenue"], ly["revenue"]), sparkline(w26["revenue"], w25["revenue"], ACCENT),
        f"{ty['margin_pct']:.1f}%", delta(ty["margin_pct"], ly["margin_pct"], pts=True),
        sparkline(gm26.rolling(4, min_periods=1).mean(), gm25.rolling(4, min_periods=1).mean(),
                  GOOD if ty["margin_pct"] >= ly["margin_pct"] else BAD),
        f"{ty['units']:,}", delta(ty["units"], ly["units"]), sparkline(w26["units"], w25["units"], ACCENT),
        f"${projected / 1e6:,.2f}M", delta(projected, full_ly), sparkline(cum26_proj, cum25_full, ACCENT),
        insights(df),
        monthly_figure(df, metric), bridge_figure(df, metric), quiver_figure(df, metric),
        heatmap_figure(df, metric), mix_figure(df, metric), store_table(df),
    )


# Open and close the drawer in the browser; no server round trip.
app.clientside_callback(
    """function(openClicks, closeClicks, scrimClicks) {
        const id = dash_clientside.callback_context.triggered_id;
        return id === "drawer-open" ? "drawer-root open" : "drawer-root";
    }""",
    Output("drawer-root", "className"),
    Input("drawer-open", "n_clicks"),
    Input("drawer-close", "n_clicks"),
    Input("drawer-scrim", "n_clicks"),
    prevent_initial_call=True,
)


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 8062)))
