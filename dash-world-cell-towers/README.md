## World Cell Towers Dash App
A [Dash](https://dash.plotly.com/) app for exploring every cell tower in the
[OpenCelliD](https://www.opencellid.org/) database: about 50 million towers, filtered
live by location, radio technology (2G to 5G), signal range, and the year each tower
was added.

## Technical Details
The towers are rendered on the server with [Datashader](https://datashader.org/), so the
full dataset can be shown on the map at once. When 5,000 or fewer towers are in view,
the map switches to drawing each tower individually, with a tooltip showing its operator,
radio, range, and location. The interface is built with
[Dash Mantine Components](https://www.dash-mantine-components.com/), and the base map
is CARTO's free Positron style rendered with MapLibre, so no Mapbox token is needed.

The code is organized as:
 - `app.py`: creates the Dash app
 - `dash_opencellid/layout.py`: the page layout
 - `dash_opencellid/callbacks.py`: filtering the towers and updating the charts
 - `dash_opencellid/figures.py`: the map and chart figures
 - `dash_opencellid/theme.py`: colors and the Plotly chart template
 - `dash_opencellid/data.py` and `download_data.py`: downloading, processing, and
   loading the dataset (see below)

## Data setup
The dataset is too large to publish with the app. Instead, the first time the app
starts it downloads the raw [OpenCellid](https://www.opencellid.org/) `cell_towers.csv`
(~4 GB) from a hosted copy, processes it into a parquet dataset with `dash_opencellid/download_data.py`, and loads
it in the background, showing a loading banner until it is ready. To use a different
copy, set `CELL_TOWERS_CSV_URL` to any public URL (optionally gzipped), including a
Google Drive file shared as "Anyone with the link". The partly downloaded CSV is kept in
the data directory (`cell_towers.csv.partial`), so if the app restarts or the connection
drops, the download resumes where it left off.

On Plotly Cloud the dataset is saved in the persistent `/data` directory, so it is only
downloaded once; later restarts load it straight from disk. To download a fresh copy,
delete `/data/cell_towers.parq` and restart the app. Locally it is saved under `./data`.

The download can also be run by hand:
```
$ python -m dash_opencellid.download_data
```

## Publish to Plotly Cloud
1. Go to [cloud.plotly.com](https://cloud.plotly.com) and select **Publish**.
2. Upload all of the files in this folder (the `data/` folder is not needed).
3. Set **Main file** to `app.py` and **Python version** to 3.12.
4. Under **Storage**, select **Yes, it saves uploads, results, or a database** and
   attach a persistent filesystem at the mount path `/data` (or attach one later in the
   app's **Settings** > **Persistent filesystems**). Without it the dataset is
   downloaded again every time the app restarts or wakes up.
5. Select **Save & publish**, then in the app's **Compute** tab set the app size to
   **Standard 2x** (4 GB RAM) or larger. New apps start at the 1 GB **Starter** size,
   where loading the dataset (about 2.3 GB at its peak) runs out of memory and the app
   keeps restarting. The app checks its memory limit at startup and shows an error
   saying so instead of loading. `gunicorn.conf.py` runs a single worker (with threads)
   so the dataset is only loaded once.
6. The first start takes a while as the dataset is downloaded and processed (watch the
   logs for `Cell towers dataset ready`). Keep the app open in a browser tab until then,
   since apps in **Automatically sleep** mode go to sleep after 15 minutes without
   requests.

## Run locally
```
$ pip install -r requirements.txt
$ python app.py
```

## Using the app
The filters are in the sidebar on the left (behind the menu button on phones), and the
map fills the rest of the screen.
 - **Map**: pan and zoom, or pick a region or city in **Jump to a region or city**. The
   tower count and the radio technology breakdown follow the area in view. With 5,000
   towers or fewer in view, each tower is drawn individually and shows its details on
   hover. The globe button goes back to the whole world.
 - **Radio technology**: tick or untick technologies, or hover a row and click **Only**.
 - **Signal range** and **Year added**: drag across a chart to select a range.
 - The active filters are listed under the tower count. Click a filter's **×** to remove
   it, each section's **Clear** button clears that section, and **Reset all** in the
   header clears everything and recenters the map.
 - **Download** (below the globe button) saves the towers in view as a CSV file, up to
   100,000 towers.
 - The moon/sun button switches between light and dark mode, and is remembered.
 - The info icon next to each section title explains it.
