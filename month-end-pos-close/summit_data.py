"""
Fake data for the Jumpstart 2027 webinar demos.

Company: Summit & Pine Outfitters, a fictional outdoor-gear retailer.
  - 8 stores in 3 regions, plus an online store
  - 2 distribution centers that ship online orders
  - Fiscal year = calendar year, so year-end close is Dec 31

Every number here is generated from a fixed seed. No customer data.
This file is copied into each app folder so each app deploys on its own.
"""
from __future__ import annotations

import hashlib
import math
from functools import lru_cache
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

COMPANY = "Summit & Pine Outfitters"
SEED = 2027

STORES = pd.DataFrame(
    [
        ("S01", "Denver Flagship", "Mountain", 1.45),
        ("S02", "Boulder", "Mountain", 0.95),
        ("S03", "Salt Lake City", "Mountain", 1.05),
        ("S04", "Seattle", "Pacific", 1.25),
        ("S05", "Portland", "Pacific", 1.00),
        ("S06", "Bend", "Pacific", 0.70),
        ("S07", "Burlington", "Northeast", 0.80),
        ("S08", "Portland ME", "Northeast", 0.75),
        ("WEB", "Online", "Online", 1.90),
    ],
    columns=["store_id", "store_name", "region", "size_factor"],
)

# category, subcategory, avg unit price, gross margin, peak month (1-12)
CATALOG = pd.DataFrame(
    [
        ("Camping", "Tents", 289, 0.42, 6),
        ("Camping", "Sleeping Bags", 159, 0.45, 7),
        ("Camping", "Stoves", 89, 0.48, 7),
        ("Apparel", "Insulated Jackets", 229, 0.55, 12),
        ("Apparel", "Base Layers", 69, 0.60, 11),
        ("Apparel", "Hiking Boots", 179, 0.47, 9),
        ("Climbing", "Ropes", 199, 0.38, 5),
        ("Climbing", "Harnesses", 79, 0.44, 5),
        ("Climbing", "Helmets", 89, 0.43, 6),
        ("Winter", "Skis", 549, 0.35, 12),
        ("Winter", "Snowshoes", 189, 0.41, 1),
        ("Winter", "Goggles", 129, 0.52, 12),
        ("Water", "Kayaks", 899, 0.30, 7),
        ("Water", "PFDs", 99, 0.46, 7),
        ("Water", "Paddles", 129, 0.44, 6),
    ],
    columns=["category", "subcategory", "unit_price", "margin", "peak_month"],
)

DISTRIBUTION_CENTERS = ["DC-East (Columbus)", "DC-West (Reno)"]


def _seasonality(day: pd.Timestamp, peak_month: int) -> float:
    """A smooth yearly curve that peaks in peak_month."""
    angle = 2 * math.pi * (day.day_of_year / 365.25 - (peak_month - 0.5) / 12)
    return 1.0 + 0.55 * math.cos(angle)


def _holiday_boost(day: pd.Timestamp) -> float:
    """Black Friday weekend, Cyber Monday, and the December run-up."""
    year = day.year
    nov1 = date(year, 11, 1)
    thanksgiving = nov1 + timedelta(days=(3 - nov1.weekday()) % 7 + 21)
    black_friday = pd.Timestamp(thanksgiving + timedelta(days=1))
    if black_friday <= day <= black_friday + pd.Timedelta(days=3):
        return 2.6
    if day.month == 12 and day.day <= 22:
        return 1.5
    return 1.0


def sales_history(start: str = "2025-01-01", end: str = "2026-12-09") -> pd.DataFrame:
    """Daily sales by store and subcategory: the clean table App 1 publishes and App 2 reads."""
    rng = np.random.default_rng(SEED)
    days = pd.date_range(start, end, freq="D")
    rows = []
    for d in days:
        weekend = 1.25 if d.dayofweek >= 5 else 1.0
        years_in = (d - days[0]).days / 365
        holiday = _holiday_boost(d)
        for _, s in STORES.iterrows():
            # Story: online grows fastest, Mountain is steady, Northeast is soft.
            yoy = {"Online": 0.19, "Mountain": 0.07, "Pacific": 0.05, "Northeast": -0.03}[s.region]
            growth = 1.0 + yoy * years_in
            web_boost = 1.4 if (s.store_id == "WEB" and holiday > 1) else 1.0
            for _, c in CATALOG.iterrows():
                base = 4.0 * s.size_factor * _seasonality(d, c.peak_month)
                lam = base * weekend * growth * holiday * web_boost * (180 / c.unit_price) ** 0.6
                units = rng.poisson(max(lam, 0.05))
                if units == 0:
                    continue
                price = c.unit_price * rng.uniform(0.9, 1.05)
                if holiday > 2:
                    # Black Friday discounting went deeper in 2026, which squeezes margin.
                    price *= 0.70 if d.year == 2026 else 0.82
                elif d.year == 2026 and c.category == "Apparel":
                    price *= 0.96  # promo-heavy apparel year
                revenue = units * price
                cost = units * c.unit_price * (1 - c.margin)
                rows.append(
                    (d, s.store_id, s.store_name, s.region, c.category, c.subcategory,
                     units, round(revenue, 2), round(cost, 2))
                )
    df = pd.DataFrame(
        rows,
        columns=["date", "store_id", "store_name", "region", "category", "subcategory",
                 "units", "revenue", "cost"],
    )
    df["gross_profit"] = df["revenue"] - df["cost"]
    return df


