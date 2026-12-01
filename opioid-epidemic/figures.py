"""Plotly figures. Every function takes `scheme` ("light" | "dark")."""

import plotly.graph_objects as go

import data
from theme import BAND_COLORS, CATEGORICAL, INK, MAP_STYLE, N_BANDS, template

MAP_HOVER = (
    "<b>%{customdata[0]}</b><br>"
    "Est. age-adjusted rate: <b>%{customdata[1]}</b> per 100k<br>"
    "Population: %{customdata[2]:,.0f}<br>"
    "Reported deaths: %{customdata[3]}"
    "<extra></extra>"
)


def _discrete_scale(colors):
    scale = []
    for i, c in enumerate(colors):
        scale += [[i / N_BANDS, c], [(i + 1) / N_BANDS, c]]
    return scale


def empty(message, scheme):
    fig = go.Figure(layout=dict(template=template(scheme)))
    fig.update_layout(
        xaxis_visible=False, yaxis_visible=False,
        annotations=[dict(text=message, showarrow=False, x=0.5, y=0.5, xref="paper", yref="paper",
                          font=dict(size=13, color=INK[scheme]["muted"]))],
    )
    return fig


# ---------------------------------------------------------------------------
# Map
# ---------------------------------------------------------------------------

def map_fips(state):
    """Fixed county order for the map trace, so a year change can patch z in place."""
    df = data.COUNTIES if not state else data.COUNTIES[data.COUNTIES["state"] == state]
    return df["fips"].tolist()


def map_arrays(year, state):
    fips = map_fips(state)
    df = data.year_frame(year, state).set_index("fips").reindex(fips)
    deaths = df["deaths"].map(lambda v: "suppressed (<10)" if v != v else f"{v:,.0f}")
    names = [data.COUNTY_NAME[f] for f in fips]
    customdata = list(zip(names, df["rate_range"].fillna("n/a"), df["population"].fillna(0), deaths))
    z = [None if b != b else int(b) for b in df["band"]]
    return z, customdata


def selected_points(fips_order, selected):
    if not selected:
        return None
    pos = {f: i for i, f in enumerate(fips_order)}
    return [pos[f] for f in selected if f in pos]


def outline(fips_order, selected, scheme):
    """County borders: hairline in the surface color, a bold ink ring on selected counties."""
    ink = INK[scheme]
    chosen = set(selected or [])
    return dict(
        width=[2.2 if f in chosen else 0.3 for f in fips_order],
        color=[ink["text"] if f in chosen else ink["surface"] for f in fips_order],
    )


def map_figure(year, state, scheme, selected, geojson_url):
    fips = map_fips(state)
    z, customdata = map_arrays(year, state)
    ink = INK[scheme]
    view = data.state_view(state)
    tick_idx = [0, 3, 6, 9, 12, 15]
    fig = go.Figure(
        go.Choroplethmap(
            geojson=geojson_url,
            featureidkey="id",
            locations=fips,
            z=z,
            zmin=-0.5,
            zmax=N_BANDS - 0.5,
            colorscale=_discrete_scale(BAND_COLORS[scheme]),
            marker=dict(line=outline(fips, selected, scheme), opacity=0.95),
            selectedpoints=selected_points(fips, selected),
            selected=dict(marker=dict(opacity=1)),
            unselected=dict(marker=dict(opacity=0.6)),
            customdata=customdata,
            hovertemplate=MAP_HOVER,
            colorbar=dict(
                title=dict(text="Deaths per<br>100k", font=dict(size=11, color=ink["muted"])),
                tickvals=tick_idx,
                ticktext=[data.BANDS[i] for i in tick_idx],
                tickfont=dict(size=10, color=ink["muted"]),
                thickness=10, len=0.6, x=0.995, xanchor="right", y=0.5,
                bgcolor="rgba(0,0,0,0)", outlinewidth=0,
            ),
        ),
        layout=dict(
            template=template(scheme),
            map=dict(style=MAP_STYLE[scheme], **view),
            margin=dict(l=0, r=0, t=0, b=0),
            uirevision=f"{state or 'US'}",
            clickmode="event",
            dragmode="lasso",
        ),
    )
    return fig


# ---------------------------------------------------------------------------
# Selected-county charts
# ---------------------------------------------------------------------------

def _year_marker(fig, year, scheme):
    fig.add_vline(x=year, line=dict(color=INK[scheme]["muted"], width=1, dash="dot"))


