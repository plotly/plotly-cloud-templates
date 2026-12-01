"""Synthetic data generators.

Every function below feeds exactly one chart in the gallery and uses its own
seeded ``numpy.random.default_rng`` so that datasets never repeat the same
shape, scale or story from one trace type to the next.
"""

from __future__ import annotations

import numpy as np


# --------------------------------------------------------------------------- #
# Basic cartesian
# --------------------------------------------------------------------------- #

def bar_data():
    rng = np.random.default_rng(1)
    regions = ["North", "South", "East", "West", "Central"]
    products = ["Hardware", "Software", "Services"]
    values = {p: rng.integers(35, 140, size=len(regions)).tolist() for p in products}
    return dict(regions=regions, products=products, values=values)


def scatter_data():
    rng = np.random.default_rng(2)
    species = {
        "Setosa-like": (5.0, 3.4, 0.35),
        "Versicolor-like": (6.0, 2.8, 0.4),
        "Virginica-like": (6.6, 3.0, 0.45),
    }
    out = {}
    for name, (mu_x, mu_y, spread) in species.items():
        n = 25
        x = rng.normal(mu_x, spread, n)
        y = rng.normal(mu_y, spread * 0.6, n)
        petal = rng.uniform(1.0, 3.2, n)
        out[name] = dict(x=x, y=y, size=petal)
    return out


def scattergl_data():
    rng = np.random.default_rng(3)
    n = 6000
    t = rng.uniform(0, 4 * np.pi, n)
    r = t + rng.normal(0, 1.5, n)
    x = r * np.cos(t) + rng.normal(0, 3, n)
    y = r * np.sin(t) + rng.normal(0, 3, n)
    density = np.sqrt(x**2 + y**2)
    return dict(x=x, y=y, density=density)


def pie_data():
    return dict(
        labels=["Chromium/Chrome", "Safari", "Firefox", "Edge", "Samsung Internet", "Other"],
        values=[64.8, 18.3, 6.1, 5.0, 3.2, 2.6],
    )


def histogram_data():
    rng = np.random.default_rng(4)
    heights_f = rng.normal(164, 6.5, 900)
    heights_m = rng.normal(177, 7.2, 900)
    return dict(female_cm=heights_f, male_cm=heights_m)


# --------------------------------------------------------------------------- #
# Statistical
# --------------------------------------------------------------------------- #

def box_data():
    rng = np.random.default_rng(5)
    classes = ["Section A", "Section B", "Section C", "Section D"]
    means = [72, 81, 65, 88]
    spread = [10, 6, 14, 5]
    return {
        c: rng.normal(m, s, 45).clip(0, 100)
        for c, m, s in zip(classes, means, spread)
    }


def violin_data():
    rng = np.random.default_rng(6)
    depts = ["Engineering", "Sales", "Design", "Support"]
    means = [38, 25, 22, 30]
    return {d: np.abs(rng.gamma(4, m / 4, 200)) for d, m in zip(depts, means)}


def histogram2d_data():
    rng = np.random.default_rng(7)
    n = 1500
    temp_c = rng.normal(24, 6, n)
    sales = 40 + 3.1 * temp_c + rng.normal(0, 12, n)
    return dict(temp_c=temp_c, sales=sales)


def histogram2dcontour_data():
    rng = np.random.default_rng(8)
    n = 1600
    humidity = rng.normal(60, 15, n)
    rainfall = np.clip(0.6 * humidity - 10 + rng.normal(0, 9, n), 0, None)
    return dict(humidity=humidity, rainfall=rainfall)


def splom_data():
    rng = np.random.default_rng(9)
    n = 120
    mpg = rng.normal(28, 6, n)
    hp = 260 - 4.2 * mpg + rng.normal(0, 18, n)
    weight = 4200 - 55 * mpg + rng.normal(0, 220, n)
    accel = 4 + 0.09 * hp / 10 + rng.normal(0, 1.1, n)
    origin = rng.choice(["USA", "Japan", "EU"], size=n, p=[0.45, 0.3, 0.25])
    return dict(mpg=mpg, horsepower=hp, weight_lb=weight, accel_0_60=accel, origin=origin)


# --------------------------------------------------------------------------- #
# Part-to-whole / hierarchical
# --------------------------------------------------------------------------- #

def funnel_data():
    return dict(
        stages=["Website visits", "Product views", "Add to cart", "Checkout started", "Purchased"],
        values=[15200, 8400, 4100, 2300, 1650],
    )


def funnelarea_data():
    return dict(
        stages=["Applications", "Phone screen", "Technical interview", "Final round", "Offer extended"],
        values=[980, 540, 260, 110, 62],
    )


def waterfall_data():
    return dict(
        x=["Starting cash", "Product sales", "Services", "COGS", "OpEx", "Taxes", "Ending cash"],
        y=[320, 480, 165, -210, -140, -68, 0],
        measure=["absolute", "relative", "relative", "relative", "relative", "relative", "total"],
    )


def sunburst_data():
    labels = [
        "Company", "Engineering", "Sales", "Design",
        "Platform", "Mobile", "Data", "Enterprise", "SMB", "Product", "Brand",
    ]
    parents = [
        "", "Company", "Company", "Company",
        "Engineering", "Engineering", "Engineering", "Sales", "Sales", "Design", "Design",
    ]
    values = [120, 58, 40, 22, 26, 20, 12, 24, 16, 13, 9]
    return dict(labels=labels, parents=parents, values=values)


