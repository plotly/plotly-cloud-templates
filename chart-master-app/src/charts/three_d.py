"""3D & volumetric trace types: scatter3d, surface, mesh3d, cone, streamtube,
isosurface, volume — plus 3D-line and trisurf variants."""

import plotly.graph_objects as go

from src import data
from src.theme import finalize, palette, scale

CATEGORY = "3D & Volumetric"

SCENE_LAYOUT = dict(
    xaxis=dict(backgroundcolor="rgba(0,0,0,0)", gridcolor="rgba(148,163,184,0.25)"),
    yaxis=dict(backgroundcolor="rgba(0,0,0,0)", gridcolor="rgba(148,163,184,0.25)"),
    zaxis=dict(backgroundcolor="rgba(0,0,0,0)", gridcolor="rgba(148,163,184,0.25)"),
    camera=dict(eye=dict(x=1.6, y=1.6, z=1.1)),
)


def build_scatter3d():
    d = data.scatter3d_data()
    c_carbon, c_hydro, c_oxy = palette("berry")[3], "#00f5d4", "#ff073a"
    fig = go.Figure()
    fig.add_trace(
        go.Scatter3d(
            x=d["carbon"][:, 0], y=d["carbon"][:, 1], z=d["carbon"][:, 2],
            mode="markers+lines", name="Carbon",
            marker=dict(size=10, color=c_carbon, line=dict(width=1.5, color="white"), symbol="circle"),
            line=dict(color=c_carbon, width=5),
            hovertemplate="Carbon<br>(%{x:.2f}, %{y:.2f}, %{z:.2f})<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter3d(
            x=d["hydrogen"][:, 0], y=d["hydrogen"][:, 1], z=d["hydrogen"][:, 2],
            mode="markers", name="Hydrogen",
            marker=dict(size=5, color=c_hydro, opacity=0.85, line=dict(width=1, color="white"), symbol="circle"),
        )
    )
    fig.add_trace(
        go.Scatter3d(
            x=d["oxygen"][:, 0], y=d["oxygen"][:, 1], z=d["oxygen"][:, 2],
            mode="markers", name="Oxygen",
            marker=dict(size=8, color=c_oxy, symbol="diamond"),
            error_z=dict(type="constant", value=0.2, color=c_oxy, thickness=2),
            error_x=dict(type="constant", value=0.15, color=c_oxy, thickness=1),
        )
    )
    fig.update_layout(scene=SCENE_LAYOUT, legend=dict(orientation="h", yanchor="top", y=-0.02, xanchor="center", x=0.5))
    return finalize(fig, "Scatter3D — Synthetic Molecule Atom Positions", subtitle="Bonded carbon backbone with neon hydrogen/oxygen atoms and 3D error bars", height=560)


def build_surface():
    d = data.surface_data()
    fig = go.Figure(
        go.Surface(
            x=d["x"], y=d["y"], z=d["z"],
            colorscale=scale("surface"),
            contours=dict(
                z=dict(show=True, usecolormap=True, highlightcolor="#ffffff", project_z=True),
                x=dict(show=True, highlightcolor="#ffd166", width=1),
                y=dict(show=True, highlightcolor="#ffd166", width=1),
            ),
            colorbar=dict(title="Elevation", thickness=14, outlinewidth=0),
            lighting=dict(ambient=0.55, diffuse=0.85, roughness=0.4, specular=0.6, fresnel=0.2),
            opacity=0.96,
        )
    )
    fig.update_layout(scene=dict(**SCENE_LAYOUT, zaxis_title="z"))
    return finalize(fig, "Surface — Damped Ripple Terrain", subtitle=f"'{scale('surface')}' colorscale · projected x/y/z contour highlights", height=560)


def build_mesh3d():
    d = data.mesh3d_data()
    fig = go.Figure(
        go.Mesh3d(
            x=d["x"], y=d["y"], z=d["z"],
            intensity=d["intensity"],
            colorscale=scale("mesh3d"),
            alphahull=0,
            opacity=1,
            flatshading=False,
            colorbar=dict(title="Height", thickness=14, outlinewidth=0),
            lighting=dict(ambient=0.45, diffuse=0.9, specular=0.5, roughness=0.3),
            hovertemplate="x:%{x:.2f} y:%{y:.2f} z:%{z:.2f}<extra></extra>",
            contour=dict(show=True, color="white", width=1),
        )
    )
    fig.update_layout(scene=SCENE_LAYOUT)
    return finalize(fig, "Mesh3D — Triangulated Sphere Mesh", subtitle=f"'{scale('mesh3d')}' colorscale mapped to height · alphahull-closed, smooth-shaded sphere", height=560)


