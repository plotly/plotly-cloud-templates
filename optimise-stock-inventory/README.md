# Reorder Planner

A purchasing tool for **Ridgeline Cycle Supply**, a made-up distributor of bicycle parts and accessories. It finds the SKUs that will run out before a new order could arrive, then builds a purchase plan that spends a fixed budget where it protects the most margin.

The stock position is as of Fri Oct 16, 2026: 48 SKUs bought from four suppliers, with lead times from about a week (truck from Oregon) to two months (ocean freight from China).

## What it shows

- **Filters**: category, supplier, purchase budget, review cycle (weekly, biweekly or monthly) and the cost of a lost sale as a multiple of the item's margin. Above 1× accounts for customers who don't come back after a stockout.
- **Headline numbers**: SKUs at risk of stockout, recommended spend, expected lost revenue and fill rate for the cycle.
- **Runway board**: every SKU, most urgent first. The bar is how long stock lasts with no new order, and the tick is when an order placed today would land. Colors mark SKUs that run out before an order lands, ones to order this cycle, and ones that are covered. Click a row for detail.
- **SKU detail**: projected stock with and without the recommended order, and the demand history and forecast.
- **What the budget buys**: expected lost revenue as spend goes up. The curve flattens where extra stock would mostly sit on the shelf.
- **Purchase orders**: the recommended order lines grouped by supplier, with the stockout chance without and with each order. Click a line to see that SKU, or download the plan as CSV.

## How the plan is built

`inventory.py` holds the catalogue and the model. For every SKU it simulates 800 paths of daily demand over 120 days, with uncertainty in both the forecast level and the daily draws, plus random supplier lead times. Demand is seasonal: lights, fenders and indoor trainers peak in winter, tires and drivetrain parts in spring.

For each possible order size, the model measures expected lost sales and leftover stock over the protection window (lead time plus review cycle). Leftover stock is charged 90 days of holding cost. A greedy allocator then spends the budget one case pack at a time on whichever SKU buys the most margin protection per dollar.

The business, suppliers, catalogue and stock positions are all made up.

## Run locally

```bash
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:8081.

Built with [Dash](https://dash.plotly.com/), [Plotly](https://plotly.com/python/) and [Dash Mantine Components](https://www.dash-mantine-components.com/).
