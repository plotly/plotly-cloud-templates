# US Vessel Traffic

Where do ships go in a day, and how busy are US ports and waterways? This app puts
every AIS position report broadcast in US waters on 17 July 2024 on one map:
**9,974,307 reports from 23,018 vessels**, from container ships off Long Beach to
tugs on the Mississippi and ferries in New York Harbor.

The map fills the screen, and is drawn by one of two libraries depending on how
much is in view. A small label under the stats bar says which one:

- **Datashader**, zoomed out. Too many reports for a browser, so the server draws
  every report in view into one image, joining each vessel's reports into a
  track. Each pan, zoom, filter or playback step **resamples** the 10 million
  raw reports at the new resolution, so nothing is thinned out in advance. The
  label shows how many reports went into the image, its size (about 180 KB for
  the whole country) and how long it took.
- **Plotly**, zoomed in. Once 2,500 or fewer vessels are in view, the image goes
  away and the whole map becomes a Plotly chart: every vessel's track as a line
  coloured by type (thinned to about 40,000 points, roughly 1 MB, so the browser
  stays fast) and a point per vessel at its last position, with its name, type,
  speed and length on hover. Click one to draw its whole day's track and open a
  card with its distance travelled, top speed and time underway.

Around the map:

- **Colour by**, for the Datashader view: traffic density (the default:
  Datashader's `fire` colour map with histogram equalisation, so quiet waterways
  glow dim red and the busiest lanes amber), vessel type, or speed. The Plotly
  view always colours tracks by vessel type.
- **Jump to** buttons for the busiest waters (Houston, New Orleans, New York,
  LA / Long Beach, Puget Sound, Chesapeake Bay), zoomed in far enough for the
  map to switch to Plotly.
- **Live numbers** in a bar over the map: the time window, reports and vessels
  in view, the share underway and their average speed.
- **Filters** in the sidebar: vessel type, a speed range, and a time-of-day
  window with a play button that steps a one-hour window through the day, half
  an hour every 0.45 s.

## Data

[NOAA / BOEM AIS Data Handler](https://coast.noaa.gov/htdata/CMSP/AISDataHandler/2024/index.html)
(also on [MarineCadastre.gov](https://hub.marinecadastre.gov/pages/vesseltraffic)):
US Coast Guard AIS reports, thinned by NOAA to about one report per vessel per
minute. This is real data, not synthetic. Times are UTC. The receivers are on
shore, so tracks fade out about 40–50 nautical miles offshore.

`scripts/build_data.py` downloads one day (a ~390 MB zip), keeps vessels with a
valid ship MMSI, drops speeds over 50 kn (bad fixes and search-and-rescue
aircraft), groups the AIS ship-type codes into seven types, and writes:

- `data/pings.parquet` (34 MB): vessel id, time, position and speed of each report,
  stored as delta-encoded integers
- `data/vessels.parquet`: one row per vessel with its MMSI, name, callsign, type
  and length

To rebuild it or use another day, change `DAY` in the script and run
`python scripts/build_data.py`. It only needs the packages in `requirements.txt`.

## How it stays fast

- The reports are held in memory as numpy columns sorted by time, so a time
  window is a slice found by binary search. Together they take about 220 MB.
- Datashader aggregates the reports in view into a 1600 px wide image, which is
  sent to the browser as a MapLibre image layer. Every vessel is drawn as a
  track at every zoom: a line segment from each report to the same vessel's next
  one. The track breaks across gaps over 30 minutes or jumps faster than 60 kn.
  Each report's next report is worked out once at startup.
- `gunicorn.conf.py` runs one worker with four threads, so the dataset is loaded
  once. Give the app at least 1 GB of memory on Plotly Cloud.

Built with [Dash](https://dash.plotly.com/),
[Dash Mantine Components](https://www.dash-mantine-components.com/)
and [Datashader](https://datashader.org/).

![Screenshot of app](assets/screenshot.png)