def build_cone():
    d = data.cone_data()
    fig = go.Figure(
        go.Cone(
            x=d["x"], y=d["y"], z=d["z"], u=d["u"], v=d["v"], w=d["w"],
            colorscale=scale("cone"),
            sizemode="scaled",
            sizeref=1.8,
            anchor="tail",
            colorbar=dict(title="Speed", thickness=14, outlinewidth=0),
            showscale=True,
            opacity=0.95,
        )
    )
    fig.update_layout(scene=SCENE_LAYOUT)
    return finalize(fig, "Cone — Synthetic Rotational Wind-Field Vectors", subtitle=f"'{scale('cone')}' colorscale scaled to local vector magnitude", height=560)


def build_streamtube():
    d = data.streamtube_data()
    fig = go.Figure(
        go.Streamtube(
            x=d["x"].flatten(), y=d["y"].flatten(), z=d["z"].flatten(),
            u=d["u"].flatten(), v=d["v"].flatten(), w=d["w"].flatten(),
            colorscale=scale("streamtube"),
            starts=d["starts"],
            maxdisplayed=2500,
            colorbar=dict(title="Flow norm", thickness=14, outlinewidth=0),
            sizeref=1.2,
        )
    )
    fig.update_layout(scene=SCENE_LAYOUT)
    return finalize(fig, "Streamtube — Rotational Fluid Flow Field", subtitle=f"'{scale('streamtube')}' colorscale · six tubes seeded on a ring, spiraling up a vortex updraft", height=560)


def build_isosurface():
    d = data.isosurface_data()
    fig = go.Figure(
        go.Isosurface(
            x=d["x"].flatten(), y=d["y"].flatten(), z=d["z"].flatten(), value=d["value"].flatten(),
            isomin=2, isomax=9,
            opacity=0.4,
            surface=dict(count=4, fill=0.92, pattern="all"),
            caps=dict(x_show=False, y_show=False, z_show=False),
            colorscale=scale("isosurface"),
            colorbar=dict(title="Field value", thickness=14, outlinewidth=0),
            slices=dict(z=dict(show=False)),
        )
    )
    fig.update_layout(scene=SCENE_LAYOUT)
    return finalize(fig, "Isosurface — Anisotropic Scalar Field Shells", subtitle=f"'{scale('isosurface')}' colorscale · 4 nested, semi-transparent shells", height=560)


def build_volume():
    d = data.volume_data()
    fig = go.Figure(
        go.Volume(
            x=d["x"].flatten(), y=d["y"].flatten(), z=d["z"].flatten(), value=d["value"].flatten(),
            isomin=5, isomax=95,
            opacity=0.13,
            surface_count=20,
            colorscale=scale("volume"),
            colorbar=dict(title="Density", thickness=14, outlinewidth=0),
            spaceframe=dict(show=False),
        )
    )
    fig.update_layout(scene=SCENE_LAYOUT)
    return finalize(fig, "Volume — Gaussian Density Cloud Rendering", subtitle=f"'{scale('volume')}' colorscale · 20 semi-transparent isosurfaces", height=560)


def build_line3d():
    d = data.line3d_data()
    fig = go.Figure()
    for i, (name, xyz) in enumerate(d["trajectories"].items()):
        fig.add_trace(
            go.Scatter3d(
                x=xyz[:, 0], y=xyz[:, 1], z=xyz[:, 2], name=name,
                mode="lines",
                line=dict(
                    width=4 if i == 0 else 2.5,
                    color=d["t"] if i == 0 else "rgba(255,7,58,0.7)",
                    colorscale=scale("line3d") if i == 0 else None,
                    colorbar=dict(title="t", thickness=14, outlinewidth=0) if i == 0 else None,
                ),
                customdata=d["t"],
                hovertemplate=name + " · t=%{customdata:.2f}<br>(%{x:.1f}, %{y:.1f}, %{z:.1f})<extra></extra>",
            )
        )
    start = d["trajectories"]["Run A"][0]
    fig.add_trace(go.Scatter3d(
        x=[start[0]], y=[start[1]], z=[start[2]], mode="markers+text", text=["start"], textposition="top center",
        marker=dict(size=6, color="#ffd166", line=dict(width=1, color="#343a40")), showlegend=False, hoverinfo="skip",
    ))
    fig.update_layout(scene=dict(**SCENE_LAYOUT, xaxis_title="x", yaxis_title="y", zaxis_title="z"), legend=dict(orientation="h", yanchor="top", y=-0.02, xanchor="center", x=0.5))
    return finalize(fig, "3D Line — Lorenz Attractor, Two Nearby Starts", subtitle=f"scatter3d lines · Run A colored by time ('{scale('line3d')}') · Run B starts 0.001 away and diverges", height=560)


