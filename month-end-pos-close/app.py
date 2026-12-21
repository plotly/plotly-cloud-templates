"""
App 1: Month-end POS Close (ETL internal tool)
Summit & Pine Outfitters, fictional company for the Jumpstart 2027 webinar.

Replaces: a Python script on one analyst's laptop that cleans each month's
point-of-sale close file before finance can book it. The close files are built
from the same sales data App 2 shows, so the two apps reconcile.

Demo beats:
  1. AI first pass   - built with Claude Code, checking the Dash Docs MCP / CLI along the way
  2. Review gate     - each step runs, then waits for a person to approve it before the next one;
                       nothing is published until the last step is approved
  3. MCP             - enable_mcp=True: the app is also an MCP server at /_mcp. Tools (all standalone,
                       documented for the AI): list_available_batches, run_pos_pipeline,
                       get_validation_report, get_quarantined_rows,
                       get_year_to_date_quality, get_pipeline_run_history,
                       download_clean_csv (a callback)
  4. Deploy          - Plotly Cloud, in one click from Claude
  5. First step      - move one ad hoc script into a Dash app your team can run
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from itertools import islice
from pathlib import Path

import pandas as pd
import plotly.express as px
import dash_ag_grid as dag
from dash import Dash, Input, Output, State, callback, ctx, dcc, html, no_update
from dash.mcp import mcp_enabled

from summit_data import CATALOG, COMPANY, STORES, available_batches, raw_pos_export

app = Dash(
    __name__,
    title="Month-end POS Close",
    enable_mcp=True,  # exposes this app at /_mcp for Claude, ChatGPT, Copilot
    update_title=None,
    external_stylesheets=[
        "https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap"
    ],
)
server = app.server

# Keep in sync with assets/style.css
FONT = "Public Sans, -apple-system, BlinkMacSystemFont, sans-serif"
INK, MUTED, GRID = "#0b0b0b", "#808782", "rgba(15, 35, 30, 0.07)"
PINE = ["#1f6b57", "#d99a1e", "#b8322f", "#7fa88f", "#8a7f6e"]  # accent, amber, red, sage, stone
REGION_COLORS = {"Online": "#1f6b57", "Mountain": "#7fa88f", "Pacific": "#3e7cb1", "Northeast": "#c2b28f"}  # no red: red means "bad"

EXPECTED_COLUMNS = ["txn_id", "txn_date", "store_code", "sku_group", "qty", "amount"]

DATA_DIR = Path(__file__).parent / "sample_data"
RECENT_BATCHES = available_batches()  # monthly close files, newest first: 2026-11 ... 2026-01
IN_PROGRESS = RECENT_BATCHES[0]  # November closes in early December
BAD_SHARE = 0.02  # validation is flagged "bad" when more than 2% of rows are quarantined

# Where published runs are saved. On Plotly Cloud a persistent filesystem is attached at /data,
# so runs survive restarts and new revisions. Locally it falls back to a folder next to the app.
# Set DATA_DIR=/data in the app's environment variables on Plotly Cloud (the docs' recommended pattern).
# Without it, /data is used if a persistent filesystem is mounted there.
_env_dir = os.environ.get("DATA_DIR") or os.environ.get("PERSIST_DIR")
if _env_dir:
    STORE_DIR = Path(_env_dir)
elif Path("/data").is_dir():
    STORE_DIR = Path("/data")
else:
    STORE_DIR = Path(__file__).parent / "run_data"
STORE_DIR.mkdir(parents=True, exist_ok=True)
RUNS_DB = STORE_DIR / "close_runs.db"
# Persistent means: not inside the app's own folder, which is replaced on every restart and revision.
PERSISTENT = Path(__file__).parent.resolve() not in STORE_DIR.resolve().parents
if PERSISTENT:
    print(f"Saving pipeline runs to {STORE_DIR} (persistent)", flush=True)
else:
    print(f"WARNING: saving pipeline runs to {STORE_DIR}, which is NOT persistent. Runs are lost on restart. "
          "Attach a persistent filesystem at /data (app Settings > Persistent filesystems) or set DATA_DIR.", flush=True)

# Business rules checked in step 5, in order. A row is quarantined under the first rule it fails.
VALIDATION_RULES = [
    "Store code is not blank",
    "Store code is in the store master",
    "SKU group is in the product catalog",
    "Quantity is a non-zero number",
    "Amount is greater than zero",
    "Transaction date is in the batch month",
]


def check_month(value: str) -> str:
    """Return value if it is a real month written YYYY-MM, else raise ValueError."""
    try:
        if re.fullmatch(r"\d{4}-\d{2}", value or ""):
            datetime.strptime(value, "%Y-%m")
            return value
    except ValueError:
        pass
    raise ValueError(f"month must be written YYYY-MM (for example 2026-11), got {value!r}.")


def check_batch(month: str) -> str:
    """Return month if there is a close file for it, else raise ValueError."""
    check_month(month)
    if month not in RECENT_BATCHES:
        raise ValueError(f"No close file for {month}. Available: {', '.join(RECENT_BATCHES)}.")
    return month


def month_label(month: str) -> str:
    return pd.Timestamp(f"{month}-01").strftime("%B %Y")


def _records(df: pd.DataFrame, limit: int) -> list[dict]:
    """First `limit` rows as JSON-safe dicts (NaN -> None)."""
    return json.loads(df.head(limit).to_json(orient="records"))


# ---------------------------------------------------------------------------
# Data source: the monthly close files for 2026.
# ---------------------------------------------------------------------------

def read_pos_csv(source) -> pd.DataFrame:
    """Read a POS export as text so the pipeline sees exactly what is in the file."""
    df = pd.read_csv(source, dtype=str, skipinitialspace=True)
    df.columns = df.columns.str.strip().str.lower()
    return df


def load_batch(month: str) -> tuple[pd.DataFrame, str]:
    """Return (raw close file, file name) for one month."""
    name = f"pos_close_{month}.csv"
    path = DATA_DIR / name
    if path.exists():
        return read_pos_csv(path), name
    return raw_pos_export(month), name  # same data, generated if the file isn't deployed


def get_source(choice: str) -> tuple[pd.DataFrame, str, str]:
    """Return (raw close file, batch month, file name) for a month."""
    raw, name = load_batch(check_batch(choice))
    return raw, choice, name


# ---------------------------------------------------------------------------
# The pipeline: the logic that used to live in clean_pos_export.py.
# Written as a generator so the UI can show each step as it finishes, and so
# the MCP tool and the CSV download can reuse exactly the same code.
# ---------------------------------------------------------------------------

STEPS = [
    ("load", "Load close file", "Read the month's POS close file from all 9 stores."),
    ("schema", "Check schema", "Confirm the file has the columns and types the pipeline expects."),
    ("dedupe", "Remove duplicates", "Each txn_id must appear once. The POS vendor sometimes resends a page."),
    ("standardize", "Standardize formats", "One date format, uppercase store codes, amounts as numbers."),
    ("validate", "Validate against reference data", "Each row must pass every business rule, or it is quarantined."),
    ("returns", "Split returns", "Negative quantities are returns. Route them to the returns table."),
    ("reconcile", "Reconcile row counts", "Every input row must be accounted for: nothing silently lost."),
    ("publish", "Publish to sales_clean", "Write clean rows to the table finance and the Sales Review read."),
]


def parse_amount(s: pd.Series) -> pd.Series:
    """'$1,234.50' -> 1234.5; anything unreadable -> NaN (and is quarantined in validation)."""
    return pd.to_numeric(s.astype(object).where(s.notna(), None).astype(str).str.replace(r"[$,\s]", "", regex=True),
                         errors="coerce")


def run_steps(raw: pd.DataFrame, month: str, source_name: str):
    """Yield (step_key, result) for each step. result has status, summary, checks, sample, data."""
    raw = raw[EXPECTED_COLUMNS].astype(object).reset_index(drop=True)
    for c in ["txn_id", "txn_date", "store_code", "sku_group", "amount"]:
        raw[c] = raw[c].map(lambda v: v.strip() if isinstance(v, str) else (None if pd.isna(v) else str(v)))
    n_raw = len(raw)
    yield "load", {
        "status": "ok",
        "summary": f"{n_raw:,} rows read from {source_name}",
        "checks": [("File found and readable", n_raw, 0), ("Stores present in file", raw["store_code"].dropna().str.upper().nunique(), 0)],
        "data": raw,
    }

    qty_ok = int(pd.to_numeric(raw["qty"], errors="coerce").notna().sum())
    amt_numeric = int(pd.to_numeric(raw["amount"], errors="coerce").notna().sum())
    amount_is_text = amt_numeric < n_raw
    yield "schema", {
        "status": "warn" if (amount_is_text or qty_ok < n_raw) else "ok",
        "summary": "All 6 expected columns present" + ("; amount arrives as text and will be converted" if amount_is_text else ""),
        "checks": [
            ("Required columns present", len(EXPECTED_COLUMNS), 0),
            ("qty is numeric", qty_ok, n_raw - qty_ok),
            ("amount is numeric", amt_numeric, n_raw - amt_numeric),
        ],
        "fixed_note": "Text amounts like \"$1,234.00\" are converted in step 4. Rows whose qty or amount can't be read are quarantined in step 5.",
        "fixed_word": "to convert",
    }

    dupe_mask = raw.duplicated(subset="txn_id", keep="first")
    deduped = raw[~dupe_mask]
    n_dupes = int(dupe_mask.sum())
    yield "dedupe", {
        "status": "warn" if n_dupes else "ok",
        "summary": f"{n_dupes} duplicate rows dropped, {len(deduped):,} remain",
        "checks": [("txn_id is unique", len(deduped), n_dupes)],
        "fixed_note": "Duplicates are removed automatically; the first copy is kept.",
        "fixed_word": "removed",
        "sample": raw[dupe_mask][["txn_id", "store_code", "sku_group", "amount"]].head(5),
    }

    df = deduped.copy()
    date_fixed = df["txn_date"].notna() & ~df["txn_date"].fillna("").str.match(r"^\d{4}-\d{2}-\d{2}$")
    code_fixed = df["store_code"].notna() & (df["store_code"] != df["store_code"].fillna("").str.upper())
    before = df[date_fixed | code_fixed].head(5)[["txn_id", "txn_date", "store_code", "amount"]].copy()
    df["store_code"] = df["store_code"].where(df["store_code"].isna(), df["store_code"].fillna("").str.upper())
    df["txn_date"] = pd.to_datetime(df["txn_date"], format="mixed", errors="coerce").dt.strftime("%Y-%m-%d")
    df["amount"] = parse_amount(df["amount"])
    df["qty"] = pd.to_numeric(df["qty"], errors="coerce")
    after = df.loc[before.index, ["txn_date", "store_code", "amount"]]
    sample = pd.DataFrame({
        "txn_id": before["txn_id"],
        "txn_date": before["txn_date"].fillna("(blank)") + "  →  " + after["txn_date"].fillna("(unreadable)"),
        "store_code": before["store_code"].fillna("(blank)") + "  →  " + after["store_code"].fillna("(blank)"),
        "amount": before["amount"].fillna("(blank)") + "  →  " + after["amount"].map("{:.2f}".format),
    })
    yield "standardize", {
        "status": "warn" if (date_fixed.any() or code_fixed.any()) else "ok",
        "summary": f"{int(date_fixed.sum())} dates reformatted, {int(code_fixed.sum())} store codes uppercased, {len(df):,} amounts parsed",
        "checks": [
            ("Dates in YYYY-MM-DD", len(df) - int(date_fixed.sum()), int(date_fixed.sum())),
            ("Store codes uppercase", len(df) - int(code_fixed.sum()), int(code_fixed.sum())),
            ("Amounts parsed to numbers", len(df), 0),
        ],
        "fixed_note": "These are fixed in place, not rejected.",
        "fixed_word": "fixed",
        "sample": sample,
    }

    rules = list(zip(VALIDATION_RULES, [  # same order as VALIDATION_RULES
        df["store_code"].notna(),
        df["store_code"].isin(STORES.store_id) | df["store_code"].isna(),
        df["sku_group"].isin(CATALOG.subcategory),
        df["qty"].notna() & (df["qty"] != 0),
        df["amount"] > 0,
        df["txn_date"].fillna("").str[:7] == month,
    ]))
    passed_all = pd.Series(True, index=df.index)
    reasons = pd.Series("", index=df.index)
    checks = []
    for name, ok in rules:
        checks.append((name, int(ok.sum()), int((~ok).sum())))
        reasons = reasons.where(ok | (reasons != ""), name)  # first rule a row fails
        passed_all &= ok
    rejected = df[~passed_all].copy()
    rejected["reason"] = "Failed: " + reasons[~passed_all]
    valid = df[passed_all]
    yield "validate", {
        "status": "bad" if len(rejected) > BAD_SHARE * len(df) else ("warn" if len(rejected) else "ok"),
        "summary": f"{len(rules)} rules checked on {len(df):,} rows: {len(valid):,} passed, {len(rejected)} quarantined",
        "checks": checks,
        "sample": rejected[["txn_id", "store_code", "sku_group", "amount", "reason"]].head(6),
        "data": rejected,
    }

    returns = valid[valid["qty"] < 0]
    sales = valid[valid["qty"] > 0]
    yield "returns", {
        "status": "ok",
        "summary": f"{len(returns)} returns routed to returns table, {len(sales):,} sales continue",
        "checks": [("Sales rows (qty > 0)", len(sales), 0), ("Return rows (qty < 0)", len(returns), 0)],
        "data": returns,
    }

    accounted = len(sales) + len(returns) + len(rejected) + n_dupes
    balanced = accounted == n_raw
    yield "reconcile", {
        "status": "ok" if balanced else "bad",
        "summary": f"{n_raw:,} in = {len(sales):,} sales + {len(returns)} returns + {len(rejected)} quarantined + {n_dupes} duplicates"
                   + ("  ✓ balanced" if balanced else "  ✕ DOES NOT BALANCE"),
        "checks": [("Rows in = rows out", accounted if balanced else 0, 0 if balanced else abs(n_raw - accounted))],
    }

    yield "publish", {
        "status": "ok",
        "summary": f"{len(sales):,} rows and ${sales['amount'].sum():,.0f} revenue written to sales_clean",
        "checks": [("Rows written", len(sales), 0)],
        "data": sales,
    }


OUTCOMES = ["Published", "Quarantined", "Return", "Duplicate"]
# What went wrong, in plain words, for each rule in VALIDATION_RULES (same order).
FAILURE_TEXT = dict(zip(VALIDATION_RULES, [
    "Store code is blank",
    "Store code isn't in the store master",
    "SKU group isn't in the product catalog",
    "Quantity is zero or not a number",
    "Amount is zero, negative or unreadable",
    "Date is outside the batch month",
]))


def row_outcomes(results: dict) -> pd.DataFrame:
    """Every row of the file as it arrived, with what the pipeline did to it and why."""
    raw = results["load"]["data"]
    out = raw.copy()
    out.insert(0, "row", raw.index + 1)
    out.insert(1, "outcome", "Duplicate")
    out.insert(2, "reason", "Same txn_id as an earlier row, dropped")
    out.loc[results["publish"]["data"].index, ["outcome", "reason"]] = ["Published", "Written to sales_clean"]
    out.loc[results["returns"]["data"].index, ["outcome", "reason"]] = ["Return", "Negative quantity, routed to the returns table"]
    rej = results["validate"]["data"]
    out.loc[rej.index, "outcome"] = "Quarantined"
    out.loc[rej.index, "reason"] = rej["reason"].str.replace("Failed: ", "", regex=False).map(FAILURE_TEXT)
    return out.fillna("(blank)")


def final_result(results: dict) -> dict:
    return {
        "sales": results["publish"]["data"],
        "returns": results["returns"]["data"],
        "rejected": results["validate"]["data"],
        "dupes": results["dedupe"]["checks"][0][2],
    }


def clean_batch(raw: pd.DataFrame, month: str, source_name: str) -> dict:
    return final_result(dict(run_steps(raw, month, source_name)))


def plain_reasons(rej: pd.DataFrame) -> pd.Series:
    """'Failed: Store code is not blank' -> 'Store code is blank' (what went wrong, in plain words)."""
    return rej["reason"].str.replace("Failed: ", "", regex=False).map(FAILURE_TEXT)


def summarize(result: dict, month: str, source_name: str) -> dict:
    rej = result["rejected"]
    return {
        "month": month,
        "source": source_name,
        "run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "rows_published": int(len(result["sales"])),
        "rows_quarantined": int(len(rej)),
        "duplicates": int(result["dupes"]),
        "returns": int(len(result["returns"])),
        "revenue_published": round(float(result["sales"]["amount"].sum()), 2),
        "revenue_quarantined": round(float(rej["amount"].fillna(0).clip(lower=0).sum()), 2),
        "issues": plain_reasons(rej).value_counts().to_dict() if len(rej) else {},
    }


def runs_db() -> sqlite3.Connection:
    """SQLite on the persistent filesystem. DELETE journal mode: /data is a network filesystem (no WAL)."""
    conn = sqlite3.connect(RUNS_DB, timeout=10)
    conn.execute("PRAGMA journal_mode=DELETE")
    conn.execute("CREATE TABLE IF NOT EXISTS runs (run_at TEXT, month TEXT, via TEXT, summary TEXT)")
    return conn


def report_path(month: str) -> Path:
    return STORE_DIR / "reports" / f"{month}.json"


def steps_report(steps: dict) -> list:
    """Each pipeline step's status, summary and per-rule pass/fail counts (JSON-safe)."""
    return [
        {"step": key, "status": r["status"], "summary": r["summary"],
         "checks": [{"rule": n, "passed": int(p), "failed": int(f)} for n, p, f in r["checks"]]}
        for key, r in steps.items()
    ]


