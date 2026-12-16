# Solar Aircraft Design with AeroSandbox

An interactive aerodynamic design tool for a high-altitude solar aircraft, built with
[Dash](https://dash.plotly.com/) and [AeroSandbox](https://github.com/peterdsharpe/AeroSandbox).
Original design and demo by Peter Sharpe
([AeroSandbox-Interactive-Demo](https://github.com/peterdsharpe/AeroSandbox-Interactive-Demo)).

![Screenshot of the app](assets/screenshot.png)

## Features

- Change the number of tail booms, the wing span and the angle of attack; every change
  shows that design's analysis and redraws the aircraft in 3D.
- Three analyses:
  - **Geometry**: the full aircraft surface, with a quick AeroBuildup estimate.
  - **Lifting line**: panels colored by vortex strength, with viscous drag from
    NeuralFoil airfoil polars.
  - **Vortex lattice**: an inviscid panel solution (drag is induced drag only),
    optionally with flow streamlines.
- Lift coefficient, drag coefficient, lift-to-drag ratio and pitching moment for the
  cruise condition (20 m/s at 19 km, ρ = 0.10 kg/m³).

## How the data is made

Every design the controls can reach (1-3 booms, 20-60 m span in 1 m steps, -5° to 15°
angle of attack in 0.5° steps) is solved ahead of time with AeroSandbox by
`scripts/build_data.py`, which writes the coefficients, vortex strengths and panel
geometry to `data/solutions.npz`. The app looks results up instead of solving on each
request, because a vortex lattice solve takes seconds on a small cloud CPU. Re-run the
script (about 8 minutes on 8 cores) after changing `airplane.py`:

```bash
python scripts/build_data.py
```

Streamlines are still traced live, through a coarser 6 × 4 panel lattice: they are only
drawn, and look the same as the full-resolution ones.

## Running locally

Requires Python 3.13.

```bash
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:8050. In production the app is served with gunicorn (see `Procfile`).

## Files

- `app.py`: layout, figures and callbacks
- `airplane.py`: the parametric aircraft geometry
- `scripts/build_data.py`: precomputes `data/solutions.npz`
- `assets/style.css`: the blueprint theme and single-viewport layout