def treemap_data():
    labels = [
        "Retail Sales", "Electronics", "Apparel", "Home & Garden", "Groceries",
        "Phones", "Laptops", "Audio", "Men", "Women", "Kids", "Furniture", "Decor",
    ]
    parents = [
        "", "Retail Sales", "Retail Sales", "Retail Sales", "Retail Sales",
        "Electronics", "Electronics", "Electronics", "Apparel", "Apparel", "Apparel",
        "Home & Garden", "Home & Garden",
    ]
    values = [0, 0, 0, 0, 0, 210, 340, 95, 130, 175, 60, 120, 70]
    return dict(labels=labels, parents=parents, values=values)


def icicle_data():
    labels = [
        "example.com", "/blog", "/shop", "/docs",
        "/blog/post-1", "/blog/post-2", "/shop/cart", "/shop/checkout", "/docs/api", "/docs/guide",
    ]
    parents = [
        "", "example.com", "example.com", "example.com",
        "/blog", "/blog", "/shop", "/shop", "/docs", "/docs",
    ]
    values = [9800, 2600, 4300, 2900, 1500, 1100, 2400, 1900, 1700, 1200]
    return dict(labels=labels, parents=parents, values=values)


# --------------------------------------------------------------------------- #
# 2D grid / matrix
# --------------------------------------------------------------------------- #

def heatmap_data():
    rng = np.random.default_rng(10)
    tickers = ["AAPL", "MSFT", "GOOG", "AMZN", "TSLA", "NVDA", "META"]
    n = len(tickers)
    a = rng.normal(0, 1, (n, 250))
    corr = np.corrcoef(a)
    return dict(tickers=tickers, corr=corr)


def contour_data():
    x = np.linspace(-5, 5, 80)
    y = np.linspace(-5, 5, 80)
    xx, yy = np.meshgrid(x, y)
    zz = np.sin(np.sqrt(xx**2 + yy**2)) * np.exp(-0.08 * (xx**2 + yy**2)) * 12
    return dict(x=x, y=y, z=zz)


def carpet_data():
    rng = np.random.default_rng(11)
    a = np.array([0, 1, 2, 3, 4])  # normalized load
    b = np.array([0, 1, 2, 3])  # normalized speed
    x = np.array([[ai + 0.15 * bi for ai in a] for bi in b])
    y = np.array([[2 + 0.9 * bi + 0.05 * ai * bi for ai in a] for bi in b])
    return dict(a=a, b=b, x=x, y=y, rng=rng)


def contourcarpet_data(carpet):
    a, b = carpet["a"], carpet["b"]
    efficiency = np.array([[28 - 1.4 * ai + 2.1 * bi for ai in a] for bi in b])
    return dict(z=efficiency)


def scattercarpet_data(carpet):
    rng = carpet["rng"]
    idx_a = rng.integers(0, len(carpet["a"]), 14)
    idx_b = rng.uniform(0, len(carpet["b"]) - 1, 14)
    return dict(a=carpet["a"][idx_a], b=idx_b)


def image_data():
    rng = np.random.default_rng(12)
    h, w = 40, 60
    xx, yy = np.meshgrid(np.linspace(0, 1, w), np.linspace(0, 1, h))
    r = (np.sin(xx * 12) * 0.5 + 0.5) * 255
    g = (np.cos(yy * 10) * 0.5 + 0.5) * 255
    b = ((xx + yy) / 2) * 255
    noise = rng.normal(0, 8, (h, w, 3))
    img = np.stack([r, g, b], axis=-1) + noise
    return np.clip(img, 0, 255).astype(np.uint8)


# --------------------------------------------------------------------------- #
# 3D & volumetric
# --------------------------------------------------------------------------- #

def scatter3d_data():
    rng = np.random.default_rng(13)
    elements = {
        "Carbon": ((0, 0, 0), 8, "#2b2b2b"),
        "Hydrogen": (None, 4, "#e9ecef"),
        "Oxygen": (None, 3, "#e03131"),
    }
    carbon = np.array([[0, 0, 0], [1.4, 0.3, 0.1], [-1.2, 0.9, -0.4], [0.3, -1.5, 0.6]])
    hydro = carbon[:, None, :] + rng.normal(0, 0.55, (len(carbon), 3, 3))
    hydro = hydro.reshape(-1, 3)
    oxygen = carbon[:2] + rng.normal(0, 0.4, (2, 3)) + np.array([0.8, 0.8, 0.8])
    return dict(carbon=carbon, hydrogen=hydro, oxygen=oxygen)


def surface_data():
    x = np.linspace(-3, 3, 60)
    y = np.linspace(-3, 3, 60)
    xx, yy = np.meshgrid(x, y)
    zz = (np.sin(xx * 1.3) * np.cos(yy * 1.1)) * (3 - 0.25 * (xx**2 + yy**2) / 3)
    return dict(x=x, y=y, z=zz)


