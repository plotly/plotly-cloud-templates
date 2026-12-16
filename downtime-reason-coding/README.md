# Downtime Reason Coding

A Dash app that writes back to a database. When a bottling line stops, the PLC records only an alarm code. Someone still has to say *why* the line stopped before anyone can see where the time goes. This app is that screen. You code the stops, save them to a SQLite database, and the report reads them back alongside everyone else's saves.

![Screenshot of app](assets/screenshot.png)

## What's on screen

**1 · Classify stops.** Each page load gets its own batch of five unexplained line stops, with the time, line, machine, PLC alarm and minutes lost. In each row you pick a **category**, a **reason** (the list depends on the category) and the **action taken** from dropdowns. There's no free-text input. **Save to database** writes the completed rows and shows the insert with its row count and timing.

**2 · Downtime report (live from database).** Everything here is read back from the database with `SELECT * FROM events`:

- **Your stops**: the rows you just saved, as the database returns them.
- KPIs: stops coded, downtime explained, your saves, and the biggest loss.
- Every row in the `events` table. Your rows are highlighted, and an **All rows / Only mine** switch filters the table to just yours, and other visitors' saves appear as they happen because the tab refreshes every 10 seconds. Open the app in two windows to see it.

## Storage

On Plotly Cloud the database is a SQLite file on a [persistent filesystem](https://dash.plotly.com/plotly-cloud/persistent-filesystem), so it survives restarts and every instance of the app shares it.

1. In the app's **Settings → Persistent filesystems**, attach a persistent filesystem at the mount path `/data`.
2. Set the environment variable `DATA_DIR=/data`.

Without `DATA_DIR` the app writes to `./data_local/` and the header badge says it's on local disk. Persistent filesystems are network filesystems, so every connection uses `PRAGMA journal_mode=DELETE`, never WAL, as the Plotly Cloud docs require.

### Keeping a public demo safe

This app is open to anyone, so `db.py` keeps the database small:

- **Starts empty.** There's no sample data. Every row was saved by a visitor.
- **Row cap, oldest out first.** The table keeps the newest 500 stops. When a save takes it past 500, the oldest saves are deleted in the same transaction, and the save message says how many went.
- **Write limits.** At most 12 rows per save and 30 per page load.
- **Size cap.** If the file ever grows past 5 MB, or SQLite reports it corrupted, it is rebuilt.
- **Server-side validation.** The browser sends back only the event id and the three choices. The server rebuilds the rest of the event from its id (see `plant.py`), rejects ids it couldn't have issued in the last few hours, checks every choice against the fixed lists, and uses parameterized queries. Saving the same stop twice does nothing.

## Data

The plant and its stops are synthetic, generated in `plant.py`: three lines, seven machines, 18 reason codes in six categories, with PLC alarms that hint at the likely reason.

## Built with

[Dash](https://dash.plotly.com/), [Plotly](https://plotly.com/python/), [Dash AG Grid](https://dash.plotly.com/dash-ag-grid) with a native `<select>` cell renderer, [Dash Mantine Components](https://www.dash-mantine-components.com/), and SQLite from the Python standard library.

## Run locally

```bash
pip install -r requirements.txt
python app.py   # http://127.0.0.1:8061
```