def trend_figure(fips_list, metric, year, scheme):
    if not fips_list:
        return empty("Click counties on the map to compare them here", scheme)
    df = data.selection(fips_list)
    colors = CATEGORICAL[scheme]
    fig = go.Figure(layout=dict(template=template(scheme)))
    for i, f in enumerate(fips_list[:8]):
        d = df[df["fips"] == f]
        name = data.COUNTY_NAME[f]
        if metric == "deaths":
            y, hover = d["deaths"], "%{y:,.0f} deaths"
        else:
            y, hover = d["mid"], "%{customdata} per 100k"
        fig.add_scatter(
            x=d["year"], y=y, name=name, mode="lines+markers",
            line=dict(width=2, color=colors[i]),
            marker=dict(size=8, color=colors[i], line=dict(width=2, color=INK[scheme]["surface"])),
            customdata=d["rate_range"],
            hovertemplate=f"<b>{name}</b><br>%{{x}}: {hover}<extra></extra>",
        )
    _year_marker(fig, year, scheme)
    fig.update_layout(
        hovermode="closest",
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, xanchor="left"),
        margin=dict(l=8, r=8, t=8, b=8),
        yaxis=dict(rangemode="tozero", automargin=True,
                   title="Reported deaths" if metric == "deaths" else "Rate per 100k (midpoint)"),
        xaxis=dict(dtick=2, range=[data.YEARS[0] - 0.5, (2016 if metric == "deaths" else data.YEARS[-1]) + 0.5]),
    )
    return fig


def compare_figure(fips_list, year, state, scheme):
    if not fips_list:
        return empty("Click counties on the map to compare them here", scheme)
    df = data.year_frame(year).set_index("fips").reindex(fips_list[:8]).dropna(subset=["band"])
    colors = {f: CATEGORICAL[scheme][i] for i, f in enumerate(fips_list[:8])}
    df = df.sort_values("mid")
    names = [data.COUNTY_NAME[f] for f in df.index]
    fig = go.Figure(layout=dict(template=template(scheme)))
    fig.add_bar(
        y=names, x=df["high"] - df["low"], base=df["low"], orientation="h",
        marker=dict(color=[colors[f] for f in df.index], cornerradius=4),
        text=df["rate_range"], textposition="outside", cliponaxis=False,
        textfont=dict(color=INK[scheme]["text"], size=11),
        customdata=df["rate_range"],
        hovertemplate="<b>%{y}</b><br>%{customdata} per 100k<extra></extra>",
        width=0.55,
    )
    avg = data.summary(year, state)["weighted"]
    fig.add_vline(x=avg, line=dict(color=INK[scheme]["muted"], width=1, dash="dash"),
                  annotation=dict(text=f"{data.STATE_NAMES.get(state, 'US')} avg ≈ {avg:.1f}",
                                  font=dict(size=11, color=INK[scheme]["muted"])),
                  annotation_position="top")
    fig.update_layout(
        showlegend=False, bargap=0.4,
        margin=dict(l=8, r=48, t=28, b=8),
        xaxis=dict(range=[0, 36], automargin=True, title=f"Est. age-adjusted rate per 100k, {year}"),
        yaxis=dict(automargin=True),
    )
    return fig


GROUPS = [
    ("Under 10", 0, 4),
    ("10–20", 5, 9),
    ("20–30", 10, 14),
    ("Over 30", 15, 15),
]


def bands_figure(state, year, scheme):
    shares = data.band_shares(state)
    ramp = BAND_COLORS[scheme]
    fig = go.Figure(layout=dict(template=template(scheme)))
    for name, lo, hi in GROUPS:
        y = shares.loc[:, lo:hi].sum(axis=1)
        fig.add_scatter(
            x=shares.index, y=y, name=name, stackgroup="one", mode="lines",
            line=dict(width=0.5, color=INK[scheme]["surface"]),
            fillcolor=ramp[(lo + hi) // 2 if hi < 15 else 15],
            hovertemplate=f"{name} per 100k: %{{y:.0%}}<extra></extra>",
        )
    _year_marker(fig, year, scheme)
    fig.update_layout(
        hovermode="x unified",
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, xanchor="left", traceorder="normal",
                    title=dict(text="Deaths per 100k  ")),
        margin=dict(l=8, r=8, t=8, b=8),
        yaxis=dict(tickformat=".0%", range=[0, 1], title="Share of counties", automargin=True),
        xaxis=dict(dtick=2, range=[data.YEARS[0], data.YEARS[-1]]),
    )
    return fig
