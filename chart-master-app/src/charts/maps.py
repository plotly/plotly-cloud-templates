"""Geographic trace types: choropleth, choroplethmap, densitymap, scattergeo,
scattermap — plus geo-line, map-line and hexbin-map variants. These are the
current, MapLibre-based map traces — they need no Mapbox access token."""

import numpy as np
import plotly.graph_objects as go

from src import data
from src.theme import finalize, palette, scale

CATEGORY = "Maps"


def build_choropleth():
    d = data.choropleth_data()
    fig = go.Figure(
        go.Choropleth(
            locations=d["states"],
            z=d["values"],
            locationmode="USA-states",
            colorscale=scale("choropleth"),
            colorbar=dict(title="Density index", thickness=14, outlinewidth=0),
            marker_line_color="white",
            marker_line_width=0.75,
            zmin=0,
            zmax=100,
            hovertemplate="<b>%{location}</b><br>Index: %{z:.1f}<extra></extra>",
        )
    )
    fig.update_layout(
        geo=dict(
            scope="usa", projection=dict(type="albers usa"),
            showlakes=True, lakecolor="rgba(28,126,214,0.25)",
            showsubunits=True, subunitcolor="white",
            bgcolor="rgba(0,0,0,0)",
        )
    )
    return finalize(fig, "Choropleth — Synthetic Population Density Index by State", subtitle=f"'{scale('choropleth')}' colorscale · Albers USA projection")


def build_choroplethmap():
    d = data.choroplethmap_data()
    fig = go.Figure(
        go.Choroplethmap(
            geojson="https://raw.githubusercontent.com/PublicaMundi/MappingAPI/master/data/geojson/us-states.json",
            locations=d["states"],
            z=d["values"],
            featureidkey="id",
            colorscale=scale("choroplethmap"),
            marker_opacity=0.78,
            marker_line_width=0.75,
            marker_line_color="white",
            colorbar=dict(title="Unemployment %", thickness=14, outlinewidth=0),
            hovertemplate="<b>%{location}</b><br>%{z:.1f}%% unemployment<extra></extra>",
        )
    )
    fig.update_layout(
        map=dict(style="carto-positron", zoom=3, center=dict(lat=38, lon=-96)),
        margin=dict(l=0, r=0, t=60, b=0),
    )
    return finalize(fig, "Choroplethmap — Synthetic Unemployment Rate (MapLibre)", subtitle=f"'{scale('choroplethmap')}' colorscale on a light carto basemap")


def build_densitymap():
    d = data.densitymap_data()
    fig = go.Figure(
        go.Densitymap(
            lat=d["lat"], lon=d["lon"], z=d["magnitude"],
            radius=16,
            colorscale=scale("densitymap"),
            opacity=0.85,
            colorbar=dict(title="Magnitude", thickness=14, outlinewidth=0),
            hovertemplate="Magnitude: %{z:.1f}<extra></extra>",
        )
    )
    fig.update_layout(
        map=dict(style="carto-darkmatter", zoom=3, center=dict(lat=39, lon=-100)),
        margin=dict(l=0, r=0, t=60, b=0),
    )
    return finalize(fig, "Densitymap — Simulated Seismic Event Density (MapLibre)", subtitle=f"'{scale('densitymap')}' colorscale on a dark basemap · 4 epicenter clusters")


