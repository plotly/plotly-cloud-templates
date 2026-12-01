"""Plotly figures for the dashboard."""

import plotly.graph_objects as go

from theme import BASE_LAYOUT, CATEGORICAL, MUTED, SURFACE


def _layout(**kwargs):
    fig = go.Figure(layout=BASE_LAYOUT)
    fig.update_layout(**kwargs)
    return fig


def _rate_axis(**kwargs):
    """Right-hand axis for a rate drawn over count bars."""
    axis = dict(
        overlaying="y",
        side="right",
        showgrid=False,
        zeroline=False,
        fixedrange=True,
        tickmode="auto",
        nticks=6,
    )
    return axis | kwargs


def _year_ticks(fig, years):
    """Label every season when only a few are shown, so ticks are never repeated."""
    if len(years) and years.max() - years.min() < 8:
        fig.update_xaxes(dtick=1, range=[years.min() - 0.6, years.max() + 0.6])
    return fig


def _hex_to_rgba(color, alpha):
    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r}, {g}, {b}, {alpha})"


def _line_style(years, color, width=2):
    """Smooth lines for long ranges; markers only when there are few seasons to show."""
    few = len(years) <= 12
    return dict(
        mode="lines+markers" if few else "lines",
        line=dict(color=color, width=width, shape="spline", smoothing=0.6),
        marker=dict(size=6, color=color, line=dict(color=SURFACE, width=1.5)),
    )


def empty(message):
    fig = _layout(xaxis_visible=False, yaxis_visible=False, hovermode=False)
    fig.add_annotation(text=message, showarrow=False, font=dict(color=MUTED, size=13))
    return fig


def _lines(df, series, yformat=".3f"):
    """One line per (column, name) in series, colored in categorical order."""
    fig = _layout(yaxis_tickformat=yformat)
    for i, (column, name) in enumerate(series):
        fig.add_scatter(
            x=df["year"],
            y=df[column],
            name=name,
            **_line_style(df["year"], CATEGORICAL[i], width=2.5 if i == 0 else 1.75),
            hovertemplate=f"%{{y:{yformat}}}",
        )
    return _year_ticks(fig, df["year"])


def _bars_with_rate(df, bars, rate, rate_name, rate_format=".3f"):
    """Stacked count bars on the left axis, with the rate they add up to as a line
    on the right axis."""
    fig = _layout(
        barmode="stack",
        bargap=0.2,
        yaxis_rangemode="nonnegative",
        yaxis2=_rate_axis(
            tickformat=rate_format, tickfont=dict(color=CATEGORICAL[0], size=11)
        ),
        legend_traceorder="normal",
    )
    for i, (column, name) in enumerate(bars):
        fig.add_bar(
            x=df["year"],
            y=df[column],
            name=name,
            marker_color=f"rgba(255, 255, 255, {0.30 - 0.06 * i:.2f})",
            marker_line_width=0,
            hovertemplate="%{y:,}",
        )
    fig.add_scatter(
        x=df["year"],
        y=df[rate],
        name=rate_name,
        yaxis="y2",
        **_line_style(df["year"], CATEGORICAL[0], width=2.5),
        hovertemplate=f"%{{y:{rate_format}}}",
    )
    return _year_ticks(fig, df["year"])


# Team view


def _above_500(years, wins, losses, name):
    """Winning percentage as bars rising above or falling below .500."""
    pct = wins / (wins + losses).where(wins + losses > 0)
    spread = max(float((pct - 0.5).abs().max()), 0.1) if pct.notna().any() else 0.5
    spread = min(0.5, round(spread + 0.05, 1))
    fig = _layout(
        showlegend=False,
        bargap=0.25,
        hovermode="closest",
        yaxis=dict(tickformat=".3f", range=[0.5 - spread - 0.02, 0.5 + spread + 0.02], nticks=7),
    )
    fig.add_bar(
        x=years,
        # A thin sliver keeps exactly-.500 seasons visible
        y=(pct - 0.5).where((pct - 0.5).abs() > 0.004, 0.004),
        base=0.5,
        name=name,
        marker_line_width=0,
        marker_color=[
            _hex_to_rgba(CATEGORICAL[0] if p >= 0.5 else CATEGORICAL[1], 0.85)
            for p in pct.fillna(0.5)
        ],
        customdata=list(zip(pct, wins, losses)),
        hovertemplate="%{x}: %{customdata[0]:.3f} (%{customdata[1]}–%{customdata[2]})<extra></extra>",
    )
    fig.add_hline(y=0.5, line=dict(color="rgba(255, 255, 255, 0.35)", width=1))
    return _year_ticks(fig, years)


def win_loss(seasons):
    return _above_500(seasons["year"], seasons["w"], seasons["l"], "Win %")


def team_batting(seasons):
    return _lines(
        seasons,
        [("slg", "Slugging"), ("babip", "BABIP"), ("avg", "Batting average")],
    )


def team_fielding(seasons):
    fig = _layout(yaxis_rangemode="tozero")
    for i, (column, name) in enumerate([("dp", "Double plays"), ("e", "Errors")]):
        fig.add_scatter(
            x=seasons["year"],
            y=seasons[column],
            name=name,
            **_line_style(seasons["year"], CATEGORICAL[0] if i == 0 else CATEGORICAL[1]),
            fill="tozeroy" if i == 0 else None,
            fillcolor=_hex_to_rgba(CATEGORICAL[0], 0.12),
            hovertemplate="%{y:,}",
        )
    return _year_ticks(fig, seasons["year"])


def strikeouts_to_walks(df, era):
    """K/BB ratio by season, with the marker area showing the ERA."""
    fig = _layout(showlegend=False, hovermode="closest")
    fig.add_scatter(
        x=df["year"],
        y=df["kbb"],
        mode="lines+markers",
        line=dict(color="rgba(255, 255, 255, 0.15)", width=1, shape="spline", smoothing=0.6),
        marker=dict(
            size=df[era].fillna(0),
            sizemode="area",
            sizeref=2 * max(df[era].max(), 1) / 14**2,
            sizemin=3,
            color=CATEGORICAL[0],
            opacity=0.85,
            line=dict(color=SURFACE, width=1.5),
        ),
        customdata=df[era],
        hovertemplate="K/BB %{y:.2f}<br>ERA %{customdata:.2f}<extra></extra>",
    )
    return _year_ticks(fig, df["year"])


def game_finishes(seasons):
    return _lines(
        seasons,
        [("cg_rate", "Complete games"), ("sho_rate", "Shutouts"), ("sv_rate", "Saves")],
        yformat=".0%",
    )


# Batting view


def on_base(df):
    return _bars_with_rate(
        df,
        [("h", "Hits"), ("bb", "Walks"), ("hbp", "HBP"), ("sf", "Sac flies")],
        "obp",
        "OBP",
    )


def slugging(df):
    return _bars_with_rate(
        df,
        [("single", "1B"), ("double", "2B"), ("triple", "3B"), ("hr", "HR")],
        "slg",
        "SLG",
    )


def ops(df):
    return _lines(df, [("ops", "OPS"), ("obp", "OBP"), ("slg", "SLG")])


# Pitching and fielding view


def whip(df):
    fig = _lines(df, [("whip", "WHIP")], yformat=".2f")
    fig.update_layout(showlegend=False)
    return fig


def win_pct(df):
    return _above_500(df["year"], df["w"], df["l"], "Win %")


def fielding_performance(df):
    return _bars_with_rate(
        df, [("po", "Putouts"), ("a", "Assists"), ("e", "Errors")], "fld", "FLD%"
    )