def saved_report(month: str) -> dict | None:
    """A month's saved report from the persistent filesystem, or None if it hasn't been run yet."""
    path = report_path(month)
    return json.loads(path.read_text()) if path.exists() else None


def saved_months() -> list[str]:
    folder = STORE_DIR / "reports"
    return sorted(p.stem for p in folder.glob("*.json")) if folder.is_dir() else []


def publish_month(raw: pd.DataFrame, month: str, source_name: str, via: str) -> dict:
    """Save a month's report to the persistent filesystem, once.

    If the month's report is already saved, nothing is computed or written: the saved summary
    comes back with already_saved=True. Otherwise the pipeline runs and these are written to
    STORE_DIR (/data on Plotly Cloud):
      reports/<month>.json      summary + every step's checks (what the MCP tools read)
      sales_clean/<month>.csv   rows published
      quarantine/<month>.csv    rows that failed validation, with the rule they failed
    and one entry is added to the run history.
    """
    existing = saved_report(month)
    if existing:
        return {**existing["summary"], "already_saved": True}

    steps = dict(run_steps(raw, month, source_name))
    result = final_result(steps)
    name = f"{month}.csv"
    for folder, rows in (("sales_clean", result["sales"]), ("quarantine", result["rejected"])):
        (STORE_DIR / folder).mkdir(exist_ok=True)
        rows.to_csv(STORE_DIR / folder / name, index=False)
    summary = {**summarize(result, month, source_name), "via": via, "saved_to": str(report_path(month))}
    report = {"summary": summary, "steps": steps_report(steps)}

    report_path(month).parent.mkdir(exist_ok=True)
    try:  # "x" = create only: if another run saved this month a moment ago, keep theirs
        with open(report_path(month), "x") as f:
            json.dump(report, f, indent=1)
    except FileExistsError:
        return {**saved_report(month)["summary"], "already_saved": True}
    with closing(runs_db()) as conn, conn:
        conn.execute("INSERT INTO runs VALUES (?, ?, ?, ?)", (summary["run_at"], month, via, json.dumps(summary)))
    return {**summary, "already_saved": False}


