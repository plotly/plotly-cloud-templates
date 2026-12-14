"""Generate 100% synthetic Bloomberg-shaped portfolio data into ./data/*.csv.

All securities, issuers and the benchmark are fictional. Column names use Bloomberg
field mnemonics (PX_LAST, CHG_PCT_1D, GICS_SECTOR_NAME, ...) so a blpapi / Data License
pull can replace these CSVs without changing app.py. Lower-case columns (security,
port_weight, bench_weight, asset_class) are portfolio attributes from the PM's own book.

Built-in stories:
  1. Information Technology is ~10 pts overweight; it outperformed in 2025, then sold
     off in Sep-Oct 2026 and now drives most of the tracking error.
  2. Europe (GB/DE/FR/NL/CH) has a ~15% regional drawdown from late Jul to mid Oct 2026,
     and the portfolio is overweight Europe.
  3. NRTH US Equity (Northwind Semiconductor) is 6.5% of the book vs 2.0% in the
     benchmark, very volatile, and fell hard over the last week (incl. today).
Re-running with the same SEED reproduces identical files.
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 41
TODAY = pd.Timestamp("2026-11-10")
START = pd.Timestamp("2024-11-11")
BENCH = "NBMA Index"  # fictional "Northbridge Multi-Asset 60/40" benchmark
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
rng = np.random.default_rng(SEED)

DATES = pd.bdate_range(START, TODAY)
T = len(DATES)

# ---------------------------------------------------------------- universe
EXCH = {"US": "US", "CA": "CN", "GB": "LN", "DE": "GR", "FR": "FP", "NL": "NA",
        "CH": "SW", "AU": "AU", "SG": "SP", "BR": "BZ", "IN": "IN"}
CRNCY = {"US": "USD", "CA": "CAD", "GB": "GBP", "DE": "EUR", "FR": "EUR", "NL": "EUR",
         "CH": "CHF", "AU": "AUD", "SG": "SGD", "BR": "BRL", "IN": "INR"}
REGION = {"US": "North America", "CA": "North America", "GB": "Europe", "DE": "Europe",
          "FR": "Europe", "NL": "Europe", "CH": "Europe", "AU": "Asia Pacific",
          "SG": "Asia Pacific", "BR": "Emerging", "IN": "Emerging"}
COUNTRY_P = {"US": 0.50, "CA": 0.06, "GB": 0.08, "DE": 0.07, "FR": 0.06, "NL": 0.04,
             "CH": 0.04, "AU": 0.05, "SG": 0.03, "BR": 0.03, "IN": 0.04}

# (name, GICS sector, country) for equities — fictional companies
EQUITIES = [
    ("Northwind Semiconductor", "Information Technology", "US"),
    ("Lumenfield Software", "Information Technology", "US"),
    ("Quantaris Systems", "Information Technology", "US"),
    ("Vertexa Cloud", "Information Technology", "US"),
    ("Cobaltline Networks", "Information Technology", "NL"),
    ("Brightgate Devices", "Information Technology", "DE"),
    ("Orionpeak Data", "Information Technology", "IN"),
    ("Silverbank Holdings", "Financials", "US"),
    ("Harborstone Capital", "Financials", "GB"),
    ("Meridian Assurance", "Financials", "CH"),
    ("Pioneerpoint Bancorp", "Financials", "CA"),
    ("Granitebridge Financial", "Financials", "AU"),
    ("Cedarwave Payments", "Financials", "BR"),
    ("Evergreen Biosciences", "Health Care", "US"),
    ("Aurora Medical", "Health Care", "US"),
    ("Polaris Therapeutics", "Health Care", "CH"),
    ("Redwood Diagnostics", "Health Care", "GB"),
    ("Crescent Health", "Health Care", "FR"),
    ("Atlasworks Industries", "Industrials", "US"),
    ("Ironfield Machining", "Industrials", "DE"),
    ("Summitline Freight", "Industrials", "US"),
    ("Falconridge Aerospace", "Industrials", "FR"),
    ("Harbor Logistics", "Industrials", "SG"),
    ("Novapeak Retail", "Consumer Discretionary", "US"),
    ("Bluestone Motors", "Consumer Discretionary", "DE"),
    ("Orchid Outfitters", "Consumer Discretionary", "GB"),
    ("Brightwave Travel", "Consumer Discretionary", "US"),
    ("Streamline Media", "Communication Services", "US"),
    ("Pulsenet Telecom", "Communication Services", "NL"),
    ("Vistacast Studios", "Communication Services", "US"),
    ("Goldfield Foods", "Consumer Staples", "US"),
    ("Clearspring Beverages", "Consumer Staples", "GB"),
    ("Harvestline Grocers", "Consumer Staples", "CA"),
    ("Northstar Energy", "Energy", "US"),
    ("Deepwell Petroleum", "Energy", "CA"),
    ("Sunridge Renewables", "Energy", "IN"),
    ("Copperline Mining", "Materials", "AU"),
    ("Silica Chemicals", "Materials", "DE"),
    ("Basalt Materials", "Materials", "BR"),
    ("Brightwater Utilities", "Utilities", "US"),
    ("Tidewater Power", "Utilities", "GB"),
    ("Lakeshore Electric", "Utilities", "US"),
    ("Keystone Grid", "Utilities", "FR"),
    ("Orbital Robotics", "Information Technology", "US"),
    ("Quillstone Analytics", "Information Technology", "GB"),
]
BENCH_ONLY = [  # in the benchmark, not held → Real Estate underweight
    ("Parkline Realty", "Real Estate", "US"),
    ("Towerbridge REIT", "Real Estate", "AU"),
    ("Cityfield Properties", "Real Estate", "GB"),
]
# corporate bonds: (issuer, sector, country, coupon, maturity)
BONDS = [
    ("Silverbank Holdings", "Financials", "US", 4.75, "03/15/31"),
    ("Harborstone Capital", "Financials", "GB", 5.125, "06/30/33"),
    ("Pioneerpoint Bancorp", "Financials", "CA", 4.25, "09/01/29"),
    ("Brightwater Utilities", "Utilities", "US", 5.0, "01/15/36"),
    ("Lakeshore Electric", "Utilities", "US", 4.5, "11/01/34"),
    ("Tidewater Power", "Utilities", "GB", 5.375, "04/15/38"),
    ("Atlasworks Industries", "Industrials", "US", 4.0, "07/15/30"),
    ("Summitline Freight", "Industrials", "US", 5.25, "02/01/32"),
    ("Northstar Energy", "Energy", "US", 5.875, "05/15/35"),
    ("Goldfield Foods", "Consumer Staples", "US", 3.875, "10/01/28"),
    ("Evergreen Biosciences", "Health Care", "US", 4.625, "08/15/33"),
    ("Streamline Media", "Communication Services", "US", 6.0, "12/01/31"),
    ("Copperline Mining", "Materials", "AU", 5.5, "03/01/30"),
    ("Keystone Grid", "Utilities", "FR", 4.125, "06/15/37"),
]


def ticker(name: str, used: set) -> str:
    letters = "".join(c for c in name.upper() if c.isalpha())
    words = [w.upper() for w in name.split()]
    cands = [letters[:4], words[0][:3] + words[-1][0], words[0][:2] + words[-1][:2],
             letters[:3] + letters[-1], letters[0] + letters[2:5]]
    for c in cands:
        if c not in used:
            used.add(c)
            return c
    raise ValueError(name)


used = {"NRTH"}
rows = []
for i, (name, sector, ctry) in enumerate(EQUITIES + BENCH_ONLY):
    tk = "NRTH" if name.startswith("Northwind") else ticker(name, used)
    rows.append(dict(security=f"{tk} {EXCH[ctry]} Equity", NAME=name.upper(), asset_class="Equity",
                     GICS_SECTOR_NAME=sector, COUNTRY_ISO=ctry, CRNCY=CRNCY[ctry],
                     held=i < len(EQUITIES)))
issuer_tk = {r["NAME"]: r["security"].split()[0] for r in rows}
for name, sector, ctry, cpn, mat in BONDS:
    tk = issuer_tk[name.upper()]
    rows.append(dict(security=f"{tk} {cpn:g} {mat} Corp", NAME=f"{name.upper()} {cpn:g} {mat[-2:]}",
                     asset_class="Fixed Income", GICS_SECTOR_NAME=sector, COUNTRY_ISO=ctry,
                     CRNCY=CRNCY[ctry], held=True, cpn=cpn, mat=mat))
sec = pd.DataFrame(rows)
N = len(sec)
is_eq = (sec["asset_class"] == "Equity").to_numpy()
region = sec["COUNTRY_ISO"].map(REGION).to_numpy()
sector = sec["GICS_SECTOR_NAME"].to_numpy()
is_nrth = sec["security"].str.startswith("NRTH ").to_numpy()

# ---------------------------------------------------------------- weights
SECTOR_BENCH_EQ = {  # benchmark equity sleeve (sums to 60%)
    "Information Technology": 14, "Financials": 8, "Health Care": 7, "Industrials": 6,
    "Consumer Discretionary": 6, "Communication Services": 4.5, "Consumer Staples": 3.5,
    "Energy": 3, "Materials": 2.5, "Utilities": 2.5, "Real Estate": 3,
}
SECTOR_PORT_EQ = {  # portfolio equity sleeve (sums to 68%): IT overweight, no Real Estate
    "Information Technology": 24, "Financials": 8.5, "Health Care": 7, "Industrials": 7,
    "Consumer Discretionary": 5.5, "Communication Services": 4.5, "Consumer Staples": 3,
    "Energy": 3, "Materials": 2, "Utilities": 3.5, "Real Estate": 0,
}
bench_w = np.zeros(N)
port_w = np.zeros(N)
for s in SECTOR_BENCH_EQ:
    m = is_eq & (sector == s)
    raw = rng.dirichlet(np.full(m.sum(), 3.0))
    bench_w[m] = raw * SECTOR_BENCH_EQ[s]
    tilt = raw * np.where(region[m] == "Europe", 1.5, 1.0) * sec.loc[m, "held"].to_numpy()
    if tilt.sum() > 0:
        port_w[m] = tilt / tilt.sum() * SECTOR_PORT_EQ[s]
# single-name concentration: NRTH 8.5% vs 1.5% benchmark (rest of IT rescaled)
it = is_eq & (sector == "Information Technology")
for w, target, tot in ((port_w, 6.5, SECTOR_PORT_EQ), (bench_w, 2.0, SECTOR_BENCH_EQ)):
    others = it & ~is_nrth
    w[others] *= (tot["Information Technology"] - target) / w[others].sum()
    w[is_nrth] = target
fi = ~is_eq
braw = rng.dirichlet(np.full(fi.sum(), 4.0))
bench_w[fi] = braw * 40
port_w[fi] = braw * 32 * rng.uniform(0.75, 1.25, fi.sum())
sec["port_weight"] = (port_w / port_w.sum() * 100).round(3)
sec["bench_weight"] = (bench_w / bench_w.sum() * 100).round(3)

# ---------------------------------------------------------------- returns
d = DATES


def window(a, b):
    return ((d >= pd.Timestamp(a)) & (d <= pd.Timestamp(b))).astype(float)


mkt = rng.normal(0.0004, 0.0085, T)
mkt -= 0.0035 * window("2025-03-31", "2025-04-08")  # spring 2025 risk-off wobble
SECTORS = list(SECTOR_BENCH_EQ)
sec_f = {s: rng.normal(0, 0.0035, T) for s in SECTORS}
sec_f["Information Technology"] = (rng.normal(0, 0.009, T)
                                   + 0.0006 * window("2025-01-01", "2025-12-31")
                                   + 0.0004 * window("2026-01-01", "2026-09-10")
                                   - 0.0055 * window("2026-09-14", "2026-10-16")
                                   + 0.0020 * window("2026-10-19", "2026-11-03"))
reg_f = {r: rng.normal(0, s, T) for r, s in
         [("North America", 0.002), ("Europe", 0.0035), ("Asia Pacific", 0.004), ("Emerging", 0.006)]}
reg_f["Europe"] += (-0.0029 * window("2026-07-22", "2026-10-14")
                    + 0.0011 * window("2026-10-15", "2026-11-10"))

R = np.zeros((T, N))
beta_true = np.where(sector == "Information Technology", rng.uniform(1.15, 1.45, N), rng.uniform(0.65, 1.15, N))
beta_true[sector == "Utilities"] = rng.uniform(0.45, 0.65, (sector == "Utilities").sum())
idio_sd = rng.uniform(0.007, 0.013, N)
for j in np.where(is_eq)[0]:
    R[:, j] = (beta_true[j] * mkt + sec_f[sector[j]] + reg_f[region[j]]
               + rng.normal(0.0, idio_sd[j], T))
j = np.where(is_nrth)[0][0]
R[:, j] += rng.normal(0.0004, 0.011, T)  # extra single-name noise → ~40% vol
R[d == pd.Timestamp("2025-08-27"), j] += 0.14   # earnings beat
R[d == pd.Timestamp("2026-02-25"), j] += 0.09
R[d == pd.Timestamp("2026-11-04"), j] -= 0.11   # guidance cut
R[d == pd.Timestamp("2026-11-10"), j] -= 0.058  # today: follow-through selling

# bonds: carry - duration * Δyield + spread noise
dy = rng.normal(0, 0.00055, T) + 0.00012 * window("2025-01-01", "2025-02-28") \
    - 0.00008 * window("2025-09-01", "2025-12-31") + 0.00003 * window("2026-09-14", "2026-10-16")
bond_idx = np.where(~is_eq)[0]
ytm = rng.uniform(3.6, 6.2, len(bond_idx))
mats = pd.to_datetime(sec.loc[~is_eq, "mat"], format="%m/%d/%y")
yrs = ((mats - TODAY).dt.days / 365.25).to_numpy()
dur = np.round(yrs * rng.uniform(0.78, 0.88, len(bond_idx)), 2)
for k, j in enumerate(bond_idx):
    R[:, j] = ytm[k] / 100 / 252 - dur[k] * dy + rng.normal(0, 0.0004 * dur[k] / 5, T)
    if region[j] == "Europe":
        R[:, j] += 0.15 * reg_f["Europe"] * 0.3
R[0, :] = 0.0

# prices
p0 = np.where(is_eq, np.round(rng.lognormal(4.2, 0.8, N), 2), np.round(rng.uniform(96, 104, N), 3))
P = p0 * np.cumprod(1 + R, axis=0)

# benchmark index: daily-rebalanced to bench weights
bw = sec["bench_weight"].to_numpy() / 100
bench_r = R @ bw
bench_r[0] = 0
bench_px = 1000 * np.cumprod(1 + bench_r)

hist = pd.DataFrame({
    "date": np.repeat(d.strftime("%Y-%m-%d"), N + 1),
    "security": np.tile(list(sec["security"]) + [BENCH], T),
    "PX_LAST": np.round(np.column_stack([P, bench_px]).ravel(), 4),
    "CHG_PCT_1D": np.round(np.column_stack([R, bench_r]).ravel() * 100, 4),
})
hist.loc[hist["date"] == d[0].strftime("%Y-%m-%d"), "CHG_PCT_1D"] = np.nan

# ---------------------------------------------------------------- holdings snapshot
bench_ret = bench_r
X = np.column_stack([np.ones(T - 1), bench_ret[1:]])
raw_beta = np.linalg.lstsq(X, R[1:], rcond=None)[0][1]
sec["PX_LAST"] = np.round(P[-1], 4)
sec["CHG_PCT_1D"] = np.round(R[-1] * 100, 4)
sec["VOLATILITY_30D"] = np.round(R[-30:].std(axis=0, ddof=1) * np.sqrt(252) * 100, 3)
sec["BETA_ADJ_OVERRIDABLE"] = np.where(is_eq, np.round(0.67 * raw_beta + 0.33, 3), np.nan)
cap = np.round(rng.lognormal(23.6, 1.0, N), -6)
cap[is_nrth] = 412_000_000_000
sec["CUR_MKT_CAP"] = np.where(is_eq, cap, np.nan)
sec["YLD_YTM_MID"] = np.nan
sec.loc[~is_eq, "YLD_YTM_MID"] = np.round(ytm + dy[-60:].sum() * 100, 3)
sec["DUR_ADJ_MID"] = np.nan
sec.loc[~is_eq, "DUR_ADJ_MID"] = dur

holdings = sec[["security", "NAME", "asset_class", "GICS_SECTOR_NAME", "COUNTRY_ISO", "CRNCY",
                "port_weight", "bench_weight", "PX_LAST", "CHG_PCT_1D", "CUR_MKT_CAP",
                "VOLATILITY_30D", "BETA_ADJ_OVERRIDABLE", "YLD_YTM_MID", "DUR_ADJ_MID"]]

if __name__ == "__main__":
    DATA_DIR.mkdir(exist_ok=True)
    holdings.to_csv(DATA_DIR / "holdings.csv", index=False)
    hist.to_csv(DATA_DIR / "price_history.csv", index=False)
    pw = holdings["port_weight"].to_numpy() / 100
    port_r = R @ pw
    print(f"securities={len(holdings)} (held={int((pw > 0).sum())}) price_history rows={len(hist):,}")
    print(f"dates {d[0].date()} → {d[-1].date()} ({T} business days)")
    print(f"weights: port={holdings.port_weight.sum():.1f}% bench={holdings.bench_weight.sum():.1f}%")
    cum = lambda r: np.prod(1 + r) - 1  # noqa: E731
    ytd = d >= pd.Timestamp("2026-01-01")
    print(f"2Y return port={cum(port_r):+.1%} bench={cum(bench_r):+.1%} | "
          f"YTD port={cum(port_r[ytd]):+.1%} bench={cum(bench_r[ytd]):+.1%}")
    print(f"tracking error (2Y, ann.) {np.std(port_r - bench_r, ddof=1) * np.sqrt(252):.2%}")
    act = holdings.assign(a=holdings.port_weight - holdings.bench_weight)
    print(act.groupby("GICS_SECTOR_NAME")["a"].sum().round(2).sort_values().to_string())
    n = holdings[holdings.security.str.startswith("NRTH ")].iloc[0]
    print(f"NRTH: port {n.port_weight}% bench {n.bench_weight}% vol30d {n.VOLATILITY_30D}% "
          f"1d {n.CHG_PCT_1D:+.2f}%")
