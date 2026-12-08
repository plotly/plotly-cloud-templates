# Working Capital Overview for SAP S/4HANA

A single-page Plotly Dash app on **100% synthetic** S/4HANA-shaped data, styled like SAP Fiori (Horizon).
It answers one question: **where is our working capital tied up?** It covers receivables (order-to-cash) and inventory across company codes and plants.

- Fiori-style KPI tiles: DSO, overdue receivables, days inventory outstanding, slow-moving stock
- AR aging buckets × company code (stacked bars) and a DSO trend small-multiple per company code. Click either one to filter the page by company code (or use the selector in the page header).
- Slow-moving stock treemap (plant → material group, shade = days since last goods movement)
- Order-to-cash: open sales-order value not yet invoiced (not delivered / partially delivered / delivered but not billed)
- AG Grid worklist of overdue items with conditional styling
- A **"Connect to SAP S/4HANA"** drawer covering OData APIs (Business Accelerator Hub), pyrfc (archived), hdbcli, Datasphere / Business Data Cloud / Fivetran, credentials and launchpad tiles

Stories in the data: company code **1710 (US)** has DSO rising from ~43 to ~99 days. Customer **11100007** in 1110 (UK) has stopped paying, leaving large items more than 90 days overdue. Plant **1720 (Houston)** holds most of the slow-moving stock.

## Run

```bash
pip install -r requirements.txt
python app.py
```

The data is already in `data/`. `scripts/generate_data.py` rebuilds it from a fixed seed (synthetic data, no real customers or people).

## Data

| File | Rows | S/4HANA source |
|---|---|---|
| `data/ar_items.csv` | 4,370 | Operational journal entry items, customer lines (`API_OPLACCTGDOCITEMCUBE_SRV` / `I_OperationalAcctgDocItem`) |
| `data/customers.csv` | 124 | Customer (`API_BUSINESS_PARTNER` → `A_Customer`) |
| `data/sales_orders.csv` | 1,400 | Sales order header (`API_SALES_ORDER_SRV` → `A_SalesOrder`) |
| `data/plant_stock.csv` | 1,166 | Stock by material/plant/storage location (`API_MATERIAL_STOCK_SRV` → `A_MatlStkInAcctMod`) + `StandardPrice` + latest MATDOC posting date |

The columns use real S/4HANA API field names. To go live, replace `load_data()` in `app.py` with OData calls (an example is in its docstring). Nothing else needs to change. EUR conversion uses fixed demo FX rates, and COGS for DIO is approximated as 68% of billed revenue.

_Not affiliated with or endorsed by SAP SE._

## Enriched views
- Cross-filtering: click an aging segment (company code + bucket), a DSO line, or an inventory treemap tile; chips show the active filters.
- Overdue worklist: grouped columns, pinned identity, in-cell amount bars, aging pills, quick filter, CSV export. Click a row for the customer fact sheet (aging, payment behaviour, open items, related sales orders).
- Record links use Fiori launchpad intents on `S4_FLP_URL` (default placeholder tenant). The semantic objects/actions depend on your FLP catalog.
- Slow-moving materials grid with a material fact-sheet link per row.

![Screenshot of app](assets/screenshot.png)