def mesh3d_data():
    rng = np.random.default_rng(14)
    n_theta, n_phi = 24, 14
    theta = np.linspace(0, 2 * np.pi, n_theta)
    phi = np.linspace(0, np.pi, n_phi)
    R = 2.0
    x, y, z = [], [], []
    for p in phi:
        for t in theta:
            x.append(R * np.sin(p) * np.cos(t))
            y.append(R * np.sin(p) * np.sin(t))
            z.append(R * np.cos(p))
    x, y, z = np.array(x), np.array(y), np.array(z)
    intensity = z + rng.normal(0, 0.05, z.shape)
    return dict(x=x, y=y, z=z, intensity=intensity, n_theta=n_theta, n_phi=n_phi)


def cone_data():
    x, y, z = np.meshgrid(
        np.linspace(-2, 2, 5), np.linspace(-2, 2, 5), np.linspace(-2, 2, 4)
    )
    x, y, z = x.flatten(), y.flatten(), z.flatten()
    u = -y
    v = x
    w = np.full_like(x, 0.4)
    return dict(x=x, y=y, z=z, u=u, v=v, w=w)


def streamtube_data():
    # "ij" indexing: plotly.js fails to trace this field on the default "xy"
    # ordering (renders an empty scene).
    x, y, z = np.meshgrid(
        np.linspace(-4, 4, 15), np.linspace(-4, 4, 15), np.linspace(0, 6, 12), indexing="ij"
    )
    r2 = x**2 + y**2
    # Rankine-style vortex (solid-body core, decaying outside) + an updraft
    # that is strongest at the core.
    swirl = 1.6 / (1 + 0.25 * r2)
    u = -y * swirl
    v = x * swirl
    w = 0.5 + 1.2 * np.exp(-r2 / 6)
    angles = np.linspace(0, 2 * np.pi, 6, endpoint=False)
    radii = [1.0, 2.5, 1.6, 3.2, 1.2, 2.0]
    # Rounded: float noise such as 3.9e-16 in a seed point makes plotly.js
    # silently drop every tube.
    starts = dict(
        x=[round(float(r * np.cos(a)), 2) for r, a in zip(radii, angles)],
        y=[round(float(r * np.sin(a)), 2) for r, a in zip(radii, angles)],
        z=[0.3] * len(angles),
    )
    return dict(x=x, y=y, z=z, u=u, v=v, w=w, starts=starts)


def isosurface_data():
    x, y, z = np.meshgrid(
        np.linspace(-4, 4, 22), np.linspace(-4, 4, 22), np.linspace(-4, 4, 22)
    )
    value = x**2 * 0.6 + y**2 * 0.9 + z**2 * 1.3 - 3 * np.exp(-((x - 1) ** 2 + y**2 + z**2))
    return dict(x=x, y=y, z=z, value=value)


def volume_data():
    x, y, z = np.meshgrid(
        np.linspace(-3, 3, 18), np.linspace(-3, 3, 18), np.linspace(-3, 3, 18)
    )
    value = np.exp(-((x**2 + y**2 + z**2) / 6)) * 100
    return dict(x=x, y=y, z=z, value=value)


# --------------------------------------------------------------------------- #
# Maps
# --------------------------------------------------------------------------- #

def choropleth_data():
    rng = np.random.default_rng(15)
    states = [
        "CA", "TX", "FL", "NY", "PA", "IL", "OH", "GA", "NC", "MI",
        "WA", "AZ", "MA", "CO", "OR", "TN", "NV", "UT", "MN", "WI",
    ]
    pop_density_index = rng.uniform(15, 100, len(states))
    return dict(states=states, values=pop_density_index)


def choroplethmap_data():
    rng = np.random.default_rng(16)
    states = [
        "CA", "TX", "FL", "NY", "PA", "IL", "OH", "GA", "NC", "MI",
        "WA", "AZ", "MA", "CO", "OR", "TN", "NV", "UT", "MN", "WI",
    ]
    unemployment = rng.uniform(2.5, 7.5, len(states))
    return dict(states=states, values=unemployment)


