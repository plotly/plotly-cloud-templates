# Peak Demand Outlook

A two-week peak demand forecast for **Lakeshore Power Pool**, a made-up summer-peaking grid
operator serving about 5 million people. It answers the question a grid operations team asks
every morning in a heat wave: how high will load go, when, and will there be enough supply to
cover it with reserve to spare?

Each forecast is a range, not a single line. A 120-member weather ensemble runs through the
load model, so every day comes with a spread of possible peaks and a chance of running short
of operating reserve. Change the scenario in the sidebar and the page updates.

## What it shows

- **KPI strip**: the highest forecast peak and when it lands, the tightest hour (spare or
  short MW against supply less reserve), how many days are on alert, and the chance of
  beating the all-time record of 18,640 MW.
- **Daily peak outlook**: 120 days of actual daily peaks, then the 14-day median forecast
  with its 80% range. Bars underneath show headroom at each day's tightest hour, coloured by
  alert level. Click a day to open it in the hourly view.
- **Hourly load**: the selected day hour by hour. *Load vs limit* compares forecast load and
  its range with supply less reserve. *Supply stack* breaks available supply down into
  nuclear, gas & coal, hydro & imports, wind, solar and storage.
- **Weather sensitivity**: daily peak against daily high temperature. Each degree on a hot day
  adds about 300 MW. Click a point to select that day.
- **Peak risk calendar**: one row per forecast day with the high temperature, peak forecast
  and range, peak hour, headroom at the tightest hour, shortfall chance and alert level.
  Click a row to select the day.

Alert levels come from the share of weather scenarios where load eats into operating reserve
at any hour: **Watch** from 5%, **Warning** from 20%, **Emergency** from 50%.

## Controls

| Control | What it does |
| --- | --- |
| Heat wave adjustment | Shifts every ensemble member from 4 °F cooler to 4 °F hotter |
| Demand response | Cuts up to 1,000 MW of load from 3 to 10 pm on days at Watch or above |
| Units offline | Takes any of nine nuclear, gas, coal or hydro units out of service (Millbrook CC starts on a forced outage) |
| Reset scenario | Puts every control back to its starting value |

## How the model works

`grid.py` builds everything. The data is synthetic.

- **Load**: a base shape by hour and weekday, plus cooling and heating terms driven by an
  effective temperature. That temperature blends the reading from two hours earlier with a
  slow average of the last day and a half, so a run of hot days keeps pushing load up as
  buildings soak up heat.
- **Weather**: a 14-day hourly ensemble whose spread grows with lead time.
- **Supply**: units online, thermal capacity derated in extreme heat, solar following the sun,
  low wind during heat waves, firm imports and 4-hour batteries that discharge into the
  evening ramp.
- **Operating reserve**: the largest unit still online (the single worst contingency) plus 3%
  of load.

Ranges are the 10th to 90th percentile across the ensemble.

Built with [Dash](https://dash.plotly.com/) and
[Dash Mantine Components](https://www.dash-mantine-components.com/).

## Run it

Needs Python 3.13 (see `.python-version`).

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:8050. If that port is taken, run `PORT=8051 python app.py`.