def not_saved_error(month: str) -> ValueError:
    return ValueError(f"No saved report for {month} yet. Run it first with run_pos_pipeline(month=\"{month}\"). "
                      f"Saved months: {', '.join(saved_months()) or 'none'}.")


def run_history(limit: int = 25) -> list[dict]:
    """Saved runs, newest first, read from the persistent filesystem."""
    with closing(runs_db()) as conn:
        rows = conn.execute("SELECT summary FROM runs ORDER BY rowid DESC LIMIT ?", (int(limit),)).fetchall()
    return [json.loads(r[0]) for r in rows]


# ---------------------------------------------------------------------------
# MCP tools: plain functions an AI assistant can call directly
# ---------------------------------------------------------------------------

# Every tool is standalone: it takes everything it needs as arguments and does not
# depend on anything a browser user selected. run_pos_pipeline is the only tool that runs
# the pipeline; every other tool reads the reports it saved on the persistent filesystem.

def _source_for_tool(month: str = "") -> tuple[pd.DataFrame, str, str]:
    """Resolve a tool's month argument to (raw close file, batch month, source name). Raises ValueError."""
    if not month:
        raise ValueError(f"Pass month, one of {', '.join(RECENT_BATCHES)}.")
    return get_source(month)


def _saved_quarantine(month: str) -> pd.DataFrame:
    """A saved month's quarantined rows, read from the persistent filesystem."""
    check_batch(month)
    if not saved_report(month):
        raise not_saved_error(month)
    return pd.read_csv(STORE_DIR / "quarantine" / f"{month}.csv", dtype={"store_code": str, "sku_group": str})


def _quarantine_records(rej: pd.DataFrame, limit: int) -> list[dict]:
    out = rej.assign(reason=plain_reasons(rej))
    return _records(out[["txn_id", "txn_date", "store_code", "sku_group", "qty", "amount", "reason"]], limit)


