# Plotly Chart Master

A Dash + [Dash Mantine Components](https://www.dash-mantine-components.com) gallery
that renders **one richly-configured figure for every Plotly trace type**, plus the
common chart variants built on top of those traces, all from synthetic,
per-chart datasets. Built with the help of the Plotly Dash
documentation MCP server and the Charts-on-Cloud MCP server (used to pull the live
attribute spec for every trace type before writing each chart).

## What's inside

- **66 charts: 46 trace types + 20 chart variants**, one card per chart,
  grouped into 10 categories (Basic
  Cartesian, Statistical, Part-to-Whole & Hierarchy, 2D Grid & Matrix, 3D &
  Volumetric, Maps, Polar & Alternative Coordinates, Financial, Multivariate,
  Specialty). No deprecated trace types are included — the map category uses
  the current MapLibre-based traces (`choroplethmap`, `densitymap`,
  `scattermap`), which need no Mapbox access token.
- **Chart variants** are the familiar chart types that Plotly Express and
  `plotly.figure_factory` build out of an existing trace: line, stacked area,
  continuous error band, strip, ECDF, distplot, 2D density with marginals,
  annotated heatmap, dendrogram, quiver, streamline, 3D line, trisurf, geo
  line, map line, hexbin map, polar line, ternary line, Gantt/timeline and
  bullet. Each card's trace-type badge shows the underlying trace. They are
  hand-built from `plotly.graph_objects` + numpy (KDE, average-linkage
  clustering, streamline integration and hex-binning live in `src/data.py`),
  so the app still needs **no pandas or scipy**.
- Every chart uses its **own synthetic dataset** (seeded `numpy` RNGs) and
  exercises most of that trace type's most useful properties (colorscales,
  markers, error bars, annotations, gauges, hierarchies, 3D lighting, etc.),
  not just the bare minimum to render.
- A Mantine `AppShell` UI: collapsible category navigation, live search
  filter (client-side, instant), light/dark mode toggle, and a "Build log"
  button that shows the contents of `logs/errors.log` straight from the UI.
- Any chart that fails to build is caught, logged, and rendered as an inline
  error card instead of crashing the app.

## Project layout

```
app.py                    # Dash + Mantine layout & callbacks
src/
  theme.py                # Shared color palette + Plotly template
  logging_setup.py        # Simple file logger -> logs/errors.log
  data.py                 # One synthetic dataset generator per chart
  registry.py             # Builds every chart, catches/logs failures
  charts/
    basic.py              # bar, scatter, scattergl, pie, histogram
                          #   + line, stacked area, continuous error band
    statistical.py        # box, violin, histogram2d, histogram2dcontour, splom
                          #   + strip, ECDF, distplot, 2D density with marginals
    part_to_whole.py       # funnel, funnelarea, waterfall, sunburst, treemap, icicle
    matrix.py              # heatmap, contour, carpet, contourcarpet, scattercarpet, image
                          #   + annotated heatmap, dendrogram, quiver, streamline
    three_d.py             # scatter3d, surface, mesh3d, cone, streamtube, isosurface, volume
                          #   + 3D line, trisurf
    maps.py                 # choropleth, choroplethmap, densitymap, scattergeo, scattermap
                          #   + geo line, map line, hexbin map
    polar.py                # barpolar, scatterpolar, scatterpolargl, scatterternary, scattersmith
                          #   + polar line, ternary line
    financial.py            # candlestick, ohlc
    multivariate.py         # parcats, parcoords
    specialty.py            # indicator, sankey, table
                          #   + Gantt/timeline, bullet
logs/errors.log           # Created at runtime
```

## Running it

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:8050/.

## Logging

`logs/errors.log` is written on every app start. Each chart is built inside a
`try/except` in `src/registry.py`; failures are logged with the trace type,
exception message and full traceback, and a one-line summary
(`X succeeded, Y failed`) is logged once the whole registry has been built.
Open the **"Build log"** button in the app header to view the file's current
contents without leaving the browser.
