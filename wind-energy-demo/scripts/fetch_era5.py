"""Fetch hourly ERA5 100 m wind for every event over the wind-belt box.

Source: ERA5 reanalysis (Copernicus Climate Change Service / ECMWF) served by the
Open-Meteo historical weather API (CC BY 4.0, https://open-meteo.com/en/docs/historical-weather-api).
Run after build_snapshot.py (reads data/events.json). Writes data/era5_<event>.npz:
    lon, lat  (P,)       grid point coordinates (1° grid)
    speed     (H, P)     wind speed at 100 m, m/s
    direction (H, P)     direction the wind blows FROM at 100 m, degrees
aligned to the event's UTC hour-ending timestamps in events.json.
Raw API responses are cached in data_raw/era5/ so reruns don't re-spend the quota.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir from sys.path

from common import DATA, HEADERS, RAW, log  # noqa: E402

API = "https://archive-api.open-meteo.com/v1/archive"
STEP = 1.0
BATCH = 50  # locations per request; each location counts as one call (<2 weeks, <10 vars)
PAUSE_S = 6.5  # ~460 calls/min, under the 600/min free-tier limit


def grid(box: dict) -> tuple[np.ndarray, np.ndarray]:
    lons = np.arange(box["lon"][0], box["lon"][1] + 1e-9, STEP)
    lats = np.arange(box["lat"][0], box["lat"][1] + 1e-9, STEP)
    lon2, lat2 = np.meshgrid(lons, lats)
    return lon2.ravel().round(2), lat2.ravel().round(2)


def fetch_batch(lat: np.ndarray, lon: np.ndarray, start: str, end: str, cache: Path) -> list[dict]:
    if cache.exists():
        return json.loads(cache.read_text())
    params = {
        "latitude": ",".join(f"{v:.2f}" for v in lat),
        "longitude": ",".join(f"{v:.2f}" for v in lon),
        "start_date": start,
        "end_date": end,
        "hourly": "wind_speed_100m,wind_direction_100m",
        "models": "era5",
        "wind_speed_unit": "ms",
        "timezone": "GMT",
    }
    for attempt in range(1, 6):
        r = requests.get(API, params=params, headers=HEADERS, timeout=120)
        if r.status_code == 429:
            wait = 65 * attempt
            log(f"    rate limited; waiting {wait}s")
            time.sleep(wait)
            continue
        r.raise_for_status()
        data = r.json()
        data = data if isinstance(data, list) else [data]
        cache.write_text(json.dumps(data))
        time.sleep(PAUSE_S)
        return data
    raise RuntimeError("Open-Meteo kept rate limiting; try again later")


def main() -> None:
    meta = json.loads((DATA / "events.json").read_text())
    lon, lat = grid(meta["wind_box"])
    log(f"Grid: {len(lon)} points at {STEP}°")
    box = meta["wind_box"]
    cache_dir = RAW / f"era5_{box['lon'][0]:g}_{box['lon'][1]:g}_{box['lat'][0]:g}_{box['lat'][1]:g}_{STEP:g}"  # one cache per grid
    cache_dir.mkdir(parents=True, exist_ok=True)
    for key, ev in meta["events"].items():
        hours = pd.DatetimeIndex(ev["hours"])
        start = (hours[0] - pd.Timedelta(hours=1)).strftime("%Y-%m-%d")
        end = hours[-1].strftime("%Y-%m-%d")
        speed = np.full((len(hours), len(lon)), np.nan, dtype=np.float32)
        direc = np.full_like(speed, np.nan)
        for b0 in range(0, len(lon), BATCH):
            sl = slice(b0, b0 + BATCH)
            cache = cache_dir / f"{key}_{b0:04d}.json"
            res = fetch_batch(lat[sl], lon[sl], start, end, cache)
            for j, loc in enumerate(res):
                h = loc["hourly"]
                t = pd.DatetimeIndex(pd.to_datetime(h["time"])).tz_localize("UTC")
                s = pd.Series(h["wind_speed_100m"], index=t, dtype="float32").reindex(hours)
                d = pd.Series(h["wind_direction_100m"], index=t, dtype="float32").reindex(hours)
                speed[:, b0 + j] = s.to_numpy()
                direc[:, b0 + j] = d.to_numpy()
            log(f"  {key}: {min(b0 + BATCH, len(lon))}/{len(lon)}")
        np.savez_compressed(DATA / f"era5_{key}.npz", lon=lon, lat=lat, speed=speed, direction=direc)
        log(f"  {key}: saved, NaN share {np.isnan(speed).mean():.4f}, max {np.nanmax(speed):.1f} m/s")


if __name__ == "__main__":
    main()