@mcp_enabled(name="list_available_batches", expose_docstring=True)
def list_available_batches() -> dict:
    """List the data this pipeline can run on, and which months already have a saved report.
    Call this first if you don't know which month to use.

    Takes no arguments and has no side effects.

    Returns a dict with:
      - months: the monthly point-of-sale close files you can pass as month (YYYY-MM, newest
        first, January to November 2026). The newest one is the close in progress.
      - saved_months: months whose report is already saved on the persistent filesystem. The
        read tools (get_validation_report, get_quarantined_rows, get_year_to_date_quality,
        download_clean_csv) answer from these without rerunning the pipeline.
      - required_columns: the columns every close file has.
      - stores: valid store codes with store name and region (the store master).
      - sku_groups: valid product subcategories (the product catalog).
      - validation_rules: the business rules each row must pass, in the order they are checked.
      - note: how these files relate to the Year-End Sales Review dashboard.
    """
    return {
        "months": RECENT_BATCHES,
        "close_in_progress": IN_PROGRESS,
        "saved_months": saved_months(),
        "required_columns": EXPECTED_COLUMNS,
        "stores": STORES[["store_id", "store_name", "region"]].to_dict("records"),
        "sku_groups": CATALOG["subcategory"].tolist(),
        "validation_rules": VALIDATION_RULES,
        "note": ("Each row is one store's daily sales of one product subcategory. Rows that pass every rule are "
                 "published to sales_clean, the table the Year-End Sales Review dashboard reads. Rows from stores "
                 "or products missing from the reference data never reach the dashboard."),
    }


@mcp_enabled(name="run_pos_pipeline", expose_docstring=True)
def run_pos_pipeline(month: str) -> dict:
    """Close one month: run the pipeline on its point-of-sale close file and save the report.

    Args:
      month: the month as YYYY-MM, from 2026-01 to 2026-11; list_available_batches returns the list.

    If the month's report is already saved, nothing runs and nothing is written: the saved
    summary comes back with already_saved=true. Otherwise the pipeline runs once and saves the
    month's report, clean rows (sales_clean) and quarantined rows to the app's persistent
    filesystem, and adds one entry to the run history, which people using the app also see.

    Returns a dict with: month, source (file name), run_at (when the report was saved), via,
    rows_published, rows_quarantined, duplicates (rows dropped), returns (rows routed to the
    returns table), revenue_published (USD), revenue_quarantined (USD on quarantined rows),
    issues (what went wrong -> row count), saved_to, and already_saved.
    """
    return publish_month(*_source_for_tool(month=month), via="AI assistant (MCP)")


@mcp_enabled(name="get_validation_report", expose_docstring=True)
def get_validation_report(month: str) -> list:
    """What each of the 8 pipeline steps found for one month, read from its saved report.

    Args:
      month: the month as YYYY-MM, from 2026-01 to 2026-11 (see list_available_batches).

    Read-only: reads the saved report on the persistent filesystem; nothing is rerun. Fails with
    a message if the month has not been run yet (run it with run_pos_pipeline first).

    Returns a list with one entry per step, in order (load, schema, dedupe, standardize,
    validate, returns, reconcile, publish). Each entry has step, status ("ok", "warn" = fixed
    automatically or a few rows quarantined, "bad" = more than 2% of rows quarantined),
    summary (one sentence), and checks (a list of {rule, passed, failed} row counts).
    """
    report = saved_report(check_batch(month))
    if not report:
        raise not_saved_error(month)
    return report["steps"]


@mcp_enabled(name="get_quarantined_rows", expose_docstring=True)
def get_quarantined_rows(month: str, limit: int = 50, reason: str = "") -> dict:
    """List the rows of one month that failed validation, with what went wrong.

    Args:
      month: the month as YYYY-MM, from 2026-01 to 2026-11 (see list_available_batches).
      limit: maximum number of rows to return (1 to 500, default 50).
      reason: optional filter, e.g. "Store code is blank" or "SKU group isn't in the product
        catalog" (any part of the text, case-insensitive). Empty returns every reason.

    Read-only: reads the month's saved quarantine file; nothing is rerun. Fails with a message
    if the month has not been run yet (run it with run_pos_pipeline first).

    Returns a dict with: month, total_quarantined (all failing rows, even beyond limit),
    revenue_quarantined (USD), by_reason (what went wrong -> row count), and rows (each with
    txn_id, txn_date, store_code, sku_group, qty, amount after standardizing, and reason).
    """
    rej = _saved_quarantine(month)
    reasons = plain_reasons(rej)
    if reason.strip():
        rej = rej[reasons.str.contains(reason.strip(), case=False, regex=False)]
        reasons = reasons[rej.index]
    return {
        "month": month,
        "total_quarantined": int(len(rej)),
        "revenue_quarantined": round(float(rej["amount"].fillna(0).clip(lower=0).sum()), 2),
        "by_reason": reasons.value_counts().to_dict() if len(rej) else {},
        "rows": _quarantine_records(rej, max(1, min(int(limit), 500))),
    }


@mcp_enabled(name="get_year_to_date_quality", expose_docstring=True)
def get_year_to_date_quality() -> dict:
    """Data quality across every saved monthly close of 2026 in one call: use this for trends and year-end questions.

    Takes no arguments. Read-only: reads the saved reports on the persistent filesystem; nothing
    is rerun. Months that haven't been run yet are listed in months_not_run and left out of the
    totals (run them with run_pos_pipeline to include them).

    Returns a dict with:
      - months: one entry per saved month, oldest first, with month, rows_in, rows_published,
        rows_quarantined, duplicates, returns, revenue_published (USD), revenue_quarantined (USD)
        and issues (what went wrong -> row count).
      - months_not_run: months with a close file but no saved report yet.
      - unknown_sku_groups: SKU groups not in the product catalog -> {rows, revenue, first_month,
        months}. A real product here (rather than GIFT-CARD or TEST-ITEM) is revenue that never
        reaches sales_clean or the Year-End Sales Review.
      - unknown_store_codes: store codes not in the store master, in the same shape.
      - totals: the same counts and revenue summed over the saved months.
    """
    months, not_run, unknown = [], [], {"sku_group": {}, "store_code": {}}
    for m in sorted(RECENT_BATCHES):
        report = saved_report(m)
        if not report:
            not_run.append(m)
            continue
        s = {k: v for k, v in report["summary"].items() if k not in ("run_at", "source", "via", "saved_to")}
        s["rows_in"] = s["rows_published"] + s["rows_quarantined"] + s["duplicates"] + s["returns"]
        months.append(s)
        rej = _saved_quarantine(m)
        reasons = rej["reason"].str.replace("Failed: ", "", regex=False)
        for col, rule in (("sku_group", "SKU group is in the product catalog"), ("store_code", "Store code is in the store master")):
            hit = rej[reasons == rule]
            for key, g in hit.groupby(col):
                u = unknown[col].setdefault(key, {"rows": 0, "revenue": 0.0, "first_month": m, "months": 0})
                u["rows"] += len(g); u["revenue"] = round(u["revenue"] + float(g["amount"].clip(lower=0).sum()), 2); u["months"] += 1
    keys = ["rows_in", "rows_published", "rows_quarantined", "duplicates", "returns", "revenue_published", "revenue_quarantined"]
    totals = {k: round(sum(x[k] for x in months), 2) for k in keys}
    return {"months": months, "months_not_run": not_run, "unknown_sku_groups": unknown["sku_group"],
            "unknown_store_codes": unknown["store_code"], "totals": totals}


@mcp_enabled(name="get_pipeline_run_history", expose_docstring=True)
def get_pipeline_run_history(limit: int = 25) -> list:
    """Return recent pipeline runs, newest first, from both the app and AI assistants.

    Args:
      limit: maximum number of runs to return (1 to 25, default 25). Only the last 25 are kept.

    Read-only. Runs are kept on the app's persistent filesystem, so they survive restarts.
    Each run has run_at, month, source (file name), via ("app" or "AI assistant (MCP)"),
    rows_published, rows_quarantined, duplicates, returns, revenue_published (USD),
    revenue_quarantined (USD), issues (what went wrong -> row count) and saved_to (the saved
    report). One entry per saved month: a rerun of a month that is already saved adds nothing.
    Returns an empty list if nothing has run yet.
    """
    return run_history(max(1, min(int(limit), 25)))


