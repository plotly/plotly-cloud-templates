# Portfolio Risk Monitor for Bloomberg

A single-page Plotly Dash app on **100% synthetic** data for **fictional securities**, styled like the Bloomberg Terminal (black, amber, monospace).
It answers a PM's morning question: *how is our multi-asset portfolio performing vs its benchmark, and where is the risk concentrated?*

- Ticker strip "as of" today: portfolio, benchmark and the biggest movers
- Date-range selector (1M / 3M / YTD / 1Y / 2Y) and KPIs: portfolio, benchmark and active return, realised tracking error, largest risk name
- Cumulative return vs the `NBMA Index` benchmark with a drawdown subplot underneath
- Share of tracking-error variance by security (ex-ante, from the return covariance)
- Active weight by sector (diverging bars) and a sector × region heatmap of contribution to return. **Click a sector to filter** the risk bars, scatter and grid
- Risk vs return scatter with quadrant lines, a return-attribution waterfall and a correlation heatmap of the largest positions. Treemap of tracking-error share (click a name to open it)
- AG Grid of holdings with green/red day change and amber flags for concentration
- A **"Connect to Bloomberg"** drawer covering blpapi (Desktop API vs Server API / B-PIPE), xbbg (unofficial), Data License (REST Hypermedia API), cloud/Snowflake delivery, and licensing caveats

## Run

```bash
pip install -r requirements.txt
python app.py
```

The data is already in `data/`. `scripts/generate_data.py` rebuilds it from a fixed seed (synthetic data, no real customers or people).

## Data

| File | Rows | Contents |
|---|---|---|
| `data/price_history.csv` | 32,886 | Daily `PX_LAST`, `CHG_PCT_1D` for 62 securities + `NBMA Index`, Nov 2024 → 10 Nov 2026 |
| `data/holdings.csv` | 62 | 45 equities, 14 corporate bonds, 3 benchmark-only names; port/bench weights and reference fields |

Columns use Bloomberg field mnemonics (`PX_LAST`, `CHG_PCT_1D`, `CUR_MKT_CAP`, `GICS_SECTOR_NAME`, `COUNTRY_ISO`, `CRNCY`,
`YLD_YTM_MID`, `DUR_ADJ_MID`, `VOLATILITY_30D`, `BETA_ADJ_OVERRIDABLE`, `NAME`). Lower-case columns (`security`, `port_weight`,
`bench_weight`, `asset_class`) come from the PM's own book. Confirm each mnemonic with `FLDS <GO>` before going live.
To go live, replace `load_data()` in `app.py` with blpapi / Data License pulls (an outline is in its docstring).

Built-in stories: an Information Technology overweight (+10 pts) that drives almost all tracking error, a single-name
concentration in `NRTH US Equity` (6.5% vs 2.0%, ~60% of TE, down sharply this week), and a Europe drawdown from late July to mid October 2026.

_Not affiliated with or endorsed by Bloomberg L.P. or Bloomberg Finance L.P. All securities and prices are fictional._

## Enrichment
- Holdings grid: grouped, collapsible column headers (Security / Weights / Market / Performance / Risk), in-cell diverging active-weight bars, TE-share bars, quick filter, CSV export. Click a row for the security detail modal (price + 20D/50D MA + drawdown with range selector, return vs benchmark, risk tiles, Terminal command chips with copy).
- "Terminal" column copies `<security> DES <GO>`; equities also link to `https://www.bloomberg.com/quote/TICKER:EXCH` (override base with `BBG_QUOTE_URL`). Bonds have no public page, so no link.

![Screenshot of app](assets/screenshot.png)
