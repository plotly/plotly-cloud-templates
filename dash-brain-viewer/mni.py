"""Load MNI .obj surface meshes and turn them into Plotly Mesh3d traces."""

from functools import cache
from pathlib import Path

import numpy as np
import plotly.graph_objects as go

DATA_PATH = Path(__file__).parent / "data"

# Original Brain Surface Viewer palette (deep blue -> yellow -> red)
BRAIN_COLORSCALE = [
    [0.0, "rgb(12,51,131)"],
    [0.25, "rgb(10,136,186)"],
    [0.5, "rgb(242,211,56)"],
    [0.75, "rgb(242,143,56)"],
    [1.0, "rgb(217,30,30)"],
]

LIGHTING = dict(
    ambient=0.18,
    diffuse=1,
    fresnel=0.1,
    specular=1,
    roughness=0.1,
    facenormalsepsilon=1e-6,
    vertexnormalsepsilon=1e-12,
)

# dataset key -> (surface file, intensity file, optional translucent outline file)
DATASETS = {
    "human_atlas": ("surf_reg_model_both.obj", "aal_atlas.txt", None),
    "human": ("realct.obj", "realct.txt", None),
    "mouse": ("mouse_surf.obj", "mouse_map.txt", "mouse_brain_outline.obj"),
}


@cache
def read_mniobj(file: str) -> tuple[np.ndarray, np.ndarray]:
    """Parse an MNI .obj surface file into (vertices[n, 3], faces[m, 3])."""
    with open(DATA_PATH / file) as fp:
        lines = fp.readlines()

    num_vertices = int(lines[0].split()[6])
    vertices = np.loadtxt(lines[1 : num_vertices + 1], dtype=np.float32)

    # Face indices follow the first blank line after the normals/colour block
    indices: list[str] = []
    in_faces = False
    for line in lines[2 * num_vertices + 6 :]:
        if not line.strip():
            in_faces = True
        elif in_faces:
            indices.extend(line.split())

    faces = np.asarray(indices, dtype=np.int32).reshape(-1, 3)
    return vertices, faces


def mesh_trace(vertices, faces, intensity=None, colorscale=BRAIN_COLORSCALE, hoverinfo="x+y+z", **kwargs) -> go.Mesh3d:
    x, y, z = vertices.T
    i, j, k = faces.T
    return go.Mesh3d(
        x=x, y=y, z=z, i=i, j=j, k=k,
        intensity=z if intensity is None else intensity,
        colorscale=colorscale,
        showscale=False,
        flatshading=False,
        lighting=LIGHTING,
        lightposition=dict(x=100, y=200, z=0),
        hoverinfo=hoverinfo,
        **kwargs,
    )


@cache
def create_mesh_data(option: str) -> tuple[go.Mesh3d, ...]:
    """Return the base traces for a dataset. The first trace is the coloured surface."""
    if option not in DATASETS:
        raise ValueError(f"Unknown dataset: {option!r}")

    surface_file, intensity_file, outline_file = DATASETS[option]
    vertices, faces = read_mniobj(surface_file)
    intensity = np.loadtxt(DATA_PATH / intensity_file, dtype=np.float32)
    traces = [mesh_trace(vertices, faces, intensity, name=option)]

    if outline_file:
        vertices, faces = read_mniobj(outline_file)
        traces.append(mesh_trace(vertices, faces, colorscale="Greys", opacity=0.35, name="outline", hoverinfo="none"))

    return tuple(traces)