# ---------------------------------------------------------------------------
# UI pieces
# ---------------------------------------------------------------------------

ICONS = {"pending": "○", "running": "◌", "ok": "✓", "warn": "!", "bad": "✕"}
LABELS = {"pending": "Waiting", "running": "Running…", "ok": "Passed", "warn": "Passed with fixes", "bad": "Rows quarantined"}


def table(df: pd.DataFrame) -> html.Table:
    return html.Table(
        [html.Thead(html.Tr([html.Th(c) for c in df.columns])),
         html.Tbody([html.Tr([html.Td(v) for v in row]) for row in df.itertuples(index=False)])],
        className="data-table",
    )


REVIEW_BADGES = {"awaiting": "Awaiting your review", "approved": "Approved", "stopped": "Stopped here"}


def step_card(i: int, key: str, title: str, desc: str, state: str = "pending", result: dict | None = None,
              review: str | None = None) -> html.Div:
    """One step in the list. state is the step's result status (pending/ok/warn/bad);
    review is where the person is with it: None, "awaiting", "approved" or "stopped"."""
    body = [html.Div(desc, className="step-desc")]
    if result:
        body.append(html.Div(result["summary"], className="step-summary"))
        detail, body = body, []  # checks/samples go into `detail`; collapsed once the step is approved
        rows = []
        for name, passed, failed in result["checks"]:
            fixed = result.get("fixed_note") and failed
            mark = "✓" if failed == 0 else ("↻" if fixed else "✕")
            cls = "ok" if failed == 0 else ("warn" if fixed else "bad")
            rows.append(html.Tr([
                html.Td(html.Span(mark, className=f"mark {cls}")), html.Td(name),
                html.Td(f"{passed:,} passed", className="num"),
                html.Td(f"{failed:,} {result.get('fixed_word', 'fixed') if fixed else 'failed'}" if failed else "", className=f"num {cls}"),
            ]))
        body.append(html.Table(html.Tbody(rows), className="check-table"))
        if result.get("fixed_note"):
            body.append(html.Div(result["fixed_note"], className="step-note"))
        sample = result.get("sample")
        if sample is not None and len(sample):
            label = "Before → after" if key == "standardize" else "Example rows"
            body.append(html.Details([html.Summary(label), html.Div(table(sample), className="table-wrap")], open=(review == "awaiting")))
        if review == "awaiting":
            body = detail + body
        else:
            body = detail + [html.Details([html.Summary("Checks")] + body, className="step-more")]
    badge_text = REVIEW_BADGES.get(review) or LABELS[state]
    badge_cls = {"awaiting": "running", "stopped": "bad"}.get(review, state)
    if review == "approved":
        badge_text = f"✓ Approved · {LABELS[state].lower()}"
    return html.Div(
        [
            html.Div([html.Span(str(i + 1) if state == "pending" else ICONS[state], className="step-icon"),
                      html.Span(str(i + 1), className="step-num")], className="step-rail"),
            html.Div(
                [html.Div([html.Span(title, className="step-title"), html.Span(badge_text, className=f"badge {badge_cls}")], className="step-head")]
                + body,
                className="step-body",
            ),
        ],
        id=f"step-card-{i}",
        className=f"step {state}" + (f" review-{review}" if review else ""),
    )


def top_stepper(run: dict | None) -> list:
    """The horizontal 1-8 tracker at the top: done steps get a tick, the current one is highlighted."""
    current = run["current"] if run else -1
    status = run["status"] if run else None
    items = []
    for i, (_, title, _) in enumerate(STEPS):
        if run is None or i > current:
            cls, icon = "pending", str(i + 1)
        elif i < current or status == "done":
            cls, icon = "done", "✓"
        elif status == "stopped":
            cls, icon = "stopped", "✕"
        else:
            cls, icon = "current", str(i + 1)
        items.append(html.Div([html.Div(icon, className="hs-dot"), html.Div(title, className="hs-label")], className=f"hs-item {cls}"))
    return items


def pending_steps():
    return [step_card(i, k, t, d) for i, (k, t, d) in enumerate(STEPS)]


def history_table(history: list):
    if not history:
        return html.Div("No runs yet. Published runs from the app and from AI assistants appear here.", className="hint")
    h = pd.DataFrame(history)
    for col in ["duplicates", "source", "month", "via"]:
        if col not in h:
            h[col] = None
    if "batch_date" in h:  # runs recorded before batches became monthly
        h["month"] = h["month"].fillna(h["batch_date"])
    h["source"] = h["source"].fillna("")
    h["revenue_published"] = h["revenue_published"].map("${:,.0f}".format)
    h = h.rename(columns={"run_at": "run at", "rows_published": "published", "rows_quarantined": "quarantined",
                          "revenue_published": "revenue"})
    return html.Div(table(h[["run at", "month", "via", "source", "published", "quarantined", "duplicates", "returns", "revenue"]]), className="table-wrap")


def style_fig(fig, height: int):
    fig.update_layout(
        template="plotly_white", height=height, margin=dict(l=8, r=8, t=4, b=8), font=dict(family=FONT, color=MUTED, size=12),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", bargap=0.35, yaxis_title=None, legend_title=None,
        legend=dict(orientation="h", y=-0.18, x=0), hoverlabel=dict(bgcolor="#fff", bordercolor="#cfd3d1", font=dict(color=INK, size=12)),
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False, linecolor="rgba(0,0,0,0)")
    fig.update_yaxes(showgrid=False, tickfont=dict(color=INK))
    return fig


def results_section(result: dict):
    rej = result["rejected"]
    counts = rej["reason"].value_counts().reset_index() if len(rej) else pd.DataFrame({"reason": [], "count": []})
    counts["reason"] = counts["reason"].str.replace("Failed: ", "", regex=False)
    issues = style_fig(px.bar(counts, x="count", y="reason", orientation="h", color_discrete_sequence=[PINE[2]], text="count"),
                       90 + 36 * max(len(counts), 1))
    issues.update_traces(textposition="outside", cliponaxis=False, width=0.55)
    issues.update_layout(xaxis_title="rows")

    by_store = (
        result["sales"].groupby("store_code", as_index=False)["amount"].sum()
        .merge(STORES, left_on="store_code", right_on="store_id").sort_values("amount")
    )
    store_fig = style_fig(px.bar(by_store, x="amount", y="store_name", orientation="h", color="region", color_discrete_map=REGION_COLORS), 320)
    store_fig.update_layout(xaxis_title="revenue ($)", xaxis_tickprefix="$")

    return html.Div(
        [
            html.Div([card_head("Why rows were quarantined", "First rule each row failed"),
                      dcc.Graph(figure=issues, config={"displayModeBar": False})], className="card"),
            html.Div([card_head("Published revenue by store", "Rows written to sales_clean"),
                      dcc.Graph(figure=store_fig, config={"displayModeBar": False})], className="card"),
        ],
        className="results-grid",
    )


def card_head(title: str, hint: str | None = None, step: str | None = None) -> html.Div:
    return html.Div(
        [html.Div([html.Span(step, className="card-step") if step else None, html.Span(title, className="section-title")], className="card-title"),
         html.Span(hint, className="hint") if hint else None],
        className="card-head",
    )


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

