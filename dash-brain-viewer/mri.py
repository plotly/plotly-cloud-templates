"""MNI152 T1 template (1 mm) and orthogonal slice figures linked to a cursor in MNI space.

data/mni152_t1_1mm.npz holds the ICBM 2009a nonlinear symmetric template (as bundled with
nilearn), stored as uint8 with the world coordinate of voxel (0, 0, 0). The human brain
surfaces in this app are already in MNI millimetres, so a point clicked on the 3D surface
indexes straight into the volume.
"""

from functools import cache
from pathlib import Path

import numpy as np
import plotly.graph_objects as go

DATA = Path(__file__).parent / "data" / "mni152_t1_1mm.npz"
CROSSHAIR = "#4fc3f7"
BG = "#000000"
MARGIN_MM = 6

# plane -> (fixed axis index, (horizontal axis, vertical axis), label)
PLANES = {
    "axial": (2, (0, 1), "Axial", "z"),
    "coronal": (1, (0, 2), "Coronal", "y"),
    "sagittal": (0, (1, 2), "Sagittal", "x"),
}


@cache
def volume():
    """(volume[x, y, z] uint8, origin mm, per-axis crop (lo, hi) indices around the brain)."""
    with np.load(DATA) as f:
        vol, origin = f["volume"], f["origin"].astype(float)
    crops = []
    for axis in range(3):
        other = tuple(a for a in range(3) if a != axis)
        filled = np.flatnonzero(vol.max(axis=other) > 10)
        crops.append((max(filled[0] - MARGIN_MM, 0), min(filled[-1] + MARGIN_MM, vol.shape[axis] - 1)))
    return vol, origin, crops


def clamp_point(point):
    """Clamp an MNI point (mm) to the template's extent."""
    vol, origin, _ = volume()
    return [float(np.clip(p, o, o + n - 1)) for p, o, n in zip(point, origin, vol.shape)]


def index(axis, mm):
    vol, origin, _ = volume()
    return int(np.clip(round(mm - origin[axis]), 0, vol.shape[axis] - 1))


def slice_figure(plane, point):
    vol, origin, crops = volume()
    fixed, (h, v), _, _ = PLANES[plane]
    k = index(fixed, point[fixed])
    img = np.take(vol, k, axis=fixed)  # 2D, axes in the order of the remaining two (h, v)
    (h0, h1), (v0, v1) = crops[h], crops[v]
    img = img[h0:h1 + 1, v0:v1 + 1].T  # rows = vertical axis
    hx = origin[h] + np.arange(h0, h1 + 1)
    vy = origin[v] + np.arange(v0, v1 + 1)
    names = "xyz"

    fig = go.Figure(go.Heatmap(
        z=img, x=hx, y=vy, colorscale="gray", zmin=0, zmax=255, showscale=False,
        hovertemplate=f"{names[h]} %{{x:.0f}} · {names[v]} %{{y:.0f}} mm<extra>click to move the cursor</extra>",
    ))
    line = dict(color=CROSSHAIR, width=1)
    fig.add_shape(type="line", x0=point[h], x1=point[h], y0=vy[0], y1=vy[-1], line=line)
    fig.add_shape(type="line", x0=hx[0], x1=hx[-1], y0=point[v], y1=point[v], line=line)
    if plane != "sagittal":
        for text, x in (("L", hx[0]), ("R", hx[-1])):
            fig.add_annotation(x=x, y=vy[-1], text=text, showarrow=False, xanchor="left" if text == "L" else "right",
                               yanchor="top", font=dict(color="#c4cdd5", size=12))
    fig.update_layout(
        margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor=BG, plot_bgcolor=BG,
        xaxis=dict(visible=False, range=[hx[0] - 0.5, hx[-1] + 0.5], constrain="domain",
                   # sagittal: anterior on the left, like the reference view
                   autorange="reversed" if plane == "sagittal" else None),
        yaxis=dict(visible=False, scaleanchor="x", range=[vy[0] - 0.5, vy[-1] + 0.5], constrain="domain"),
        dragmode=False, hoverlabel=dict(bgcolor="#1d1d1d", font_color="white"),
    )
    if plane == "sagittal":
        fig.update_xaxes(range=[hx[-1] + 0.5, hx[0] - 0.5], autorange=None)
    return fig


def plane_title(plane, point):
    fixed, _, label, axis = PLANES[plane]
    return f"{label} · {axis} = {round(point[fixed])} mm"


def point_from_click(plane, click, point):
    """New cursor point from a click on one of the slice views."""
    if not click or not click.get("points"):
        return None
    p = click["points"][0]
    fixed, (h, v), _, _ = PLANES[plane]
    new = list(point)
    new[h], new[v] = float(p["x"]), float(p["y"])
    return clamp_point(new)
