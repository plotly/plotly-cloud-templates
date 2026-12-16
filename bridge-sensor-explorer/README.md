# Bridge Structural Health Monitoring

How do you look at a day of high-rate sensor data, 31.2 million samples, in a browser
without waiting on it? This app answers that for a structural health monitoring
system on a cable-stayed bridge. It's built with [Dash](https://dash.plotly.com/) and
[plotly-resampler](https://github.com/predict-idlab/plotly-resampler).

Every raw sample stays in server memory. On every zoom or pan, plotly-resampler cuts
the visible window out of each raw array and picks a few thousand points that keep
its shape and its peaks. Only those points go to the browser. A whole-day view of six
sensors sends 12,000 points instead of 31.2 million. Zoom into a few seconds and you
see every raw sample.

![Screenshot of app](assets/screenshot.png)

## What's on screen

- **What plotly-resampler is**, in one sentence, and how this app uses it.
- **KPIs** that update on every zoom: raw samples on the server, raw samples in view,
  points sent to the browser (and how long resampling took), samples that stayed on
  the server, and the reduction factor.
- **Six stacked time series** on one shared time axis: deck acceleration at midspan
  and quarter span, stay cable acceleration, girder strain, wind speed and deck
  temperature. Drag across any panel to zoom all of them; double-click to go back to
  the whole day. Each panel shows its own count, such as "2.0k of 8.6M samples".
- **Filters** above the chart: the downsampling algorithm (MinMaxLTTB, MinMax, LTTB or
  every n-th sample), points per sensor (500 to 4,000), and quick windows (day,
  1 hour, 10 minutes, 1 minute) centred on what's in view.

Try switching the algorithm to **Every n-th** on the whole-day view: the quarter-span
sensor's 3 m/s² spikes at 20:19 disappear, because that method keeps every n-th
sample and the spikes are single samples. MinMaxLTTB keeps them.

## The data

The Kestrel Strait Bridge and its data are made up. `bridge.py` generates the day at
start-up (about 3 seconds, seeded, so every run is the same) from a small physical
model: deck and cable vibration modes driven by traffic (rush hours, with trucks
crossing the 420 m span) and wind, with natural frequencies that drop as the deck
warms up.

| Sensor | Rate | Samples |
|---|---|---|
| Deck acceleration, midspan | 100 Hz | 8.64M |
| Deck acceleration, quarter span | 100 Hz | 8.64M |
| Stay cable C14 acceleration | 100 Hz | 8.64M |
| Girder strain, midspan | 50 Hz | 4.32M |
| Wind speed at deck level | 10 Hz | 0.86M |
| Deck temperature | 1 Hz | 0.09M |

Things to zoom into:

| Time | What happened |
|---|---|
| 02:41 | A regional earthquake shakes the whole bridge for about a minute |
| 10:24 – 11:16 | A steady 9 m/s crosswind locks onto the 1.05 Hz deck mode (vortex-induced vibration) |
| 15:34 – 16:09 | A squall with gusts to 26 m/s sets stay cable C14 swinging |
| 17:52 | An overweight three-truck convoy pushes girder strain to 160 µε |
| 20:13 – 20:20 | The quarter-span accelerometer gets stuck, then outputs a burst of spikes |

## How it's built

- One `FigureResampler` per combination of algorithm and point count, cached
  with `lru_cache`. The figures share the raw arrays, so caching costs little memory.
- No time array is stored. Each trace's x is its sample number, and the app turns
  sample numbers into timestamps only for the points it sends. That saves about
  250 MB compared with storing a timestamp per sample.
- The app calls the resampler itself instead of using `register_update_graph_callback`,
  so the same code serves zooms, the quick-window buttons and filter changes, and
  updates the KPIs and per-panel counts.
- Timestamps go to the browser as timezone-free ISO strings so the day reads
  00:00 – 24:00 wherever it's viewed.
- plotly-resampler 0.11 needs plotly below 7, so this app pins `plotly==6.9.0`.

## Project structure

```
app.py              # Layout, resampled figure and callbacks
bridge.py           # Synthetic sensor data
assets/style.css    # Page layout and styling
gunicorn.conf.py    # One worker with four threads (Plotly Cloud ignores Procfile flags)
```

## Publish to Plotly Cloud

Upload all of the files in this folder to [Plotly Cloud](https://cloud.plotly.com).
Plotly Cloud installs the dependencies from `requirements.txt`. The app uses about
450 MB of memory once running, and builds its data in a few seconds at start-up.

## Run locally

Requires Python 3.13.

```bash
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:8061.