def _haversine(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dl = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


def build_scattergeo():
    d = data.scattergeo_data()
    colors = palette("aurora")
    fig = go.Figure()
    hub_lat, hub_lon = d["cities"][d["hub"]]
    dists = {c: _haversine(hub_lat, hub_lon, *d["cities"][c]) for c in d["routes"]}
    for i, city in enumerate(d["routes"]):
        lat, lon = d["cities"][city]
        fig.add_trace(
            go.Scattergeo(
                lat=[hub_lat, lat], lon=[hub_lon, lon],
                mode="lines",
                line=dict(width=2, color=colors[i % len(colors)]),
                opacity=0.75,
                name=f"{city} ({dists[city]:,.0f} km)",
                hoverinfo="name",
            )
        )
    lats = [v[0] for v in d["cities"].values()]
    lons = [v[1] for v in d["cities"].values()]
    sizes = [16 if c == d["hub"] else 10 for c in d["cities"]]
    fig.add_trace(
        go.Scattergeo(
            lat=lats, lon=lons,
            mode="markers+text",
            text=list(d["cities"].keys()),
            textposition="top center",
            textfont=dict(size=10, color="#343a40"),
            marker=dict(size=sizes, color="#ffd166", line=dict(width=1.5, color="#343a40"), symbol="circle"),
            name="Cities",
            showlegend=False,
        )
    )
    fig.update_layout(
        geo=dict(
            projection=dict(type="orthographic", rotation=dict(lon=-40, lat=20)),
            showland=True, landcolor="rgba(148,163,184,0.25)",
            showocean=True, oceancolor="rgba(28,126,214,0.1)",
            showcountries=True, countrycolor="rgba(148,163,184,0.4)",
            bgcolor="rgba(0,0,0,0)",
        ),
        legend=dict(orientation="h", y=-0.05, font=dict(size=10)),
    )
    return finalize(fig, "Scattergeo — Synthetic Flight Routes from New York", subtitle="Great-circle-style routes colored individually, labeled with haversine distance", height=560)


def build_scattermap():
    d = data.scattermap_data()
    fig = go.Figure(
        go.Scattermap(
            lat=d["lat"], lon=d["lon"],
            mode="markers",
            marker=dict(
                size=d["rating"] * 7,
                color=d["rating"],
                colorscale=scale("scattermap"),
                showscale=True,
                colorbar=dict(title="Rating", thickness=14, outlinewidth=0),
                opacity=0.88,
            ),
            text=[f"Rating {r:.1f}★" for r in d["rating"]],
            hovertemplate="%{text}<extra></extra>",
        )
    )
    fig.update_layout(
        map=dict(style="open-street-map", zoom=12.5, center=dict(lat=40.73, lon=-73.99)),
        margin=dict(l=0, r=0, t=60, b=0),
    )
    fig.update_layout(showlegend=False)
    return finalize(fig, "Scattermap — Synthetic Coffee Shop Ratings (MapLibre)", subtitle=f"'{scale('scattermap')}' colorscale · marker size and color both encode rating")


def build_line_geo():
    d = data.line_geo_data()
    colors = palette("ember")
    max_teu = max(d["teu"].values())
    fig = go.Figure()
    for i, (lane, stops) in enumerate(d["lanes"].items()):
        lat, lon = zip(*stops)
        teu = d["teu"][lane]
        fig.add_trace(
            go.Scattergeo(
                lat=lat, lon=lon, name=f"{lane} · {teu}M TEU",
                mode="lines+markers",
                line=dict(width=1.5 + 5 * teu / max_teu, color=colors[i]),
                marker=dict(size=5, color=colors[i], line=dict(width=1, color="white")),
                opacity=0.85,
                hovertemplate="<b>" + lane + "</b><br>(%{lat:.1f}°, %{lon:.1f}°)<extra></extra>",
            )
        )
    fig.update_layout(
        geo=dict(
            projection=dict(type="natural earth"),
            showland=True, landcolor="rgba(148,163,184,0.3)",
            showocean=True, oceancolor="rgba(12,133,153,0.12)",
            showcountries=True, countrycolor="rgba(148,163,184,0.45)",
            showframe=False, bgcolor="rgba(0,0,0,0)",
        ),
        legend=dict(orientation="h", y=-0.05, font=dict(size=10)),
        margin=dict(l=0, r=0, t=70, b=0),
    )
    return finalize(fig, "Geo Line — Synthetic Container Shipping Lanes", subtitle="Multi-waypoint scattergeo polylines · width scaled by annual volume · natural-earth projection", height=520)


def build_line_map():
    d = data.line_map_data()
    fig = go.Figure()
    fig.add_trace(
        go.Scattermap(
            lat=d["lat"], lon=d["lon"], mode="lines", name="Route",
            line=dict(width=5, color="rgba(33,37,41,0.55)"), hoverinfo="skip", showlegend=False,
        )
    )
    fig.add_trace(
        go.Scattermap(
            lat=d["lat"], lon=d["lon"], mode="markers", name="Pace",
            marker=dict(size=7, color=d["pace"], colorscale=scale("line_map"), reversescale=True,
                        colorbar=dict(title="min/km", thickness=14, outlinewidth=0)),
            customdata=np.stack([d["km"], d["pace"], d["elevation"]], axis=1),
            hovertemplate="km %{customdata[0]:.1f}<br>pace %{customdata[1]:.2f} min/km<br>elev %{customdata[2]:.0f} m<extra></extra>",
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scattermap(
            lat=[d["lat"][0]], lon=[d["lon"][0]], mode="markers+text", text=["Start / finish"], textposition="top right",
            marker=dict(size=14, color="#2f9e44"), showlegend=False, hoverinfo="skip",
        )
    )
    fig.update_layout(
        map=dict(style="carto-positron", zoom=11.6, center=dict(lat=float(d["lat"].mean()), lon=float(d["lon"].mean()))),
        margin=dict(l=0, r=0, t=60, b=0),
    )
    return finalize(fig, f"Map Line — {d['km'][-1]:.1f} km Running Loop through Paris (MapLibre)", subtitle=f"scattermap line + pace-colored markers ('{scale('line_map')}') · no token needed", height=520)


def build_hexbin_map():
    d = data.hexbin_map_data()
    fig = go.Figure(
        go.Choroplethmap(
            geojson=d["geojson"], locations=d["ids"], z=d["counts"],
            colorscale=scale("hexbin_map"), marker=dict(opacity=0.72, line=dict(width=0.6, color="white")),
            colorbar=dict(title="Trips", thickness=14, outlinewidth=0),
            hovertemplate="%{z} trip starts<extra></extra>",
        )
    )
    fig.update_layout(
        map=dict(style="carto-positron", zoom=11.2, center=dict(lat=51.515, lon=-0.12)),
        margin=dict(l=0, r=0, t=60, b=0),
    )
    return finalize(fig, f"Hexbin Map — {d['n_points']:,} Synthetic Bike-Share Trip Starts, London", subtitle=f"Numpy hex-binning → GeoJSON hexagons on a choroplethmap (figure_factory.create_hexbin_map-style) · '{scale('hexbin_map')}'", height=520)


CHARTS = [
    dict(id="choropleth", title="Choropleth", category=CATEGORY, trace_type="choropleth", build=build_choropleth,
         description="US-states choropleth of a synthetic population density index in Sunsetdark tones."),
    dict(id="choroplethmap", title="Choropleth Map", category=CATEGORY, trace_type="choroplethmap",
         build=build_choroplethmap,
         description="MapLibre choropleth of a synthetic unemployment rate by state, rendered in Plasma."),
    dict(id="densitymap", title="Density Map", category=CATEGORY, trace_type="densitymap", build=build_densitymap,
         description="Turbo-colored kernel density heatmap of simulated seismic events on a dark MapLibre basemap."),
    dict(id="scattergeo", title="Geo Scatter", category=CATEGORY, trace_type="scattergeo", build=build_scattergeo,
         description="Orthographic globe with rainbow-colored synthetic flight routes radiating from New York, each labeled by distance."),
    dict(id="scattermap", title="Map Scatter", category=CATEGORY, trace_type="scattermap", build=build_scattermap,
         description="Street-level MapLibre scatter of synthetic coffee shop ratings, size- and color-encoded together."),
    dict(id="line_geo", title="Geo Line Chart", category=CATEGORY, trace_type="scattergeo", build=build_line_geo,
         description="Variant · Multi-stop container shipping lanes drawn as scattergeo polylines, with line width scaled by annual volume."),
    dict(id="line_map", title="Map Line / Route", category=CATEGORY, trace_type="scattermap", build=build_line_map,
         description="Variant · A running loop on a MapLibre tile map, with markers along the route colored by pace."),
    dict(id="hexbin_map", title="Hexbin Map", category=CATEGORY, trace_type="choroplethmap", build=build_hexbin_map,
         description="Variant · Bike-share trip starts aggregated into numpy-built hexagons and drawn as a choroplethmap."),
]