def densitymap_data():
    rng = np.random.default_rng(17)
    n = 400
    clusters = [(35.0, -118.2), (37.7, -122.4), (34.0, -118.5), (47.6, -122.3)]
    lats, lons = [], []
    for clat, clon in clusters:
        lats.append(rng.normal(clat, 0.6, n // len(clusters)))
        lons.append(rng.normal(clon, 0.6, n // len(clusters)))
    lat = np.concatenate(lats)
    lon = np.concatenate(lons)
    magnitude = rng.uniform(1.5, 6.0, lat.shape)
    return dict(lat=lat, lon=lon, magnitude=magnitude)


def scattergeo_data():
    cities = {
        "New York": (40.7, -74.0),
        "London": (51.5, -0.12),
        "Tokyo": (35.68, 139.7),
        "Sydney": (-33.87, 151.2),
        "Sao Paulo": (-23.55, -46.6),
        "Nairobi": (-1.29, 36.8),
        "Dubai": (25.2, 55.3),
    }
    hub = "New York"
    routes = [c for c in cities if c != hub]
    return dict(cities=cities, hub=hub, routes=routes)


def scattermap_data():
    rng = np.random.default_rng(18)
    center = (40.73, -73.99)
    n = 35
    lat = rng.normal(center[0], 0.03, n)
    lon = rng.normal(center[1], 0.04, n)
    rating = rng.uniform(3.2, 5.0, n)
    return dict(lat=lat, lon=lon, rating=rating)


# --------------------------------------------------------------------------- #
# Polar & alternative coordinate systems
# --------------------------------------------------------------------------- #

def barpolar_data():
    rng = np.random.default_rng(19)
    directions = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    calm = rng.uniform(5, 20, len(directions))
    breezy = rng.uniform(5, 25, len(directions))
    strong = rng.uniform(2, 15, len(directions))
    return dict(directions=directions, calm=calm, breezy=breezy, strong=strong)


def scatterpolar_data():
    categories = ["Speed", "Reliability", "Comfort", "Efficiency", "Design", "Value"]
    product_a = [8, 7, 6, 9, 8, 6]
    product_b = [6, 9, 8, 5, 7, 8]
    return dict(categories=categories, product_a=product_a, product_b=product_b)


def scatterpolargl_data():
    rng = np.random.default_rng(20)
    n = 3000
    theta = rng.uniform(0, 360, n)
    r = np.abs(np.cos(np.radians(theta * 3))) * 10 + rng.normal(0, 0.6, n)
    return dict(theta=theta, r=r)


def scatterternary_data():
    rng = np.random.default_rng(21)
    n = 60
    sand = rng.uniform(10, 80, n)
    silt = rng.uniform(10, 80, n)
    clay = 100 - sand - silt
    mask = clay > 0
    sand, silt, clay = sand[mask], silt[mask], clay[mask]
    texture = np.where(clay > 40, "Clay-rich", np.where(sand > 50, "Sandy", "Loamy"))
    return dict(sand=sand, silt=silt, clay=clay, texture=texture)


def scattersmith_data():
    rng = np.random.default_rng(22)
    n = 30
    freq = np.linspace(0.5, 5, n)
    real = 0.5 + 0.3 * np.cos(freq)
    imag = 0.4 * np.sin(freq) + rng.normal(0, 0.03, n)
    return dict(real=real, imag=imag, freq=freq)


# --------------------------------------------------------------------------- #
# Financial
# --------------------------------------------------------------------------- #

def _ohlc_walk(seed, n, start):
    rng = np.random.default_rng(seed)
    dates = np.arange(n)
    changes = rng.normal(0, 1.6, n)
    close = start + np.cumsum(changes)
    open_ = close - rng.normal(0, 1.0, n)
    high = np.maximum(open_, close) + np.abs(rng.normal(0, 0.8, n))
    low = np.minimum(open_, close) - np.abs(rng.normal(0, 0.8, n))
    return dates, open_, high, low, close


def candlestick_data():
    dates, o, h, l, c = _ohlc_walk(23, 60, 182.0)
    labels = np.datetime64("2025-01-02") + dates
    return dict(dates=labels, open=o, high=h, low=l, close=c)


def ohlc_data():
    dates, o, h, l, c = _ohlc_walk(24, 60, 74.0)
    labels = np.datetime64("2025-01-02") + dates
    return dict(dates=labels, open=o, high=h, low=l, close=c)


# --------------------------------------------------------------------------- #
# Multivariate
# --------------------------------------------------------------------------- #

def parcats_data():
    rng = np.random.default_rng(25)
    n = 400
    dept = rng.choice(["Engineering", "Sales", "Support"], n, p=[0.4, 0.35, 0.25])
    plan = rng.choice(["Free", "Pro", "Enterprise"], n, p=[0.5, 0.35, 0.15])
    satisfaction_probs = {
        "Free": [0.5, 0.35, 0.15],
        "Pro": [0.3, 0.4, 0.3],
        "Enterprise": [0.15, 0.35, 0.5],
    }
    satisfaction = [
        rng.choice(["Low", "Medium", "High"], p=satisfaction_probs[p]) for p in plan
    ]
    return dict(dept=dept, plan=plan, satisfaction=np.array(satisfaction))


def parcoords_data():
    rng = np.random.default_rng(26)
    n = 90
    mpg = rng.normal(27, 5, n)
    hp = 250 - 4 * mpg + rng.normal(0, 15, n)
    weight = 4000 - 50 * mpg + rng.normal(0, 200, n)
    price = 18000 + hp * 90 + rng.normal(0, 2500, n)
    accel = 5 + hp / 90 + rng.normal(0, 0.8, n)
    return dict(mpg=mpg, horsepower=hp, weight=weight, price=price, accel_0_60=accel)


# --------------------------------------------------------------------------- #
# Specialty
# --------------------------------------------------------------------------- #

def indicator_data():
    return dict(value=8.42, reference=7.1, target=9.0)


def sankey_data():
    labels = [
        "Coal", "Gas", "Solar", "Wind", "Nuclear",  # sources 0-4
        "Grid",  # 5
        "Residential", "Industrial", "Commercial",  # 6-8
    ]
    source = [0, 1, 2, 3, 4, 5, 5, 5]
    target = [5, 5, 5, 5, 5, 6, 7, 8]
    value = [120, 180, 60, 90, 140, 220, 260, 110]
    return dict(labels=labels, source=source, target=target, value=value)


def table_data():
    names = ["Amara Chen", "Diego Ruiz", "Freya Larsen", "Kwame Boateng", "Priya Nair", "Liam O'Connor"]
    roles = ["Product Designer", "Backend Engineer", "Data Scientist", "Sales Lead", "QA Engineer", "PM"]
    depts = ["Design", "Engineering", "Data", "Sales", "Engineering", "Product"]
    tenure = [2.4, 4.1, 1.2, 6.7, 0.8, 3.3]
    rating = ["A", "A+", "B+", "A", "B", "A"]
    return dict(names=names, roles=roles, depts=depts, tenure=tenure, rating=rating)


# --------------------------------------------------------------------------- #
# Chart variants
#
# Common chart types (Plotly Express / figure-factory recipes) that reuse one
# of the trace types above. They are built from ``go`` traces + numpy alone,
# so the helpers below stand in for the scipy / pandas routines that
# ``plotly.express`` and ``plotly.figure_factory`` would otherwise need.
# --------------------------------------------------------------------------- #

def _kde(samples, grid):
    """Gaussian kernel density estimate with Silverman's bandwidth."""
    samples = np.asarray(samples, dtype=float)
    bw = 1.06 * samples.std(ddof=1) * len(samples) ** (-1 / 5)
    z = (grid[:, None] - samples[None, :]) / bw
    return np.exp(-0.5 * z**2).sum(axis=1) / (len(samples) * bw * np.sqrt(2 * np.pi))


def _linkage(points):
    """Naive average-linkage agglomerative clustering.

    Returns a list of ``(left_id, right_id, distance, size)`` merges using the
    same id convention as ``scipy.cluster.hierarchy.linkage``: leaves are
    ``0..n-1`` and the i-th merge creates cluster ``n + i``.
    """
    n = len(points)
    dist = np.sqrt(((points[:, None, :] - points[None, :, :]) ** 2).sum(axis=-1))
    clusters = {i: [i] for i in range(n)}
    merges = []
    next_id = n
    while len(clusters) > 1:
        ids = list(clusters)
        best = None
        for a_pos, a in enumerate(ids):
            for b in ids[a_pos + 1:]:
                d = dist[np.ix_(clusters[a], clusters[b])].mean()
                if best is None or d < best[2]:
                    best = (a, b, d)
        a, b, d = best
        clusters[next_id] = clusters.pop(a) + clusters.pop(b)
        merges.append((a, b, d, len(clusters[next_id])))
        next_id += 1
    return merges


def _dendrogram_segments(merges, n_leaves):
    """Turn linkage merges into U-shaped link segments + the leaf order."""
    children = {n_leaves + i: (a, b, d) for i, (a, b, d, _) in enumerate(merges)}
    leaf_order, segments = [], []

    def walk(node):
        if node < n_leaves:
            x = 5 + 10 * len(leaf_order)
            leaf_order.append(node)
            return x, 0.0, (x, x)
        a, b, d = children[node]
        xa, ha, span_a = walk(a)
        xb, hb, span_b = walk(b)
        span = (span_a[0], span_b[1])
        segments.append(dict(x=[xa, xa, xb, xb], y=[ha, d, d, hb], height=d, span=span))
        return (xa + xb) / 2, d, span

    walk(n_leaves + len(merges) - 1)
    return segments, leaf_order


def _integrate_streamlines(field, seeds, bounds, step=0.04, n_steps=400, stop=None):
    """Trace streamlines through a 2D vector field with a midpoint (RK2) scheme."""
    (x0, x1), (y0, y1) = bounds
    lines = []
    for sx, sy in seeds:
        xs, ys = [sx], [sy]
        x, y = sx, sy
        for _ in range(n_steps):
            u, v = field(x, y)
            speed = np.hypot(u, v) or 1.0
            mx, my = x + 0.5 * step * u / speed, y + 0.5 * step * v / speed
            u, v = field(mx, my)
            speed = np.hypot(u, v) or 1.0
            x, y = x + step * u / speed, y + step * v / speed
            if not (x0 <= x <= x1 and y0 <= y <= y1) or (stop and stop(x, y)):
                break
            xs.append(x)
            ys.append(y)
        lines.append((np.array(xs), np.array(ys)))
    return lines


def _hexbin(lat, lon, size):
    """Bin points into a flat-topped hex grid in lon/lat space.

    Returns a GeoJSON FeatureCollection of the occupied hexagons plus their
    ids and point counts, ready for a ``choroplethmap`` trace. Longitudes are
    scaled by ``cos(latitude)`` so the hexagons look regular on the map.
    """
    k = np.cos(np.radians(np.mean(lat)))
    lon = lon * k
    q = (2 / 3 * lon) / size
    r = (-1 / 3 * lon + np.sqrt(3) / 3 * lat) / size
    # Cube-coordinate rounding to the nearest hex.
    s = -q - r
    rq, rr, rs = np.round(q), np.round(r), np.round(s)
    dq, dr, ds = np.abs(rq - q), np.abs(rr - r), np.abs(rs - s)
    fix_q = (dq > dr) & (dq > ds)
    fix_r = ~fix_q & (dr > ds)
    rq = np.where(fix_q, -rr - rs, rq)
    rr = np.where(fix_r, -rq - rs, rr)
    keys, counts = np.unique(np.stack([rq, rr], axis=1).astype(int), axis=0, return_counts=True)
    features, ids = [], []
    for (hq, hr), _ in zip(keys, counts):
        cx = size * 3 / 2 * hq
        cy = size * np.sqrt(3) * (hr + hq / 2)
        angles = np.radians(np.arange(0, 361, 60))
        ring = [[float((cx + size * np.cos(a)) / k), float(cy + size * np.sin(a))] for a in angles]
        hex_id = f"{hq}_{hr}"
        ids.append(hex_id)
        features.append(dict(type="Feature", id=hex_id, properties={}, geometry=dict(type="Polygon", coordinates=[ring])))
    return dict(type="FeatureCollection", features=features), ids, counts


def line_data():
    rng = np.random.default_rng(101)
    months = np.arange("2024-01", "2026-01", dtype="datetime64[M]").astype(str)
    apps = {"Orbit": (42, 2.4), "Pulse": (65, 0.6), "Nimbus": (18, 3.8), "Quill": (30, -0.5)}
    out = {}
    for name, (start, growth) in apps.items():
        trend = start + growth * np.arange(len(months))
        seasonal = 4 * np.sin(np.arange(len(months)) / 12 * 2 * np.pi)
        out[name] = np.round(trend + seasonal + rng.normal(0, 1.8, len(months)), 1)
    launch_idx = 14
    return dict(months=months, series=out, launch_idx=launch_idx)


def area_data():
    rng = np.random.default_rng(102)
    years = np.arange(2010, 2031)
    t = (years - years[0]) / (years[-1] - years[0])
    sources = {
        "Coal": 42 - 30 * t,
        "Natural gas": 22 + 4 * np.sin(np.pi * t),
        "Nuclear": 11 - 2 * t,
        "Hydro": 9 + 1 * t,
        "Wind": 2 + 16 * t**1.3,
        "Solar": 0.5 + 19 * t**1.8,
    }
    raw = {k: np.clip(v + rng.normal(0, 0.4, len(years)), 0.1, None) for k, v in sources.items()}
    total = sum(raw.values())
    shares = {k: np.round(100 * v / total, 2) for k, v in raw.items()}
    return dict(years=years, shares=shares, forecast_from=2025)


def error_band_data():
    rng = np.random.default_rng(103)
    epochs = np.arange(1, 61)
    runs = {}
    for lr, (floor, speed, noise) in {"lr = 1e-2": (0.42, 0.22, 0.09), "lr = 3e-3": (0.28, 0.11, 0.05), "lr = 1e-3": (0.33, 0.05, 0.03)}.items():
        seeds = floor + (2.3 - floor) * np.exp(-speed * epochs[None, :]) + rng.normal(0, noise, (8, len(epochs)))
        runs[lr] = dict(mean=seeds.mean(axis=0), std=seeds.std(axis=0))
    return dict(epochs=epochs, runs=runs)


def strip_data():
    rng = np.random.default_rng(104)
    servers = {"eu-west": (120, 18), "eu-north": (135, 25), "us-east": (98, 14), "us-west": (110, 40), "ap-south": (180, 30)}
    out = {}
    for name, (mu, sigma) in servers.items():
        lat = rng.lognormal(np.log(mu), sigma / mu, 70)
        spikes = rng.random(70) < 0.05
        out[name] = np.round(np.where(spikes, lat * rng.uniform(2.2, 3.5, 70), lat), 1)
    return dict(latency=out, slo=250)


def ecdf_data():
    rng = np.random.default_rng(105)
    couriers = {
        "SwiftShip": rng.gamma(4.0, 0.55, 300),
        "ParcelPro": rng.gamma(2.2, 1.1, 300),
        "BudgetPost": rng.gamma(6.0, 0.75, 300),
    }
    return dict(days=couriers, target=3.0)


def distplot_data():
    rng = np.random.default_rng(106)
    groups = {
        "Cohort A": rng.normal(68, 9, 220),
        "Cohort B": np.concatenate([rng.normal(58, 6, 120), rng.normal(80, 5, 90)]),
        "Cohort C": rng.normal(75, 12, 180).clip(20, 100),
    }
    grid = np.linspace(20, 105, 300)
    kde = {k: _kde(v, grid) for k, v in groups.items()}
    return dict(groups=groups, grid=grid, kde=kde)


def density_marginals_data():
    rng = np.random.default_rng(107)
    a = rng.multivariate_normal([3.0, 62], [[0.6, 2.4], [2.4, 40]], 450)
    b = rng.multivariate_normal([6.5, 78], [[1.0, -2.0], [-2.0, 25]], 300)
    pts = np.vstack([a, b])
    return dict(sleep_hours=pts[:, 0] + 2.5, focus_score=pts[:, 1])


def annotated_heatmap_data():
    rng = np.random.default_rng(108)
    features = ["Temp", "Humidity", "Wind", "Pressure", "UV index", "Rainfall", "Visibility"]
    n = 400
    temp = rng.normal(0, 1, n)
    humidity = -0.55 * temp + rng.normal(0, 0.8, n)
    wind = rng.normal(0, 1, n)
    pressure = -0.6 * wind + 0.2 * temp + rng.normal(0, 0.7, n)
    uv = 0.8 * temp - 0.3 * humidity + rng.normal(0, 0.5, n)
    rain = 0.7 * humidity - 0.5 * pressure + rng.normal(0, 0.6, n)
    visibility = -0.65 * rain - 0.3 * humidity + rng.normal(0, 0.6, n)
    corr = np.corrcoef(np.vstack([temp, humidity, wind, pressure, uv, rain, visibility]))
    return dict(features=features, corr=corr)


def dendrogram_data():
    rng = np.random.default_rng(109)
    centers = np.array([[0, 0, 0, 0], [4, 4, 0, 1], [0, 5, 5, 3]], dtype=float)
    labels, points = [], []
    for c_idx, center in enumerate(centers):
        for k in range(5 if c_idx != 1 else 4):
            points.append(center + rng.normal(0, 0.9, 4))
            labels.append(f"S{len(labels) + 1:02d}")
    points = np.array(points)
    merges = _linkage(points)
    segments, leaf_order = _dendrogram_segments(merges, len(points))
    return dict(labels=labels, segments=segments, leaf_order=leaf_order, threshold=4.0)


def quiver_data():
    x, y = np.meshgrid(np.linspace(-2, 2, 17), np.linspace(-1.5, 1.5, 13))
    # Two counter-rotating vortices plus a gentle uniform drift.
    vortices = [(-0.9, 0.0, 1.0), (0.9, 0.0, -1.0)]
    u = np.full_like(x, 0.25)
    v = np.zeros_like(y)
    for vx, vy, strength in vortices:
        dx, dy = x - vx, y - vy
        r2 = dx**2 + dy**2 + 0.15
        u += -strength * dy / r2
        v += strength * dx / r2
    return dict(x=x.ravel(), y=y.ravel(), u=u.ravel(), v=v.ravel(), vortices=vortices)


def streamline_data():
    radius, speed = 0.6, 1.0

    def field(x, y):
        r2 = x * x + y * y
        if r2 < 1e-9:
            return 0.0, 0.0
        r4 = r2 * r2
        u = speed * (1 - radius**2 * (x * x - y * y) / r4)
        v = -speed * 2 * radius**2 * x * y / r4
        return u, v

    seeds = [(-3.0, y) for y in np.linspace(-1.8, 1.8, 21)]
    lines = _integrate_streamlines(
        field, seeds, bounds=((-3.0, 3.0), (-2.4, 2.4)), step=0.03, n_steps=500,
        stop=lambda x, y: x * x + y * y < radius**2 * 1.02,
    )
    speeds = [float(np.max([np.hypot(*field(px, py)) for px, py in zip(xs, ys)])) for xs, ys in lines]
    return dict(lines=lines, speeds=speeds, radius=radius)


def line3d_data():
    rng = np.random.default_rng(110)
    sigma, rho, beta = 10.0, 28.0, 8 / 3
    dt, n = 0.008, 4000
    trajectories = {}
    for name, start in {"Run A": np.array([1.0, 1.0, 1.0]), "Run B": np.array([1.0, 1.0, 1.0]) + rng.normal(0, 1e-3, 3)}.items():
        xyz = np.empty((n, 3))
        xyz[0] = start
        for i in range(1, n):
            x, y, z = xyz[i - 1]
            dx = np.array([sigma * (y - x), x * (rho - z) - y, x * y - beta * z])
            mid = xyz[i - 1] + 0.5 * dt * dx
            x, y, z = mid
            dmid = np.array([sigma * (y - x), x * (rho - z) - y, x * y - beta * z])
            xyz[i] = xyz[i - 1] + dt * dmid
        trajectories[name] = xyz
    return dict(trajectories=trajectories, t=np.arange(n) * dt)


def trisurf_data():
    u, v = np.meshgrid(np.linspace(0, 2 * np.pi, 72), np.linspace(-1, 1, 12))
    u, v = u.ravel(), v.ravel()
    x = (1 + 0.5 * v * np.cos(u / 2)) * np.cos(u)
    y = (1 + 0.5 * v * np.cos(u / 2)) * np.sin(u)
    z = 0.5 * v * np.sin(u / 2)
    n_u, n_v = 72, 12
    i, j, k = [], [], []
    for row in range(n_v - 1):
        for col in range(n_u - 1):
            a = row * n_u + col
            b, c, d = a + 1, a + n_u, a + n_u + 1
            i += [a, b]
            j += [b, d]
            k += [c, c]
    return dict(x=x, y=y, z=z, i=i, j=j, k=k)


def line_geo_data():
    lanes = {
        "Asia → Europe (Suez)": [(31.2, 121.5), (22.3, 114.2), (1.3, 103.8), (6.0, 80.0), (12.6, 43.4), (29.9, 32.6), (36.0, 14.0), (36.1, -5.4), (51.9, 4.5)],
        "Asia → US West": [(35.4, 139.7), (40.0, 165.0), (45.0, -170.0), (40.0, -140.0), (33.7, -118.3)],
        "Europe → US East": [(51.9, 4.5), (50.0, -5.0), (45.0, -30.0), (41.0, -55.0), (40.7, -74.0)],
        "Brazil → China (Cape)": [(-23.9, -46.3), (-30.0, -20.0), (-34.4, 18.5), (-25.0, 55.0), (-6.0, 80.0), (1.3, 103.8), (31.2, 121.5)],
    }
    teu = {"Asia → Europe (Suez)": 24.1, "Asia → US West": 19.6, "Europe → US East": 8.3, "Brazil → China (Cape)": 5.2}
    return dict(lanes=lanes, teu=teu)


def line_map_data():
    rng = np.random.default_rng(111)
    n = 140
    t = np.linspace(0, 2 * np.pi, n)
    lat = 48.8566 + 0.028 * np.sin(t) + 0.008 * np.sin(3 * t) + rng.normal(0, 0.00015, n)
    lon = 2.3522 + 0.042 * np.cos(t) + 0.01 * np.cos(2 * t) + rng.normal(0, 0.0002, n)
    elevation = 40 + 25 * np.sin(2 * t + 0.8) + rng.normal(0, 0.3, n)
    pace = 5.2 + 0.35 * np.gradient(elevation) + rng.normal(0, 0.05, n)
    dist = np.concatenate([[0], np.cumsum(np.hypot(np.diff(lat) * 111.0, np.diff(lon) * 73.0))])
    return dict(lat=lat, lon=lon, pace=pace, elevation=elevation, km=dist)


def hexbin_map_data():
    rng = np.random.default_rng(112)
    hubs = [(51.507, -0.128, 0.025, 700), (51.515, -0.075, 0.015, 450), (51.501, -0.19, 0.02, 300), (51.54, -0.10, 0.03, 250)]
    lat = np.concatenate([rng.normal(a, s, k) for a, _, s, k in hubs])
    lon = np.concatenate([rng.normal(o, s * 1.6, k) for _, o, s, k in hubs])
    geojson, ids, counts = _hexbin(lat, lon, size=0.008)
    return dict(geojson=geojson, ids=ids, counts=counts, n_points=len(lat))


def line_polar_data():
    rng = np.random.default_rng(113)
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    phase = np.arange(12) / 12 * 2 * np.pi
    cities = {
        "Reykjavík": (4.5, 6.5, 0.0),
        "Montréal": (6.5, 16.0, 0.0),
        "Cairo": (22.5, 7.5, 0.0),
        "Sydney": (18.0, 4.5, np.pi),
    }
    temps = {c: np.round(m - a * np.cos(phase - 0.35 + shift) + rng.normal(0, 0.6, 12), 1) for c, (m, a, shift) in cities.items()}
    return dict(months=months, temps=temps)


def line_ternary_data():
    rng = np.random.default_rng(114)
    eq = np.array([0.30, 0.45, 0.25])
    starts = {"Batch 1": [0.85, 0.10, 0.05], "Batch 2": [0.10, 0.80, 0.10], "Batch 3": [0.15, 0.15, 0.70], "Batch 4": [0.55, 0.05, 0.40]}
    t = np.linspace(0, 6, 40)
    paths = {}
    for name, s in starts.items():
        s = np.array(s)
        curl = np.array([np.sin(1.4 * t), np.cos(1.1 * t), -np.sin(1.4 * t) - np.cos(1.1 * t)]).T * 0.04 * np.exp(-0.4 * t)[:, None]
        comp = eq + (s - eq) * np.exp(-0.6 * t)[:, None] + curl + rng.normal(0, 0.003, (len(t), 3))
        comp = np.clip(comp, 0.001, None)
        paths[name] = 100 * comp / comp.sum(axis=1, keepdims=True)
    return dict(paths=paths, t=t, eq=100 * eq)


def gantt_data():
    rng = np.random.default_rng(115)
    tasks = [
        ("Discovery", "Research", "2026-01-05", 14), ("User interviews", "Research", "2026-01-12", 12),
        ("Wireframes", "Design", "2026-01-22", 10), ("Visual design", "Design", "2026-02-02", 16),
        ("API scaffolding", "Engineering", "2026-01-26", 15), ("Frontend build", "Engineering", "2026-02-12", 28),
        ("Integrations", "Engineering", "2026-03-02", 18), ("QA & bug bash", "Launch", "2026-03-18", 10),
        ("Beta rollout", "Launch", "2026-03-30", 7), ("GA launch", "Launch", "2026-04-08", 2),
    ]
    today = np.datetime64("2026-02-20")
    rows = []
    for name, phase, start, days in tasks:
        s = np.datetime64(start)
        e = s + np.timedelta64(days, "D")
        progress = float(np.clip((today - s) / (e - s), 0, 1))
        rows.append(dict(task=name, phase=phase, start=str(s), end=str(e), days=days, progress=round(progress * 100), owner=rng.choice(["AK", "BL", "CM", "DN"])))
    return dict(rows=rows, today=str(today))


def bullet_data():
    return dict(kpis=[
        dict(name="Revenue", unit="$k", ranges=[150, 225, 300], actual=268, target=250),
        dict(name="Profit", unit="%", ranges=[20, 25, 30], actual=22.5, target=26),
        dict(name="Avg order", unit="$", ranges=[350, 500, 600], actual=410, target=550),
        dict(name="New customers", unit="", ranges=[1400, 2000, 2500], actual=1650, target=2100),
        dict(name="Satisfaction", unit="/5", ranges=[3.5, 4.25, 5], actual=4.6, target=4.4),
    ])
