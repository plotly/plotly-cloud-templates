"""Figure builders. Each takes the wells in view and the selected well IDs
(a set, or None when nothing is selected) and returns a plotly Figure."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from data import GAS_RANGE, YEAR_RANGE, production, wells
from rock_types import ROCK_TYPES
from theme import (
    ACCENT,
    BASE_LAYOUT,
    FORMATION_GROUPS,
    GRID,
    MUTED,
    OTHER_COLOR,
    ROCK_TYPE_FILLS,
    SEQUENTIAL,
    SURFACE,
    formation_color,
)
from theme import TEXT as TEXT_COLOR

COLOR_MODES = {"formation": "Formation", "gas": "Lifetime gas", "year": "Completion year"}
GAS_TICKS = [1, 10, 100, 1000]

MAP_CENTER = dict(lat=wells["lat"].mean(), lon=wells["lon"].mean())
UNSELECTED = dict(marker=dict(opacity=0.15))
LEGEND = dict(
    orientation="h",
    x=0,
    y=1,
    yanchor="bottom",
    title=None,
    font=dict(size=11),
    bgcolor="rgba(0,0,0,0)",
)


def empty_figure(message="No wells match the current filters"):
    fig = go.Figure(layout=BASE_LAYOUT)
    fig.add_annotation(
        text=message, showarrow=False, font=dict(color=MUTED, size=13)
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def _selected_points(group_df, selected):
    if selected is None:
        return None
    return np.flatnonzero(group_df["well_id"].isin(selected)).tolist()


def _groups(dff):
    for group in FORMATION_GROUPS:
        group_df = dff[dff["group"] == group]
        if not group_df.empty:
            yield group, group_df


CUSTOMDATA = ["well_id", "formation", "operator", "lithofacies", "cum_mmcf", "completed"]
HOVER = (
    "<b>Well %{customdata[0]}</b> · %{customdata[1]}<br>"
    "%{customdata[3]}<br>"
    "%{customdata[4]:,.1f} MMcf lifetime · completed %{customdata[5]}"
)


def _colorbar(color_by, **overrides):
    bar = dict(
        thickness=10,
        outlinewidth=0,
        len=0.6,
        tickfont=dict(color=MUTED, size=10),
        title=dict(
            text="MMcf" if color_by == "gas" else "Year",
            font=dict(color=MUTED, size=11),
        ),
    )
    if color_by == "gas":
        bar.update(tickvals=np.log10(GAS_TICKS), ticktext=[f"{t:,}" for t in GAS_TICKS])
    return dict(bar, **overrides)


def _well_marker_traces(dff, selected, trace_type, coords, marker, colorbar, **trace_kw):
    """Well marker traces, either one per formation group (color_by="formation")
    or one continuous-color trace. Wells with no value for the color fall back
    to a neutral "Unknown" trace so they never disappear."""
    color_by = trace_kw.pop("color_by")
    if color_by == "formation":
        parts = [
            (group, g, dict(marker, color=formation_color(group)), True)
            for group, g in _groups(dff)
        ]
    else:
        values = (
            np.log10(dff["cum_mmcf"].clip(lower=0.1))
            if color_by == "gas"
            else dff["completed"].astype(float)
        )
        cmin, cmax = GAS_RANGE if color_by == "gas" else YEAR_RANGE
        known = values.notna()
        parts = [
            (
                COLOR_MODES[color_by],
                dff[known],
                dict(
                    marker,
                    color=values[known],
                    colorscale=SEQUENTIAL,
                    cmin=cmin,
                    cmax=cmax,
                    colorbar=colorbar,
                ),
                False,
            )
        ]
        if (~known).any():
            parts.append(("Unknown", dff[~known], dict(marker, color=OTHER_COLOR), False))

    traces = []
    for name, g, mk, legend in parts:
        if g.empty:
            continue
        if callable(mk.get("size")):
            mk = dict(mk, size=mk["size"](g))
        traces.append(
            trace_type(
                **coords(g),
                mode="markers",
                name=name,
                marker=mk,
                showlegend=legend,
                customdata=g[CUSTOMDATA],
                hovertemplate=HOVER + "<extra></extra>",
                selectedpoints=_selected_points(g, selected),
                unselected=UNSELECTED,
                **trace_kw,
            )
        )
    return traces


def _gas_size(g):
    """Marker area scales with lifetime gas, so big producers stand out."""
    max_gas = wells["cum_mmcf"].max()
    return 5 + 15 * np.sqrt(g["cum_mmcf"] / max_gas)


def well_map(dff, selected, color_by="formation"):
    if dff.empty:
        return empty_figure()

    fig = go.Figure(
        _well_marker_traces(
            dff,
            selected,
            go.Scattermap,
            lambda g: dict(lat=g["lat"], lon=g["lon"]),
            dict(size=_gas_size, opacity=0.85),
            _colorbar(color_by, x=0.99, xanchor="right", y=0.5, bgcolor="rgba(255,255,255,0.85)"),
            color_by=color_by,
        )
    )
    fig.update_layout(
        BASE_LAYOUT,
        map=dict(style="carto-positron", center=MAP_CENTER, zoom=7.5),
        margin=dict(l=0, r=0, t=0, b=0),
        legend=dict(LEGEND, y=0.99, yanchor="top", x=0.01, bgcolor="rgba(255,255,255,0.85)"),
        dragmode="lasso",
        clickmode="event+select",
        uirevision="well-map",
    )
    return fig


def _rock_type_traces(visible):
    traces = []
    for name, family, vertices in ROCK_TYPES:
        quartz, carbonate, clay = zip(*vertices)
        traces.append(
            go.Scatterternary(
                a=quartz,
                b=carbonate,
                c=clay,
                mode="lines",
                fill="toself",
                fillcolor=ROCK_TYPE_FILLS[family],
                line=dict(color=SURFACE, width=1.5),
                name=name,
                hoveron="fills",
                hoverinfo="name",
                showlegend=False,
                visible=visible,
            )
        )
        traces.append(
            go.Scatterternary(
                a=[np.mean(quartz)],
                b=[np.mean(carbonate)],
                c=[np.mean(clay)],
                mode="text",
                text=[name.replace(" ", "<br>")],
                textfont=dict(size=8, color=MUTED),
                cliponaxis=False,
                hoverinfo="skip",
                showlegend=False,
                visible=visible,
            )
        )
    return traces


def ternary(dff, selected, show_wells=True, show_rock_types=True, color_by="formation"):
    fig = go.Figure(_rock_type_traces(show_rock_types))
    fig.add_traces(
        _well_marker_traces(
            dff,
            selected,
            go.Scatterternary,
            lambda g: dict(a=g["Quartz"], b=g["Carbonate"], c=g["Clay"]),
            dict(size=9, line=dict(color=SURFACE, width=1)),
            _colorbar(color_by, x=1.0, xanchor="left"),
            color_by=color_by,
            visible=show_wells,
        )
    )
    # Composition belongs in the ternary hover, not the map's
    fig.update_traces(
        selector=dict(mode="markers"),
        hovertemplate=HOVER
        + "<br>Quartz %{a:.0f}% · Carbonate %{b:.0f}% · Clay %{c:.0f}%<extra></extra>",
    )

    axis = dict(
        min=0,
        linewidth=1,
        linecolor=GRID,
        gridcolor=GRID,
        ticks="outside",
        tickcolor=GRID,
        tickfont=dict(color=MUTED, size=10),
    )
    fig.update_layout(
        BASE_LAYOUT,
        ternary=dict(
            sum=100,
            bgcolor="rgba(0,0,0,0)",
            aaxis=dict(axis, title=dict(text="Quartz")),
            baxis=dict(axis, title=dict(text="Carbonate")),
            caxis=dict(axis, title=dict(text="Clay")),
        ),
        margin=dict(l=40, r=40, t=28, b=44),
        showlegend=False,
        dragmode="lasso",
        clickmode="event+select",
        uirevision="ternary",
    )
    return fig


def formation_bar(dff, selected):
    if dff.empty:
        return empty_figure()

    counts = dff["formation"].value_counts(ascending=True)
    group_of = dff.drop_duplicates("formation").set_index("formation")["group"]
    colors = [formation_color(group_of[f]) for f in counts.index]

    fig = go.Figure()
    hover = "<b>%{y}</b><br>%{x} wells<extra></extra>"
    if selected is None:
        fig.add_trace(
            go.Bar(
                x=counts.values,
                y=counts.index,
                orientation="h",
                marker_color=colors,
                text=counts.values,
                hovertemplate=hover,
            )
        )
    else:
        in_selection = (
            dff[dff["well_id"].isin(selected)]["formation"]
            .value_counts()
            .reindex(counts.index, fill_value=0)
        )
        fig.add_trace(
            go.Bar(
                x=counts.values,
                y=counts.index,
                orientation="h",
                marker_color=GRID,
                name="In view",
                hovertemplate=hover,
            )
        )
        fig.add_trace(
            go.Bar(
                x=in_selection.values,
                y=counts.index,
                orientation="h",
                marker_color=colors,
                name="Selected",
                text=[
                    f"{s} of {t}" if s else ""
                    for s, t in zip(in_selection.values, counts.values)
                ],
                hovertemplate="<b>%{y}</b><br>%{x} selected<extra></extra>",
            )
        )

    fig.update_traces(textposition="outside", cliponaxis=False, textfont_color=MUTED)
    fig.update_layout(
        BASE_LAYOUT,
        barmode="overlay",
        barcornerradius=4,
        bargap=0.35,
        showlegend=False,
        margin=dict(l=8, r=56, t=4, b=32),
        xaxis=dict(title="Wells", gridcolor=GRID, zeroline=False),
        yaxis=dict(ticks="", ticksuffix="  ", automargin=True),
        dragmode=False,
        clickmode="event",
        uirevision="formation-bar",
    )
    return fig


def lithofacies_gas(dff, selected):
    """Lifetime gas of every well, one row per lithofacies, sorted by median.
    Answers the question the ternary raises: does rock type predict output?

    Each row: a light band for the middle 50% of wells, the wells as dots, and
    one dark median tick. Median values sit in their own column on the right
    so they never collide with the dots."""
    if dff.empty:
        return empty_figure()

    gas = dff.assign(cum_mmcf=dff["cum_mmcf"].clip(lower=0.1))
    stats = gas.groupby("lithofacies")["cum_mmcf"].agg(
        median="median",
        size="size",
        q1=lambda v: v.quantile(0.25),
        q3=lambda v: v.quantile(0.75),
    )
    stats = stats.sort_values("median")
    overall = gas["cum_mmcf"].median()
    MEDIAN_INK = "#0D366B"

    fig = go.Figure()
    # Interquartile bands, drawn first so they sit behind the dots
    for name, row in stats.iterrows():
        fig.add_trace(
            go.Scatter(
                x=[row["q1"], row["q3"]],
                y=[name, name],
                mode="lines",
                line=dict(color="rgba(42,120,214,0.16)", width=14),
                hovertemplate=f"<b>{name}</b><br>Middle 50%: "
                f"{row['q1']:,.0f}–{row['q3']:,.0f} MMcf<extra></extra>",
                showlegend=False,
            )
        )
    # Wells as jittered dots (a Box trace with the box itself hidden)
    for name in stats.index:
        g = gas[gas["lithofacies"] == name]
        fig.add_trace(
            go.Box(
                x=g["cum_mmcf"],
                y=[name] * len(g),
                orientation="h",
                name=name,
                boxpoints="all",
                jitter=0.5,
                pointpos=0,
                line=dict(width=0),
                fillcolor="rgba(0,0,0,0)",
                marker=dict(color=ACCENT, size=5, opacity=0.5),
                customdata=g[CUSTOMDATA],
                hovertemplate=HOVER + "<extra></extra>",
                hoveron="points",
                selectedpoints=_selected_points(g, selected),
                selected=dict(marker=dict(opacity=0.9)),
                unselected=dict(marker=dict(opacity=0.08)),
                showlegend=False,
            )
        )
    fig.add_trace(
        go.Scatter(
            x=stats["median"],
            y=stats.index,
            mode="markers",
            marker=dict(symbol="line-ns", size=18, line=dict(width=3, color=MEDIAN_INK)),
            customdata=stats["size"],
            hovertemplate="<b>%{y}</b><br>Median %{x:,.0f} MMcf · %{customdata} wells"
            "<extra></extra>",
            showlegend=False,
        )
    )
    fig.add_vline(x=overall, line=dict(color=MUTED, width=1, dash="dot"))

    # Right-hand column: header plus one median value per row.
    # Annotations on a log axis are positioned in log10 units.
    annotations = [
        dict(
            x=np.log10(overall), y=1, xref="x", yref="paper", yanchor="bottom",
            text=f"All wells {overall:,.0f}", font=dict(size=10, color=MUTED),
        ),
        dict(
            x=1.01, y=1, xref="paper", yref="paper", xanchor="left", yanchor="bottom",
            text="Median", font=dict(size=10, color=MUTED),
        ),
    ] + [
        dict(
            x=1.01, y=name, xref="paper", yref="y", xanchor="left",
            text=f"<b>{row['median']:,.0f}</b>",
            font=dict(size=11, color=MEDIAN_INK if row["median"] >= overall else MUTED),
        )
        for name, row in stats.iterrows()
    ]
    fig.update_layout(
        BASE_LAYOUT,
        annotations=[dict(a, showarrow=False) for a in annotations],
        margin=dict(l=8, r=56, t=24, b=32),
        xaxis=dict(
            title="Lifetime gas per well (MMcf, log scale)",
            type="log",
            range=[-1.15, np.log10(gas["cum_mmcf"].max()) + 0.15],
            tickvals=[0.1, *GAS_TICKS],
            ticktext=["0.1", *[f"{t:,}" for t in GAS_TICKS]],
            gridcolor=GRID,
            zeroline=False,
        ),
        yaxis=dict(
            categoryorder="array",
            categoryarray=list(stats.index),
            tickvals=list(stats.index),
            ticktext=[f"{n} ({c})" for n, c in zip(stats.index, stats["size"])],
            ticks="",
            ticksuffix="  ",
            showgrid=False,
            automargin=True,
        ),
        dragmode=False,
        clickmode="event",
        hovermode="closest",
        uirevision="lithofacies",
    )
    return fig


def well_sparkline(well_id):
    """Annual production of one well, for the spotlight panel."""
    prod = production[(production["well_id"] == well_id) & (production["mcf"] > 0)]
    prod = prod.sort_values("Year")
    if prod.empty:
        return empty_figure("No production reported")
    peak = prod.loc[prod["mcf"].idxmax()]
    fig = go.Figure(
        go.Scatter(
            x=prod["Year"],
            y=prod["mcf"],
            mode="lines",
            line=dict(color=ACCENT, width=2, shape="spline", smoothing=0.6),
            fill="tozeroy",
            fillcolor="rgba(42,120,214,0.12)",
            hovertemplate="%{x}: %{y:,.0f} Mcf<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[peak["Year"]],
            y=[peak["mcf"]],
            mode="markers+text",
            marker=dict(color=ACCENT, size=7, line=dict(color=SURFACE, width=2)),
            text=[f"peak {peak['mcf'] / 1000:,.0f}k"],
            textposition="top center",
            textfont=dict(size=10, color=MUTED),
            hoverinfo="skip",
            cliponaxis=False,
        )
    )
    fig.update_layout(
        BASE_LAYOUT,
        showlegend=False,
        margin=dict(l=4, r=4, t=18, b=20),
        xaxis=dict(showgrid=False, tickfont=dict(size=10), nticks=5),
        yaxis=dict(visible=False, rangemode="tozero"),
        hovermode="x",
    )
    return fig


def production_lines(dff, selected, year=None):
    well_ids = dff["well_id"] if selected is None else dff["well_id"][dff["well_id"].isin(selected)]
    if well_ids.empty:
        return empty_figure()

    prod = production[production["well_id"].isin(well_ids) & (production["mcf"] > 0)]
    prod = prod.merge(dff[["well_id", "group", "formation"]], on="well_id")
    few_wells = prod["well_id"].nunique() <= 12

    fig = go.Figure()
    for group in FORMATION_GROUPS:
        g = prod[prod["group"] == group].sort_values(["well_id", "Year"])
        if g.empty:
            continue
        color = formation_color(group)
        # One trace per formation group; a blank row between wells breaks the line
        breaks = g.drop_duplicates("well_id", keep="last").assign(Year=None, mcf=None)
        lines = pd.concat([g, breaks]).sort_values(
            ["well_id", "Year"], na_position="last"
        )
        fig.add_trace(
            go.Scatter(
                x=lines["Year"],
                y=lines["mcf"],
                mode="lines",
                name=group,
                legendgroup=group,
                showlegend=few_wells,
                line=dict(color=color, width=2 if few_wells else 1),
                opacity=1 if few_wells else 0.18,
                customdata=lines[["well_id", "formation"]],
                hovertemplate="<b>Well %{customdata[0]}</b> · %{customdata[1]}<br>"
                "%{x}: %{y:,.0f} Mcf<extra></extra>",
                connectgaps=False,
            )
        )
        if not few_wells:
            # Median across wells, only for years with enough wells to mean something
            by_year = g.groupby("Year")["mcf"].agg(["median", "size"])
            by_year = by_year[by_year["size"] >= 3]
            fig.add_trace(
                go.Scatter(
                    x=by_year.index,
                    y=by_year["median"],
                    mode="lines",
                    name=group,
                    legendgroup=group,
                    line=dict(color=color, width=2.5),
                    customdata=by_year["size"],
                    hovertemplate=f"<b>{group} median</b><br>"
                    "%{x}: %{y:,.0f} Mcf · %{customdata} wells<extra></extra>",
                )
            )
    fig.update_layout(
        BASE_LAYOUT,
        legend=LEGEND,
        margin=dict(l=8, r=8, t=24, b=32),
        xaxis=dict(title="Year", gridcolor=GRID, zeroline=False),
        yaxis=dict(
            title="Gas production (Mcf/yr)",
            type="log",
            dtick=1,
            tickformat="~s",
            gridcolor=GRID,
            zeroline=False,
            automargin=True,
        ),
        hovermode="closest",
        uirevision="production",
    )
    if year is not None:
        # Timeline playhead
        fig.add_vline(x=year, line=dict(color=TEXT_COLOR, width=1.5))
        fig.add_annotation(
            x=year, y=1, yref="paper", yanchor="bottom", text=f"<b>{year}</b>",
            showarrow=False, font=dict(size=11, color=TEXT_COLOR),
        )
    return fig
