# Monte Carlo Pricing Lab

## About this app

A pricing desk tool for a fictional firm, Halcyon Capital. It prices options by
risk-neutral Monte Carlo simulation and checks the result against closed-form
benchmarks where one exists.

- **Products**: European call and put, arithmetic Asian call, and up-and-out
  barrier call.
- **Models**: geometric Brownian motion (GBM) or Merton jump-diffusion.
- **Variance reduction**: compare plain Monte Carlo, antithetic variates, a control
  variate and both combined. A table shows each estimator's price, standard error
  and efficiency.
- **Validation**: the headline price is compared with Black-Scholes, the Merton
  series, or a closed-form barrier price with the Broadie-Glasserman-Kou
  discrete-monitoring correction. Arithmetic Asians and barriers under jumps have
  no closed form, so Monte Carlo is the reference there.
- **Greeks**: delta, gamma, vega and rho by bump-and-revalue with common random
  numbers.
- **Charts**: a percentile fan of simulated paths, the terminal price distribution
  by outcome, and the running estimate converging with its 95% band.
- **PDF report**: a two-page printable report of inputs, results and diagnostics,
  built with ReportLab. Recent reports are listed in the sidebar.

The simulation engine (`engine.py`) is plain numpy/scipy with no Dash imports, so
it can be tested and profiled on its own.

## How to run this app

```
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:8050. To use another port, set `PORT`, for example
`PORT=8052 python app.py`, or run `./run_local.sh`, which uses port 8052.

## Files

- `app.py`: Dash layout and callbacks, plus the `report.pdf` route
- `engine.py`: path simulation, estimators, benchmarks and Greeks
- `figures.py`: Plotly figures
- `report.py`: PDF report
- `theme.py`: colors and chart template
- `loadtest/`: Locust load test for the deployed app (see its README)
- `scripts/print_to_pdf_local.py`: render the page to PDF with Playwright
  (needs `requirements-dev.txt`)

## Publishing to Plotly Cloud

Upload all the files in this folder to [Plotly Cloud](https://cloud.plotly.com).
It installs `requirements.txt` and serves `app:server`.

## Resources

- [Dash documentation](https://dash.plotly.com/)
- [Dash AG Grid](https://dash.plotly.com/dash-ag-grid)
- [ReportLab](https://docs.reportlab.com/)