batches = RECENT_BATCHES
FILTER_OPTIONS = [{"label": "All rows", "value": "all"}] + [{"label": o, "value": o} for o in OUTCOMES]
MONO = {"fontFamily": "JetBrains Mono, ui-monospace, monospace", "fontSize": "12px"}

ROWS_GRID = dag.AgGrid(
    id="rows-grid",
    rowData=[],
    columnDefs=[
        {"field": "row", "headerName": "#", "width": 70, "maxWidth": 80, "cellStyle": MONO, "filter": False,
         "comparator": {"function": "(a, b) => Number(a) - Number(b)"}},
        {"field": "outcome", "headerName": "Outcome", "minWidth": 150, "maxWidth": 160, "cellClass": "oc",
         "cellClassRules": {f"oc-{o.lower()}": f"params.value === '{o}'" for o in OUTCOMES}},
        {"field": "reason", "headerName": "Why", "flex": 2, "minWidth": 260, "tooltipField": "reason"},
        {"field": "txn_id", "headerName": "Txn ID", "minWidth": 150, "cellStyle": MONO},
        {"field": "txn_date", "headerName": "Date", "minWidth": 110, "cellStyle": MONO},
        {"field": "store_code", "headerName": "Store", "minWidth": 84, "cellStyle": MONO},
        {"field": "sku_group", "headerName": "SKU group", "minWidth": 130},
        {"field": "qty", "headerName": "Qty", "minWidth": 70, "cellStyle": {**MONO, "textAlign": "right"}, "filter": False},
        {"field": "amount", "headerName": "Amount", "minWidth": 104, "cellStyle": {**MONO, "textAlign": "right"}, "filter": False},
    ],
    # cellDataType False: show every value as text, exactly as it arrived (otherwise AG Grid
    # infers a date type from the first row and blanks dates written like 12/09/2026).
    defaultColDef={"sortable": True, "resizable": True, "filter": True, "flex": 1, "cellDataType": False,
                   "cellClassRules": {"cell-blank": "params.value === '(blank)'"}},
    rowClassRules={f"row-{o.lower()}": f"params.data.outcome === '{o}'" for o in OUTCOMES},
    dashGridOptions={
        "theme": {"function": "themeQuartz.withParams({fontFamily: 'Public Sans, sans-serif', fontSize: 13, "
                              "headerFontWeight: 500, headerTextColor: '#808782', headerBackgroundColor: '#f6f8f7', "
                              "borderColor: 'rgba(15, 35, 30, 0.09)', wrapperBorder: false, wrapperBorderRadius: 0, "
                              "rowBorder: {color: 'rgba(15, 35, 30, 0.06)'}, spacing: 6, accentColor: '#1f6b57', "
                              "rowHoverColor: 'rgba(31, 107, 87, 0.06)'})"},
        "suppressCellFocus": True, "animateRows": False, "tooltipShowDelay": 300,
        "localeText": {"noRowsToShow": "No rows with this outcome"},
    },
    style={"height": "480px"},
)
IDLE_TEXT = "Pick a month, then click Start run. Each of the 8 steps waits for your approval before the next one runs."
BATCH_OPTIONS = [{"label": month_label(b) + ("  ·  close in progress" if b == IN_PROGRESS else ""), "value": b}
                 for b in batches]


# ---------------------------------------------------------------------------
# "How the MCP works" drawer, opened from the header. It quotes the real lines
# in this file that switch MCP on and off, so it can be used to explain the demo.
# ---------------------------------------------------------------------------

SNIPPET_APP = """app = Dash(
    __name__,
    enable_mcp=True,  # MCP server at /_mcp
)"""

SNIPPET_TOOL = """@mcp_enabled(name="get_year_to_date_quality",
             expose_docstring=True)
def get_year_to_date_quality() -> dict:
    \"\"\"Data quality for every monthly close
    of 2026 in one call ...\"\"\"
    ...  # the same pipeline code the app runs"""

SNIPPET_CALLBACKS = """# Only redraws the page: hidden from the AI
@callback(Output("rows-grid", "filterModel"),
          Input("row-filter", "value"),
          mcp_enabled=False)

# Returns real data: stays a tool
@callback(Output("download", "data"),
          Input("download-btn", "n_clicks"),
          mcp_enabled=True,
          mcp_expose_docstring=True)"""

MCP_TOOLS = [list_available_batches, run_pos_pipeline, get_validation_report,
             get_quarantined_rows, get_year_to_date_quality, get_pipeline_run_history]
# (name, exposed?, what it does). Callbacks are defined further down this file.
MCP_CALLBACKS = [
    ("download_clean_csv", True, "The Download clean CSV button. Returns real rows, so the AI can use it."),
    ("drive_review", False, "Start, approve and stop on screen. The AI uses run_pos_pipeline instead."),
    ("on_load", False, "Draws the run history table. The AI uses get_pipeline_run_history."),
    ("filter_rows", False, "Filters the row table on screen."),
]


def mcp_badge(on: bool) -> html.Span:
    return html.Span("mcp on" if on else "mcp off", className=f"mcp-badge {'on' if on else 'off'}")


def code(label: str, text: str) -> html.Div:
    return html.Div([html.Div(label, className="code-label"), html.Pre(html.Code(text), className="code-block")])


def dstep(n: int, title: str, body) -> html.Div:
    return html.Div([html.Span(str(n), className="dstep-num"),
                     html.Div([html.Div(title, className="dstep-title"), html.Div(body, className="dstep-body")])],
                    className="dstep")


