# Pipeline Analytics for Salesforce

A single-page Plotly Dash app on **100% synthetic** Salesforce-shaped data, styled to look like Salesforce Lightning.

- KPIs with sparklines and definitions: quota attainment, closed won, open pipeline, win rate, avg deal size
- Charts: bookings vs quota (cumulative, quota ramp, today marker, weighted forecast, range buttons), stage funnel with
  conversion %, win-rate lollipop by rep, open vs won by lead source. Click a stage / rep / source to cross-filter the grid.
- AG Grid with grouped, collapsible columns, pills, in-cell bars, quick filter, CSV export and deep links to Salesforce
  records (`SF_INSTANCE_URL`, Lightning `/lightning/r/<Object>/<Id>/view`)
- Click a row for an opportunity detail modal: stage stepper, OpportunityHistory timeline, time in stage, the account's
  other opportunities, owner attainment and an "Open in Salesforce" button
- A **"Connect to Salesforce"** drawer covering simple-salesforce, REST/Bulk API 2.0, warehouses, credentials and embedding

## Run

```bash
pip install -r requirements.txt
python app.py
```

The data is already in `data/`. `scripts/generate_data.py` rebuilds it from a fixed seed (synthetic data, no real customers or people).

## Data

| File | Rows | Salesforce object |
|---|---|---|
| `data/opportunities.csv` | 3,000 | Opportunity |
| `data/opportunity_history.csv` | ~16,000 | OpportunityHistory |
| `data/accounts.csv` | 450 | Account |
| `data/users.csv` | 16 | User (custom `Region__c`, `Quota__c`) |

The columns use real Salesforce API field names. To go live, replace `load_data()` in `app.py` with SOQL queries (an example is in its docstring). Nothing else needs to change.

_Not affiliated with or endorsed by Salesforce, Inc._

![Screenshot of app](assets/screenshot.png)
