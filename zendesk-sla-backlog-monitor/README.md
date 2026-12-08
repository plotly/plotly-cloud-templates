# SLA & Backlog Monitor for Zendesk Support

A single-page Plotly Dash app on **100% synthetic** Zendesk Support-shaped data, styled with Zendesk Kale and the Garden design system palette.

**Business question:** are we keeping our SLAs, and where is the backlog coming from?

- Controls: group selector + segmented control for the SLA metric (first reply / full resolution)
- KPIs: SLA attainment (last 4 weeks), open backlog, open tickets breached / at risk, CSAT with a 12-month sparkline
- Hero: weekly tickets created (stacked by channel) vs solved, with the open-backlog line above it
- SLA breach-rate heatmap (group × week) and an arrival-pattern heatmap (day of week × hour)
- Reply / resolution time box plots per channel, and top tags ranked by volume with reopen rate
- AG Grid of open tickets at risk of breaching the selected SLA
- A **"Connect to Zendesk"** drawer: OAuth (API tokens are being retired), Incremental Export + Ticket Metrics, zenpy (community), webhooks/triggers, Fivetran/Airbyte, rate limits, and a Zendesk app sidebar embed

## Run

```bash
pip install -r requirements.txt
python app.py
```

The data is already in `data/`. `scripts/generate_data.py` rebuilds it from a fixed seed (synthetic data, no real customers or people).

## Data

| File | Rows | Zendesk object |
|---|---|---|
| `data/tickets.csv` | 8,955 | Ticket (`via.channel`, `satisfaction_rating.score` flattened) |
| `data/ticket_metrics.csv` | 8,955 | Ticket Metric (`reply_time_in_minutes.calendar/business`, `full_resolution_time_in_minutes.*`, `reopens`, `solved_at`) |
| `data/groups.csv` | 6 | Group |
| `data/users.csv` | 26 | User (`role` = agent, `default_group_id`) |

Stories baked into the data: a fictional "v5" launch (14 Sep 2026) floods the Integrations group and breaks its first-reply SLA, chat and messaging grow while email shrinks, the `api_v5` / `sso_login` / `webhook_errors` tags drive reopens, and Billing & Accounts CSAT dips during a pricing change (May–Sep 2026).

SLA targets (business minutes by priority) are constants in `app.py`. In a live account, read them from SLA policies (`GET /api/v2/slas/policies`).

The columns use real Zendesk API field names, flattened the way `pandas.json_normalize` flattens API responses. To go live, replace `load_data()` in `app.py` with API calls (an example is in its docstring). Nothing else needs to change.

_Not affiliated with or endorsed by Zendesk, Inc._

## Interactive details
- SLA attainment trend with target line, breach band and range selector; backlog / created vs solved / net flow hero;
  breach heatmap by group, hour-of-week arrival heatmap, reply-time box plots by priority with SLA target lines.
- Click a week, channel bar, group row, arrival cell, priority diamond or tag to cross-filter the ticket grid
  (click again or "clear" to reset).
- Grid: grouped columns (Ticket / Assignment / SLA / Customer), status and priority pills, breach countdown with
  in-cell bar, quick search, CSV export. The arrow icon opens the ticket in Zendesk
  (`https://{ZENDESK_SUBDOMAIN}.zendesk.com/agent/tickets/{id}`, default subdomain `yourcompany`); click a row for the
  ticket detail modal (SLA timeline, tags, organization history, assignee load).
- `data/organizations.csv` adds fictional organization names (`organizations/{id}` links).

![Screenshot of app](assets/screenshot.png)