def mcp_drawer() -> html.Div:
    tool_rows = [html.Tr([html.Td(f.__name__, className="tool"), html.Td(mcp_badge(True)),
                          html.Td((f.__doc__ or "").strip().splitlines()[0])]) for f in MCP_TOOLS]
    cb_rows = [html.Tr([html.Td(name, className="tool"), html.Td(mcp_badge(on)), html.Td(desc)]) for name, on, desc in MCP_CALLBACKS]
    head = html.Thead(html.Tr([html.Th("Name"), html.Th("MCP"), html.Th("What it does")]))
    return html.Div(
        [
            html.Div(id="drawer-scrim", className="drawer-scrim", n_clicks=0),
            html.Aside(
                [
                    html.Div(
                        [html.Div([html.Div("Under the hood", className="drawer-kicker"),
                                   html.H2("How the MCP works", className="drawer-title")]),
                         html.Button("×", id="drawer-close", className="drawer-close", title="Close", n_clicks=0)],
                        className="drawer-head",
                    ),
                    html.Div(
                        [
                            html.Div([html.Span("Dash 4.3+", className="release-pill"),
                                      html.Span(["Endpoint: ", html.Code("<app-url>/_mcp")], className="release-date")],
                                     className="release"),
                            html.P(["This app is also an MCP server. Claude, ChatGPT or Copilot connect to it and see a list of ",
                                    html.B("tools"), ": Python functions in this file that they can call. Three switches decide what they see."],
                                   className="drawer-lead"),
                            html.Div(
                                [
                                    dstep(1, "One argument turns it on", ["Passing ", html.Code("enable_mcp=True"),
                                                                           " to Dash serves the MCP endpoint next to the app."]),
                                    code("app.py · the Dash app", SNIPPET_APP),
                                    dstep(2, "Plain functions become tools", [html.Code("@mcp_enabled"), " publishes a function. With ",
                                          html.Code("expose_docstring=True"), " its docstring becomes the tool's description: "
                                          "that's how the AI knows when to call it and what the arguments mean."]),
                                    code("app.py · a tool", SNIPPET_TOOL),
                                    dstep(3, "Callbacks are tools unless you turn them off", ["Dash exposes callbacks by default. "
                                          "One that only redraws the screen is useless to an AI (it can't see your browser), so it gets ",
                                          html.Code("mcp_enabled=False"), ". One that returns data keeps ", html.Code("mcp_enabled=True"), "."]),
                                    code("app.py · callbacks", SNIPPET_CALLBACKS),
                                ],
                                className="dsteps",
                            ),
                            html.Div(
                                [
                                    html.H3("What the AI can call in this app", className="drawer-h3"),
                                    html.Div(html.Table([head, html.Tbody(tool_rows + cb_rows)], className="cmp-table"), className="table-scroll"),
                                    html.P(["Dash also adds ", html.Code("get_dash_component"), ", which lets the AI read the layout."],
                                           className="src-body", style={"marginTop": "10px"}),
                                ]
                            ),
                            html.Div(
                                [
                                    html.H3("What happens when you ask a question", className="drawer-h3"),
                                    html.Ol(
                                        [html.Li([html.Div(n, className="flow-name"), html.Div(d, className="flow-detail")]) for n, d in [
                                            ("You ask Claude", "“What's being quarantined over and over this year?”"),
                                            ("Claude reads the tool list", "Names, arguments and docstrings, from /_mcp."),
                                            ("It picks a tool", "get_year_to_date_quality, because its docstring says “use this for trends”."),
                                            ("Dash runs the Python function", "On this server, with the same pipeline code as the Start run button."),
                                            ("JSON comes back", "Claude answers, or draws a chart, from real numbers instead of guessing."),
                                        ]],
                                        className="flow",
                                    ),
                                ]
                            ),
                            html.Div(
                                [
                                    html.H3("What the AI can't see", className="drawer-h3"),
                                    html.Ul(
                                        [html.Li(["Your ", html.B("source code"), ", variables or files: only the tools and layout you expose."]),
                                         html.Li(["Anything you mark ", html.Code("mcp_enabled=False"), "."]),
                                         html.Li(["On Plotly Cloud the endpoint is behind the same ", html.B("sign-in"), " as the app."]),
                                         html.Li(["Runs it publishes land in the same history as yours, saved to ", html.Code(str(STORE_DIR)),
                                                  ", marked ", html.B("via AI assistant (MCP)"), "."])],
                                        className="src-notes",
                                    ),
                                ]
                            ),
                            html.Div("Docs: dash.plotly.com/dash-mcp", className="drawer-foot"),
                        ],
                        className="drawer-body",
                    ),
                ],
                className="drawer", **{"aria-label": "How the MCP works"},
            ),
        ],
        id="drawer-root", className="drawer-root",
    )


app.layout = html.Div(
    [
        dcc.Location(id="url"),
        mcp_drawer(),
        html.Header(
            html.Div(
                [
                    html.Div(
                        [
                            html.Div([COMPANY, html.Span("/", className="sep"), "Finance data", html.Span("/", className="sep"), "sales_clean"],
                                     className="crumbs"),
                            html.H1("Month-end POS close", className="title"),
                            html.Div("Cleans each month's point-of-sale close file from all 9 stores before it lands in sales_clean, "
                                     "the table finance and the Year-End Sales Review read. A person approves every step.",
                                     className="summary"),
                        ]
                    ),
                    html.Div(
                        [html.Span([html.B(str(len(RECENT_BATCHES))), " monthly closes"], className="meta-pill"),
                         html.Span([html.B("8"), " reviewed steps"], className="meta-pill"),
                         html.Span([html.B("MCP"), " /_mcp"], className="meta-pill mono"),
                         html.Button([html.Span("⚙", className="btn-icon"), "How the MCP works"], id="drawer-open",
                                     className="btn btn-glass", n_clicks=0)],
                        className="header-meta",
                    ),
                ],
                className="header-inner",
            ),
            className="header",
        ),
        html.Main(
            [
                # 1. Data
                html.Section(
                    [
                        card_head("Choose data", "One close file per month of 2026", step="1"),
                        html.Div(
                            [
                                html.Div(
                                    [html.Label("Monthly close file", htmlFor="batch", className="field-label"),
                                     dcc.Dropdown(BATCH_OPTIONS, batches[0], id="batch", clearable=False, searchable=False)],
                                    className="field",
                                ),
                            ],
                            className="source-grid single",
                        ),
                        html.Div(
                            ["Each file holds one month of daily sales from all 9 stores, with columns ",
                             html.Code(", ".join(EXPECTED_COLUMNS)), "."],
                            className="upload-status",
                        ),
                        html.Div(
                            [html.Button("Start run", id="run", className="btn btn-primary"),
                             html.Button("Download clean CSV", id="download-btn", className="btn btn-ghost")],
                            className="source-actions",
                        ),
                        dcc.Download(id="download"),
                    ],
                    className="card",
                ),
                # 2. Review (sticks to the top while scrolling through the step details)
                html.Section(
                    [
                        card_head("Review each step", "Nothing is published until step 8 is approved", step="2"),
                        html.Div(top_stepper(None), id="top-stepper", className="hstepper"),
                        html.Div(
                            [
                                html.Div(IDLE_TEXT, id="review-text", className="review-text"),
                                html.Div(
                                    [html.Button("Stop run", id="stop", className="btn btn-soft-bad", disabled=True),
                                     html.Button("Approve & continue", id="approve", className="btn btn-primary", disabled=True)],
                                    className="review-actions",
                                ),
                            ],
                            className="review-bar",
                        ),
                    ],
                    className="card review-card",
                ),
                dcc.Store(id="run-state"),
                dcc.Store(id="scroll-sink"),
                html.Div(pending_steps(), id="steps", className="stepper"),
                html.Div(id="results"),
                html.Section([card_head("Run history", f"Saved to {STORE_DIR} · shared by the app and its MCP tools" if PERSISTENT else
                                       f"⚠ Not persistent: saved to {STORE_DIR}, lost on restart. Attach a persistent filesystem at /data."), html.Div(id="history")],
                             className="card"),
                html.Section(
                    [
                        card_head("Every row in this batch", "Green rows were published; red rows were quarantined"),
                        dcc.RadioItems(FILTER_OPTIONS, "all", id="row-filter", inline=True, className="seg"),
                        html.Div(ROWS_GRID, className="grid-wrap"),
                        html.Div("Values are shown as they arrived in the file. Sort or filter any column from its header.",
                                 className="hint grid-hint"),
                    ],
                    id="dataset-card", className="card", style={"display": "none"},
                ),
                html.Footer("Summit & Pine Outfitters and every number here are fictional. MCP endpoint: <app-url>/_mcp", className="foot"),
            ],
            className="main",
        ),
    ]
)


# ---------------------------------------------------------------------------
# Callbacks. Dash exposes callbacks as MCP tools by default, but a tool call does
# not change anyone's browser, so callbacks that only redraw the page are excluded
# (mcp_enabled=False) and each one names the tool above that does the same job.
# download_clean_csv returns real data, so it stays a tool.
# ---------------------------------------------------------------------------

@callback(Output("history", "children", allow_duplicate=True), Input("url", "pathname"),
          prevent_initial_call="initial_duplicate",
          mcp_enabled=False)  # only draws the history table; tool: get_pipeline_run_history
def on_load(_):
    """Fill the Run history panel when the page opens."""
    return history_table(run_history())