def build_trisurf():
    d = data.trisurf_data()
    fig = go.Figure()
    fig.add_trace(
        go.Mesh3d(
            x=d["x"], y=d["y"], z=d["z"], i=d["i"], j=d["j"], k=d["k"],
            intensity=d["z"], colorscale=scale("trisurf"), flatshading=True,
            lighting=dict(ambient=0.5, diffuse=0.8, specular=0.4, roughness=0.5, facenormalsepsilon=0),
            colorbar=dict(title="z", thickness=14, outlinewidth=0),
            hovertemplate="x:%{x:.2f} y:%{y:.2f} z:%{z:.2f}<extra></extra>",
            name="Möbius strip",
        )
    )
    n_u = len(d["x"]) // 12
    for row, label in [(0, "edge (v = −1)"), (11, "edge (v = +1)")]:
        sl = slice(row * n_u, (row + 1) * n_u)
        fig.add_trace(go.Scatter3d(
            x=d["x"][sl], y=d["y"][sl], z=d["z"][sl], mode="lines", name=label,
            line=dict(color="#ff9f1c" if row == 0 else "#2b86c5", width=6), hoverinfo="name",
        ))
    fig.update_layout(
        scene=dict(**{**SCENE_LAYOUT, "camera": dict(eye=dict(x=1.3, y=-1.5, z=1.0))}, aspectmode="data"),
        legend=dict(orientation="h", yanchor="top", y=-0.02, xanchor="center", x=0.5),
    )
    return finalize(fig, "Trisurf — Triangulated Möbius Strip", subtitle="Explicit i/j/k triangulation of a parametric grid (figure_factory.create_trisurf-style) · flat shading · the two 'edges' are one", height=560)


CHARTS = [
    dict(id="scatter3d", title="3D Scatter", category=CATEGORY, trace_type="scatter3d", build=build_scatter3d,
         description="3D point cloud approximating a small molecule's atomic geometry, with neon atom colors and error bars."),
    dict(id="surface", title="Surface", category=CATEGORY, trace_type="surface", build=build_surface,
         description="Continuous z=f(x,y) surface of a damped ripple rendered with the IceFire colorscale and projected contours."),
    dict(id="mesh3d", title="Mesh3D", category=CATEGORY, trace_type="mesh3d", build=build_mesh3d,
         description="Triangulated spherical mesh shaded by an intensity field with outlined contour edges."),
    dict(id="cone", title="Cone (Vector Field)", category=CATEGORY, trace_type="cone", build=build_cone,
         description="3D cones depicting a synthetic rotational wind vector field, colored by local speed."),
    dict(id="streamtube", title="Streamtube", category=CATEGORY, trace_type="streamtube", build=build_streamtube,
         description="Turbo-colored streamtubes tracing a rotational fluid-flow vector field from four seed points."),
    dict(id="isosurface", title="Isosurface", category=CATEGORY, trace_type="isosurface", build=build_isosurface,
         description="Nested, patterned isosurface shells of an anisotropic scalar field."),
    dict(id="volume", title="Volume", category=CATEGORY, trace_type="volume", build=build_volume,
         description="Semi-transparent volumetric rendering of a 3D Gaussian density cloud across 20 isosurfaces."),
    dict(id="line3d", title="3D Line Chart", category=CATEGORY, trace_type="scatter3d", build=build_line3d,
         description="Variant · Two Lorenz-attractor trajectories in 3D lines, one colored by time, showing sensitive dependence on initial conditions."),
    dict(id="trisurf", title="Triangulated Surface (Trisurf)", category=CATEGORY, trace_type="mesh3d", build=build_trisurf,
         description="Variant · Möbius strip built from an explicit triangle mesh with flat shading, with its single boundary edge traced in two colors."),
]
