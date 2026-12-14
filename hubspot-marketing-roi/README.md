# Marketing ROI & Email Health for HubSpot Marketing Hub

A single-page Plotly Dash app on **100% synthetic** HubSpot-shaped data, styled after HubSpot (orange `#FF5C35`, navy `#213343`, Lexend Deca).

**Question it answers:** which campaigns and channels actually generate pipeline, and is our email program healthy?

- Controls: contact-created period (since Jan 2025 / last 12 months / 2026 YTD / 2025) and original source
- KPIs: new contacts, MQLs, sourced pipeline (with pipeline-per-$ of campaign spend), closed won, email unsubscribe rate
- Campaign ROI quadrant: spend vs sourced pipeline, bubble = first-touch contacts. Click a campaign to open its detail panel (budget vs spend, funnel counts, monthly contacts, linked emails)
- Funnel small multiples per original source: contacts → MQL → SQL → deal → won
- Stacked area of new contacts per month by original source
- Email click-rate heatmap (send week × list) and a send-frequency vs unsubscribe-rate fatigue chart
- A **"Connect to HubSpot"** drawer covering hubspot-api-client, static-auth/private app tokens, CRM search, the Campaigns and marketing-email statistics APIs, the Snowflake Data Share, rate limits, webhooks and app cards

## Run

```bash
pip install -r requirements.txt
python app.py
```

The data is already in `data/`. `scripts/generate_data.py` rebuilds it from a fixed seed (synthetic data, no real customers or people).

## Data

| File | Rows | HubSpot object |
|---|---|---|
| `data/contacts.csv` | 5,235 | Contact (`createdate`, `hs_analytics_source`, `hs_analytics_source_data_1`, `lifecyclestage`, `hs_lifecyclestage_*_date`, `hs_analytics_first_touch_converting_campaign`) |
| `data/deals.csv` | 214 | Deal (`dealname`, `amount`, `dealstage`, `pipeline`, `createdate`, `closedate`, `hs_analytics_source`) + associated contact |
| `data/campaigns.csv` | 17 | Campaign (`hs_name`, `hs_start_date`, `hs_end_date`, `hs_campaign_status`, `hs_budget_items_sum_amount`, `hs_spend_items_sum_amount`) |
| `data/emails.csv` | 373 | Marketing email (`id`, `name`, `subject`, `campaign`, `publishDate`) + statistics counters (`sent`, `delivered`, `open`, `click`, `bounce`, `unsubscribed`, `spamreport`) |

`campaign_type`, `primary_source` and `contact_list` are your own labels (a mapping or custom property). Built-in stories: paid social brings volume but almost no pipeline, the Data Leaders Webinar Series far outperforms everything else, the Promotions list shows fatigue once send frequency rises in 2026, and organic search grows steadily.

The other columns use real HubSpot property names. To go live, replace `load_data()` in `app.py` with API calls (an example is in its docstring). Nothing else needs to change.

_Not affiliated with or endorsed by HubSpot, Inc._

## Interactive details
- **Campaign performance grid** (AG Grid): grouped headers (Campaign / Budget / Funnel / Revenue), pinned name, in-cell bars, status pills, colored ROI, quick filter, CSV export. The arrow column links to HubSpot (`HUBSPOT_PORTAL_ID` env var, default `1234567`). Click a row for the campaign detail modal (timeline, funnel, emails vs average, associated deals linking to `/contacts/{portal}/record/0-3/{id}`, contacts to `.../record/0-1/{id}`).
- Attribution bars cross-filter the grid; ROI bubbles highlight a row. Email engagement scatter, KPI sparklines and range-selector time series added.

![Screenshot of app](assets/screenshot.png)