def render_run(run: dict | None):
    """Turn the run state into (top stepper, review text, approve label, approve/stop disabled, step cards, results)."""
    if run is None:
        return top_stepper(None), IDLE_TEXT, "Approve & continue", True, True, pending_steps(), None, [], {"display": "none"}, FILTER_OPTIONS
    raw, month, source = get_source(run["choice"])
    current, status, n = run["current"], run["status"], len(STEPS)
    results = dict(islice(run_steps(raw, month, source), current + 1))  # only the steps reached so far

    cards = []
    for i, (key, title, desc) in enumerate(STEPS):
        if i > current:
            cards.append(step_card(i, key, title, desc))
            continue
        result = results[key]
        if key == "publish" and status != "done":  # not written until the reviewer approves it
            result = {**result, "summary": f"{len(result['data']):,} rows and ${result['data']['amount'].sum():,.0f} revenue "
                                           "ready to write to sales_clean. Approve to publish."}
        review = "approved" if (i < current or status == "done") else ("stopped" if status == "stopped" else "awaiting")
        cards.append(step_card(i, key, title, desc, result["status"], result, review))

    title = STEPS[current][1]
    if status == "done":
        s = run["summary"]
        if s.get("already_saved"):
            text = (f"✓ All 8 steps approved. The {month_label(month)} report was already saved on {s['run_at']} "
                    f"(via {s.get('via', 'app')}), so it was not written again. It stays at {s['saved_to']}.")
        else:
            text = (f"✓ Published {source} ({month_label(month)}): {s['rows_published']:,} rows, "
                    f"{s['rows_quarantined']} quarantined, ${s['revenue_published']:,.0f} revenue. "
                    f"Report saved to {s['saved_to']}.")
        rows = row_outcomes(results)
        counts = rows["outcome"].value_counts()
        options = [{"label": f"All rows · {len(rows):,}", "value": "all"}] + [
            {"label": f"{o} · {counts.get(o, 0):,}", "value": o} for o in OUTCOMES]
        return (top_stepper(run), text, "Approve & continue", True, True, cards, results_section(final_result(results)),
                rows.astype(str).to_dict("records"), {}, options)
    if status == "stopped":
        text = f"✕ Run stopped at step {current + 1} of {n} ({title}). Nothing was published. Click Start run to begin again."
        return top_stepper(run), text, "Approve & continue", True, True, cards, None, [], {"display": "none"}, FILTER_OPTIONS
    last = current == n - 1
    text = html.Span([html.B(f"Step {current + 1} of {n}: {title}. "), f"{source} · {month_label(month)}. ",
                      "Check the result below, then approve to " + ("publish." if last else "run the next step.")])
    return top_stepper(run), text, ("Approve & publish" if last else "Approve & continue"), False, False, cards, None, [], {"display": "none"}, FILTER_OPTIONS


@callback(
    Output("run-state", "data"),
    Output("top-stepper", "children"),
    Output("review-text", "children"),
    Output("approve", "children"),
    Output("approve", "disabled"),
    Output("stop", "disabled"),
    Output("steps", "children"),
    Output("results", "children"),
    Output("history", "children"),
    Output("rows-grid", "rowData"),
    Output("dataset-card", "style"),
    Output("row-filter", "options"),
    Output("row-filter", "value"),
    Input("run", "n_clicks"),
    Input("approve", "n_clicks"),
    Input("stop", "n_clicks"),
    Input("batch", "value"),
    State("run-state", "data"),
    prevent_initial_call=True,
    mcp_enabled=False,  # drives the on-screen review; tool: run_pos_pipeline
)
def drive_review(_start, _approve, _stop, choice, run):
    """Start a run, approve the current step (which runs the next one), or stop. Changing the data resets it."""
    trigger = ctx.triggered_id
    history = no_update
    if trigger == "batch":
        run = None
    elif trigger == "run":
        run = {"choice": choice, "current": 0, "status": "review"}
    elif not run or run["status"] != "review":
        return (no_update,) * 13  # stale click
    elif trigger == "stop":
        run = {**run, "status": "stopped"}
    elif run["current"] < len(STEPS) - 1:
        run = {**run, "current": run["current"] + 1}
    else:  # last step approved: publish
        summary = publish_month(*get_source(run["choice"]), via="app")  # skips the write if already saved
        run = {**run, "status": "done", "summary": summary}
        history = history_table(run_history())
    try:
        rendered = render_run(run)
    except ValueError as e:
        run, rendered = None, render_run(None)
        rendered = (rendered[0], f"Can't start: {e}") + rendered[2:]
    *view, row_data, card_style, filter_options = rendered
    return (run, *view, history, row_data, card_style, filter_options, "all")


@callback(Output("rows-grid", "filterModel"), Input("row-filter", "value"), prevent_initial_call=True,
          mcp_enabled=False)  # only filters the on-screen table; tool: get_quarantined_rows
def filter_rows(outcome):
    """Show all rows, or only one outcome, in the row table."""
    if not outcome or outcome == "all":
        return {}
    return {"outcome": {"filterType": "text", "type": "equals", "filter": outcome}}


# Open and close the MCP drawer in the browser; no server round trip.
app.clientside_callback(
    """function(openClicks, closeClicks, scrimClicks) {
        const id = dash_clientside.callback_context.triggered_id;
        return id === "drawer-open" ? "drawer-root open" : "drawer-root";
    }""",
    Output("drawer-root", "className"),
    Input("drawer-open", "n_clicks"),
    Input("drawer-close", "n_clicks"),
    Input("drawer-scrim", "n_clicks"),
    prevent_initial_call=True,
)


# Keep the step being reviewed in view.
app.clientside_callback(
    """function(run) {
        if (run && run.status === "review") {
            const el = document.getElementById("step-card-" + run.current);
            if (el) setTimeout(() => el.scrollIntoView({behavior: "smooth", block: "center"}), 50);
        }
        return window.dash_clientside.no_update;
    }""",
    Output("scroll-sink", "data"),
    Input("run-state", "data"),
)


@callback(
    Output("download", "data"),
    Input("download-btn", "n_clicks"),
    State("batch", "value"),
    prevent_initial_call=True,
    mcp_enabled=True,
    mcp_expose_docstring=True,
)
def download_clean_csv(n_clicks: int | None, batch: str) -> dict:
    """Return the cleaned sales rows of one batch as a CSV file (the "Download clean CSV" button).

    Use this to get the actual clean rows; run_pos_pipeline only returns counts.
    Read-only. If the month's report is saved, the rows come straight from its saved
    sales_clean file on the persistent filesystem. If not, the pipeline runs for this download
    only and nothing is saved.

    Args:
      n_clicks: button click count; any value works (pass 1).
      batch: the month as YYYY-MM, from 2026-01 to 2026-11 (see list_available_batches).

    Returns a dict with filename ("sales_clean_<month>.csv") and content: the CSV text with
    columns txn_id, txn_date (YYYY-MM-DD), store_code, sku_group, qty, amount (USD, number).
    Only sales rows that passed every validation rule are included; returns, duplicates and
    quarantined rows are left out.
    """
    month = check_batch(batch)
    saved = STORE_DIR / "sales_clean" / f"{month}.csv"
    if saved_report(month) and saved.exists():
        sales = pd.read_csv(saved, dtype={"store_code": str})
    else:
        sales = clean_batch(*get_source(month))["sales"]
    return dcc.send_data_frame(sales.to_csv, f"sales_clean_{month}.csv", index=False)


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 8061)))
