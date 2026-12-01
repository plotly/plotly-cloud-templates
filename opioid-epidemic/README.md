# US Opioid Epidemic

A Dash app that maps drug-poisoning death rates for every county in the contiguous US, 1999–2015,
and lets you compare counties over time.

## Features

- **County map** of CDC modeled, age-adjusted death rates (16 ranges). Click counties to add or remove
  them, or grab a region with the box / lasso tool.
- **Year slider with playback** to animate the epidemic from 1999 to 2015.
- **State focus** zooms the map and scopes the KPIs and overview chart to one state.
- **KPI cards**: reported deaths, population-weighted rate, and counties above 20 deaths per 100k,
  each compared with 1999.
- **Compare panel** for up to 8 counties: trend over time (modeled rate or reported deaths),
  side-by-side rate ranges for the selected year, share of counties by rate band, and a table
  with CSV download.
- Light and dark mode, plus "View source" and "Why Plotly" buttons in the header.

## Data

- `data/estimated_rates.csv`: NCHS modeled age-adjusted drug-poisoning death rates per county,
  in 16 ranges, extracted from the county GeoJSON layers the original app loaded at runtime.
- `assets/us_counties.geojson`: county outlines (simplified) used by the map.
- `data/age_adjusted_death_rate_no_quotes.csv`: CDC WONDER reported deaths and rates. Counts under 10
  are suppressed.
- `data/lat_lon_counties.csv`: county centroids, used to zoom to a state.

Deaths use ICD-10 underlying cause-of-death codes X40–X44 (unintentional), X60–X64 (suicide),
X85 (homicide) and Y10–Y14 (undetermined intent). Inspired by the CDC's
[drug poisoning mortality dashboard](https://www.cdc.gov/nchs/data-visualization/drug-poisoning-mortality/).

## Running locally

```
pip install -r requirements.txt
python app.py
```
