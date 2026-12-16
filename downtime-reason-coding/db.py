"""
SQLite storage for coded downtime events.

On Plotly Cloud the database lives on a persistent filesystem: attach one at a mount
path such as /data and set the environment variable DATA_DIR=/data. Locally it falls
back to ./data_local. Persistent filesystems are network filesystems, so every
connection uses journal_mode=DELETE (never WAL), as the Plotly Cloud docs require.

This is a public demo, so the database is kept small:
- It starts empty. Only visitors add rows.
- It holds at most MAX_ROWS stops. When a save goes past that, the oldest saves are
  deleted (first in, first out) in the same transaction.
- Visitors can only save stops the app issued (ids are validated and the event
  details are rebuilt on the server), at most MAX_PER_SAVE per click and
  MAX_PER_SESSION per page load.
- If the file ever grows past MAX_DB_BYTES or is corrupted, it is rebuilt.
- Inputs are picked from fixed lists and every query is parameterized.
"""

import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import plant

DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).parent / "data_local"))
PERSISTENT = "DATA_DIR" in os.environ
DB_PATH = DATA_DIR / "downtime.db"

MAX_ROWS = 500            # rows kept in the table; the oldest go first past this
MAX_PER_SESSION = 30      # rows one page load may save
MAX_PER_SAVE = 12         # rows one click may save
MAX_DB_BYTES = 5_000_000  # safety net: rebuild if the file grows past this

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_id   TEXT PRIMARY KEY,
    line       TEXT NOT NULL,
    machine    TEXT NOT NULL,
    alarm      TEXT NOT NULL,
    stopped_at TEXT NOT NULL,
    minutes    INTEGER NOT NULL,
    category   TEXT NOT NULL,
    reason     TEXT NOT NULL,
    action     TEXT NOT NULL,
    source     TEXT NOT NULL CHECK (source = 'user'),
    session    TEXT,
    saved_at   TEXT NOT NULL
);
"""

INSERT_SQL = """INSERT OR IGNORE INTO events
    (event_id, line, machine, alarm, stopped_at, minutes,
     category, reason, action, source, session, saved_at)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"""

REPORT_SQL = """SELECT event_id, line, machine, alarm, stopped_at, minutes,
       category, reason, action, source, session, saved_at
FROM events
ORDER BY saved_at DESC, stopped_at DESC"""

# Keep the newest MAX_ROWS rows, delete the rest (oldest saves first)
TRIM_SQL = """DELETE FROM events WHERE event_id IN (
    SELECT event_id FROM events ORDER BY saved_at DESC, rowid DESC LIMIT -1 OFFSET ?)"""


def _now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)  # we manage transactions
    conn.execute("PRAGMA journal_mode=DELETE")
    conn.row_factory = sqlite3.Row
    return conn


def _too_big():
    return DB_PATH.exists() and DB_PATH.stat().st_size > MAX_DB_BYTES


def connect():
    """Open the database, rebuilding it first if it is corrupted or too big."""
    if _too_big():
        DB_PATH.unlink(missing_ok=True)
    try:
        conn = _connect()
        conn.executescript(SCHEMA)
    except sqlite3.DatabaseError:  # "file is not a database": start over
        DB_PATH.unlink(missing_ok=True)
        conn = _connect()
        conn.executescript(SCHEMA)
    # Older versions seeded sample rows every hour; drop any that are still there
    conn.execute("DELETE FROM events WHERE source = 'seed'")
    return conn


def save(rows, session):
    """
    Validate and write coded stops. Returns (saved_ids, message, sql_summary).
    Only category, reason and action are taken from the browser; everything else is
    rebuilt from the event id.
    """
    clean = []
    for r in rows[:MAX_PER_SAVE]:
        eid = str(r.get("event_id", ""))
        ev = plant.event_from_id(eid)
        if ev is None or not plant.id_is_recent(eid):
            continue
        cat, reason, action = r.get("category"), r.get("reason"), r.get("action")
        if cat not in plant.REASONS or reason not in plant.REASONS[cat] or action not in plant.ACTIONS:
            continue
        clean.append((ev, cat, reason, action))
    if not clean:
        return [], "Nothing to save: pick a category, reason and action for at least one stop.", None

    t0 = time.perf_counter()
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        mine = conn.execute("SELECT COUNT(*) FROM events WHERE session = ?", (session,)).fetchone()[0]
        room = MAX_PER_SESSION - mine
        if room <= 0:
            conn.execute("ROLLBACK")
            return [], f"You've saved {mine} stops from this page, the limit. Reload for a new session.", None
        saved_at = _now_iso()
        saved = []
        for ev, cat, reason, action in clean[:room]:
            cur = conn.execute(INSERT_SQL, (
                ev["event_id"], ev["line"], ev["machine"], ev["alarm"], ev["stopped_at"], ev["minutes"],
                cat, reason, action, "user", session, saved_at))
            if cur.rowcount:
                saved.append(ev["event_id"])
        trimmed = conn.execute(TRIM_SQL, (MAX_ROWS,)).rowcount
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
    ms = (time.perf_counter() - t0) * 1000
    skipped = len(clean) - len(saved)
    if not saved:
        return [], "Nothing new to save: those stops are already in the database.", None
    msg = f"Saved {len(saved)} stop{'s' * (len(saved) != 1)} to the database."
    if skipped:
        msg += f" {skipped} skipped (already saved, or over the demo limit)."
    if trimmed:
        msg += f" The table is capped at {MAX_ROWS} rows, so the {trimmed} oldest were removed."
    return saved, msg, {"rows": len(saved), "ms": ms, "at": saved_at, "trimmed": trimmed}


def report():
    """Every coded stop in the database, newest save first, plus timing for the UI."""
    t0 = time.perf_counter()
    conn = connect()
    try:
        rows = [dict(r) for r in conn.execute(REPORT_SQL)]
    finally:
        conn.close()
    return rows, (time.perf_counter() - t0) * 1000, _now_iso()
