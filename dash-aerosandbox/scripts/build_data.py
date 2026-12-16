"""Precompute every solver result the app can show, into data/solutions.npz.

The controls are discrete (1-3 booms, 20-60 m span in 1 m steps, -5 to 15 deg
angle of attack in 0.5 deg steps), so the app looks results up instead of solving
on each request: the vortex lattice takes seconds on a small cloud CPU.

    python scripts/build_data.py     # ~5 min on 8 cores
"""

import sys
import warnings
from multiprocessing import Pool
from pathlib import Path

import aerosandbox as asb
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from airplane import make_airplane  # noqa: E402

VELOCITY = 20
ALTITUDE = 19_177
SPANS = np.arange(20, 61, 1)
ALPHAS = np.arange(-5, 15.01, 0.5)
BOOMS = (1, 2, 3)
ANALYSES = ("geometry", "ll", "vlm")


def corners_of(analysis):
    return np.stack(
        [
            analysis.front_left_vertices,
            analysis.back_left_vertices,
            analysis.back_right_vertices,
            analysis.front_right_vertices,
        ],
        axis=1,
    )  # (n_panels, 4, 3)


def solve_span(task):
    """All angles of attack for one analysis, boom count and span."""
    warnings.filterwarnings("ignore")
    analysis, n_booms, span = task
    airplane = make_airplane(n_booms=n_booms, wing_span=int(span))
    atmosphere = asb.Atmosphere(altitude=ALTITUDE)
    coef, gamma, corners = [], [], None
    for alpha in ALPHAS:
        op_point = asb.OperatingPoint(atmosphere=atmosphere, velocity=VELOCITY, alpha=alpha)
        if analysis == "geometry":
            aero = asb.AeroBuildup(airplane=airplane, op_point=op_point).run()
        else:
            solver = asb.LiftingLine if analysis == "ll" else asb.VortexLatticeMethod
            result = solver(airplane=airplane, op_point=op_point)
            aero = result.run()
            gamma.append(np.asarray(result.vortex_strengths, float))
            panels = corners_of(result)
            if corners is None:
                corners = panels
            elif not np.allclose(panels, corners):
                raise RuntimeError("panel geometry changed with angle of attack")
        coef.append([float(np.squeeze(aero[k])) for k in ("CL", "CD", "Cm")])
    return task, np.array(coef), (np.array(gamma) if gamma else None), corners


def main():
    tasks = [(a, b, s) for a in ANALYSES for b in BOOMS for s in SPANS]
    out = {"spans": SPANS, "alphas": ALPHAS}
    results = {}
    with Pool() as pool:
        for i, (task, coef, gamma, corners) in enumerate(
            pool.imap_unordered(solve_span, tasks), 1
        ):
            results[task] = (coef, gamma, corners)
            print(f"\r{i}/{len(tasks)}", end="", flush=True)
    print()

    for a in ANALYSES:
        for b in BOOMS:
            rows = [results[(a, b, s)] for s in SPANS]
            out[f"{a}_{b}_coef"] = np.stack([r[0] for r in rows])  # (span, alpha, 3)
            if a != "geometry":
                # float16 is plenty for coloring panels by vortex strength
                out[f"{a}_{b}_gamma"] = np.stack([r[1] for r in rows]).astype(np.float16)
                out[f"{a}_{b}_corners"] = np.stack([r[2] for r in rows]).astype(np.float32)

    path = ROOT / "data" / "solutions.npz"
    path.parent.mkdir(exist_ok=True)
    np.savez_compressed(path, **out)
    print(f"wrote {path} ({path.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
