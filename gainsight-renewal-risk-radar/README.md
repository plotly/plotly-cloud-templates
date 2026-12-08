# Renewal Risk Radar for Gainsight CS

A single-page Plotly Dash app on **100% synthetic** Gainsight CS-shaped data, styled after Gainsight (deep blue / primary blue, Montserrat).

**Business question:** which accounts are at risk at renewal in the next 2 quarters, and what is driving the risk?

- Controls: renewal window (next 2 or 4 quarters), segment, CSM; a "Filtered by ... clear" chip appears when you cross-filter
- KPIs with sparklines and metric tooltips: ARR renewing, ARR at risk, accounts at risk, top risk driver
- Hero: renewal calendar by month and health band, with the three largest at-risk renewals called out. Click a month to filter
- Health trend with red / yellow / green zones, median and middle-50% band, range selector; measure x month heatmap built from the scorecard history
- Risk driver ranked bars (click to filter), health x ARR quadrant (click a dot for the account 360), measure x segment 90-day change heatmap, CSM book of business
- AG Grid of renewing accounts with grouped, collapsible column headers (Company / Renewal / Health / CTAs), ARR in-cell bars, health pills, trend arrows, quick filter, CSV export and a pinned link to the Gainsight Customer 360 page (`{GS_TENANT_URL}/v1/ui/customersuccess360?cid={Gsid}`; set `GS_TENANT_URL`, the exact path can vary by tenant)
- Click a row or dot for the account 360 modal: scorecard small multiples, measure breakdown vs 90 days ago and segment median, CTA timeline, ARR and tenure stats, "Open in Gainsight C360" and Cockpit buttons
- A **"Connect to Gainsight"** drawer covering the access key, the Company Read / CTA / Bulk REST APIs, S3 and Snowflake routes, credentials, and External Actions

Built-in stories: Product Usage falls sharply in Mid-Market from Aug 2026; about 20 accounts lose their champion (Sponsor score collapses and a "Champion Left" Risk CTA opens); one Mid-Market CSM carries about twice a normal book, with decaying Engagement and many overdue CTAs.

## Run

```bash
pip install -r requirements.txt
python app.py
```

The data is already in `data/`. `scripts/generate_data.py` rebuilds it from a fixed seed (synthetic data, no real customers or people).

## Data

| File | Rows | Gainsight object |
|---|---|---|
| `data/companies.csv` | 420 | Company (`Gsid`, `Name`, `Arr`, `RenewalDate`, `Stage`, `Csm`, custom `Segment__gc`) |
| `data/scorecard_history.csv` | 25,200 | Scorecard history: 5 measures × 12 monthly snapshots per company |
| `data/ctas.csv` | 587 | Call To Action (Cockpit), with lookup names flattened (`TypeName`, `StatusName`, …) |

The columns follow Gainsight object fields. To go live, replace `load_data()` in `app.py` with calls to the Company Read API, the CTA list API and a bulk export of your scorecard history (examples are in its docstring). Scorecard history object and field names vary by tenant. Nothing else needs to change.

_Not affiliated with or endorsed by Gainsight, Inc._

![Screenshot of app](assets/screenshot.png)