@lru_cache(maxsize=1)
def _history() -> pd.DataFrame:
    """sales_history() with App 2's default range, computed once."""
    return sales_history()


# Product and store that exist in the business but not in the reference data,
# so every close file since they appeared has rows the pipeline can't accept.
HAMMOCKS_LAUNCH = "2026-03-01"   # new product line, never added to CATALOG
S09_OPENING = "2026-10-15"       # Missoula store, never added to STORES
S09_SUBCATS = ["Insulated Jackets", "Base Layers", "Hiking Boots", "Skis", "Goggles", "Snowshoes"]


def raw_pos_export(month: str) -> pd.DataFrame:
    """
    One month's point-of-sale close file ("YYYY-MM"), the file App 1 cleans.

    Each row is one store's daily sales of one subcategory. The rows come from
    sales_history(), the same data App 2 shows, so published revenue reconciles
    with the dashboard: App 2's revenue for the month = revenue published here
    + revenue on quarantined rows that belong to known stores and products.

    Problems are planted on purpose so the pipeline has something to catch.
    How many of each appears changes from month to month (seeded by the month):
      - duplicated rows (the POS vendor resends a page; worst in November)
      - store codes in mixed case or missing
      - amounts as strings with "$" and ","
      - mixed date formats
      - returns logged as negative quantities
      - GIFT-CARD and TEST-ITEM lines that are not products
      - Hammocks, a real product sold since March 2026 that is not in the catalog
      - store S09 (Missoula), open since 15 Oct 2026 but not in the store master
      - on some months: zero quantities, voided $0.00 lines, and late postings
        dated in the previous month
    """
    seed = int(hashlib.md5(month.encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    first = pd.Timestamp(f"{month}-01")
    last = first + pd.offsets.MonthEnd(0)
    tag = month.replace("-", "")
    prices = dict(zip(CATALOG.subcategory, CATALOG.unit_price))
    # Some months the file is fairly clean, some months a store's tills misbehave.
    severity = rng.choice([0.4, 0.8, 1.3, 2.2], p=[0.3, 0.3, 0.25, 0.15])

    h = _history()
    h = h[(h.date >= first) & (h.date <= last)]
    df = pd.DataFrame({
        "txn_date": h.date.dt.strftime("%Y-%m-%d").to_numpy(),
        "store_code": h.store_id.to_numpy(dtype=object),
        "sku_group": h.subcategory.to_numpy(dtype=object),
        "qty": h.units.to_numpy(),
        "amount": h.revenue.to_numpy(),
    })
    n = len(df)

    def lines(k, stores, items, dates, qty_low=1, qty_high=4):
        """k extra lines for the given stores / items / dates (each picked at random)."""
        k = int(k)
        q = rng.integers(qty_low, qty_high + 1, k)
        it = rng.choice(items, k)
        return pd.DataFrame({
            "txn_date": rng.choice(dates, k),
            "store_code": rng.choice(stores, k),
            "sku_group": it,
            "qty": q,
            "amount": [round(prices.get(i, 79) * x * rng.uniform(0.9, 1.05), 2) for i, x in zip(it, q)],
        })

    days = pd.date_range(first, last).strftime("%Y-%m-%d").to_numpy()
    extra = []
    # Returns: new lines with a negative quantity and a positive refund amount.
    ret = df.loc[rng.choice(n, int(n * rng.uniform(0.015, 0.035)), replace=False)].copy()
    ret["qty"] = -rng.integers(1, 3, len(ret))
    ret["amount"] = [round(prices[i] * -q * rng.uniform(0.9, 1.0), 2) for i, q in zip(ret.sku_group, ret.qty)]
    extra.append(ret)
    # Not products: gift-card sales and test transactions from the tills.
    extra.append(lines(round(rng.integers(1, 9) * severity), STORES.store_id, ["GIFT-CARD"], days))
    extra.append(lines(round(rng.integers(0, 6) * severity), STORES.store_id, ["TEST-ITEM"], days))
    # Hammocks: real sales, missing from the catalog. Peaks in summer.
    if first >= pd.Timestamp(HAMMOCKS_LAUNCH):
        k = 30 * _seasonality(first + pd.Timedelta(days=14), 7)
        extra.append(lines(rng.poisson(k), STORES.store_id, ["Hammocks"], days))
    # S09: a new store, open from S09_OPENING, missing from the store master.
    open_days = days[days >= S09_OPENING]
    if len(open_days):
        extra.append(lines(len(open_days) * 3, ["S09"], S09_SUBCATS, open_days))
    # Voided sales: lines the till recorded at $0.00.
    if rng.random() < 0.5:
        void = lines(round(rng.integers(1, 6) * severity), STORES.store_id, CATALOG.subcategory, days)
        extra.append(void.assign(amount=0.0))
    df = pd.concat([df, *extra], ignore_index=True)
    n = len(df)

    def pick(k):
        return rng.choice(n, int(k), replace=False)

    def bad(low, high):
        """Rows to damage: more on bad months, fewer on clean ones."""
        return pick(round(rng.integers(low, high + 1) * severity))

    def sometimes(chance, low, high):
        return bad(low, high) if rng.random() < chance else pick(0)

    lower = pick(n * rng.uniform(0.02, 0.08))
    df.loc[lower, "store_code"] = df.loc[lower, "store_code"].str.lower()
    df.loc[bad(3, 25), "store_code"] = None
    df.loc[sometimes(0.6, 2, 14), "txn_date"] = (first - pd.Timedelta(days=1)).strftime("%Y-%m-%d")  # late postings
    df.loc[sometimes(0.4, 1, 6), "qty"] = 0
    df["amount"] = df["amount"].map("${:,.2f}".format)
    us = pick(n * rng.uniform(0.05, 0.30))
    df.loc[us, "txn_date"] = pd.to_datetime(df.loc[us, "txn_date"]).dt.strftime("%m/%d/%Y")

    df.insert(0, "txn_id", [f"M{tag}-{i:05d}" for i in range(n)])
    dupe_rate = rng.uniform(0.004, 0.03) * (2.5 if first.month == 11 else 1)  # Black Friday resends
    df = pd.concat([df, df.loc[pick(n * dupe_rate)]])
    return df.sample(frac=1, random_state=seed % 2**32).reset_index(drop=True)


def available_batches(n: int = 11, last: str = "2026-11") -> list[str]:
    """Monthly close files, newest first: "2026-11", "2026-10", ..."""
    end = pd.Period(last, freq="M")
    return [str(end - i) for i in range(n)]


# ---------------------------------------------------------------------------
# Real-time feed for App 3. Every value is a pure function of the timestamp,
# so any worker process (or an MCP call) computes the same number for "now".
# ---------------------------------------------------------------------------

def _noise(key: str, t: int) -> float:
    h = hashlib.md5(f"{key}:{t}".encode()).hexdigest()
    return int(h[:8], 16) / 0xFFFFFFFF  # 0..1


def fulfillment_snapshot(ts: datetime | None = None) -> dict:
    """Orders, backlog and pick rate at each distribution center at second ts."""
    ts = ts or datetime.now()
    t = int(ts.timestamp())
    minute_of_day = ts.hour * 60 + ts.minute
    # Daily demand curve: quiet overnight, lunch peak, evening peak.
    demand = 1 + 0.6 * math.sin(math.pi * (minute_of_day - 420) / 720)
    out = {"timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"), "centers": {}}
    for i, dc in enumerate(DISTRIBUTION_CENTERS):
        # A slow 6-minute wave so the backlog climbs and recovers during a demo.
        wave = math.sin(2 * math.pi * (t % 360) / 360 + i * 1.7)
        orders = max(0, round(38 * demand * (1 + 0.35 * wave) + 10 * (_noise(dc, t) - 0.5)))
        pick_rate = round(40 + 6 * (_noise(dc + "p", t) - 0.5) - (8 if wave > 0.8 else 0))
        backlog = max(0, round(220 + 520 * max(wave, -0.3) + 30 * _noise(dc + "b", t)))
        late_risk = round(min(99, max(1, (backlog - 300) / 6 + 5)), 1)
        out["centers"][dc] = {
            "orders_per_min": orders,
            "picks_per_min": pick_rate,
            "backlog": backlog,
            "late_shipment_risk_pct": late_risk,
        }
    return out


# ---------------------------------------------------------------------------
# Who is looking at the app. On Dash Enterprise (viewer access Restricted or
# Authenticated) dash-enterprise-auth returns the signed-in user. Locally it
# falls back to a placeholder so the apps still run on a laptop.
# Must be called from inside a callback.
# ---------------------------------------------------------------------------

def current_user() -> str:
    try:
        import dash_enterprise_auth as auth  # installed on Dash Enterprise via dash-enterprise-libraries
        return auth.get_username() or "unknown"
    except Exception:
        return "local-dev (not signed in)"
