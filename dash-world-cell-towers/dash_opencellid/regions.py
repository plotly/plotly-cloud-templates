"""
Places the map can jump to, as bounding boxes [lon0, lat0, lon1, lat1]
"""
import math

REGIONS = {
    "Regions": {
        "north-america": ("North America", [-130, 12, -60, 58]),
        "south-america": ("South America", [-85, -56, -33, 13]),
        "europe": ("Europe", [-12, 35, 35, 70]),
        "africa": ("Africa", [-20, -36, 53, 38]),
        "middle-east": ("Middle East", [25, 12, 63, 42]),
        "south-asia": ("South Asia", [60, 5, 98, 37]),
        "east-asia": ("East Asia", [95, 18, 146, 54]),
        "southeast-asia": ("Southeast Asia", [92, -11, 141, 24]),
        "oceania": ("Oceania", [110, -48, 180, -8]),
    },
    "Cities": {
        "new-york": ("New York", [-74.1, 40.68, -73.85, 40.85]),
        "san-francisco": ("San Francisco", [-122.52, 37.70, -122.36, 37.82]),
        "mexico-city": ("Mexico City", [-99.25, 19.30, -99.05, 19.50]),
        "sao-paulo": ("São Paulo", [-46.75, -23.65, -46.55, -23.48]),
        "london": ("London", [-0.25, 51.45, 0.05, 51.56]),
        "paris": ("Paris", [2.25, 48.81, 2.42, 48.90]),
        "berlin": ("Berlin", [13.28, 52.47, 13.50, 52.56]),
        "lagos": ("Lagos", [3.25, 6.42, 3.50, 6.62]),
        "nairobi": ("Nairobi", [36.72, -1.34, 36.93, -1.22]),
        "mumbai": ("Mumbai", [72.80, 18.90, 72.98, 19.12]),
        "tokyo": ("Tokyo", [139.60, 35.60, 139.85, 35.75]),
        "sydney": ("Sydney", [151.10, -33.93, 151.28, -33.82]),
    },
}

BOXES = {key: box for group in REGIONS.values() for key, (_, box) in group.items()}
LABELS = {key: label for group in REGIONS.values() for key, (label, _) in group.items()}

SELECT_DATA = [
    {
        "group": group,
        "items": [{"value": key, "label": label} for key, (label, _) in places.items()],
    }
    for group, places in REGIONS.items()
]

# Approximate map size in pixels, used to pick a zoom level that fits a region
_MAP_WIDTH, _MAP_HEIGHT = 1000, 760
_TILE_SIZE = 512


def _mercator_y(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def _inverse_mercator_y(y):
    return math.degrees(2 * math.atan(math.exp(y)) - math.pi / 2)


def region_view(key):
    """Return the center/zoom that fits a region, and the area to render around it"""
    lon0, lat0, lon1, lat1 = BOXES[key]
    y0, y1 = _mercator_y(lat0), _mercator_y(lat1)
    zoom = min(
        math.log2(_MAP_WIDTH * 360 / (_TILE_SIZE * (lon1 - lon0))),
        math.log2(_MAP_HEIGHT * 2 * math.pi / (_TILE_SIZE * (y1 - y0))),
    )
    center = {"lon": (lon0 + lon1) / 2, "lat": _inverse_mercator_y((y0 + y1) / 2)}
    # Render a margin around the region, since the map is usually wider than the box
    pad_lon, pad_lat = (lon1 - lon0) * 0.6, (lat1 - lat0) * 0.3
    bounds = [
        [max(lon0 - pad_lon, -180), max(lat0 - pad_lat, -85)],
        [min(lon1 + pad_lon, 180), min(lat1 + pad_lat, 85)],
    ]
    return bounds, {"center": center, "zoom": round(zoom, 2), "pitch": 0, "bearing": 0}
