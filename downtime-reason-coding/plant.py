"""
The bottling plant: its lines, machines and downtime reason codes, plus a generator
for line stops. All of it is synthetic.

A stop is fully determined by its event id. The id carries the minute the stop was
issued (8 hex digits of epoch minutes) followed by 4 random hex digits, and seeds the
random generator that picks the line, machine, PLC alarm and duration. The server can
therefore rebuild any event from its id alone and never has to trust event details
sent back from the browser.
"""

import random
import re
import time
from datetime import datetime, timezone

LINES = ["Line 1 · Cans", "Line 2 · PET", "Line 3 · Glass"]

MACHINES = ["Depalletizer", "Rinser", "Filler", "Capper", "Labeler", "Case packer", "Palletizer"]

# Category -> reason -> (machines it happens on, PLC alarms that hint at it, typical minutes)
TAXONOMY = {
    "Mechanical": {
        "Jam / blockage": (["Depalletizer", "Capper", "Labeler", "Case packer"],
                           ["Infeed photo-eye blocked > 30 s", "Starwheel torque limit"], 9),
        "Worn or broken part": (["Filler", "Capper", "Case packer", "Palletizer"],
                                ["Vibration high on gearbox", "Chain tension fault"], 38),
        "Adjustment needed": (["Labeler", "Capper", "Case packer"],
                              ["Guide rail position error", "Registration drift"], 12),
    },
    "Electrical": {
        "Sensor fault": (MACHINES, ["Sensor signal lost", "Encoder count mismatch"], 14),
        "Motor / drive trip": (["Filler", "Palletizer", "Depalletizer", "Rinser"],
                               ["VFD overcurrent trip", "Motor thermal overload"], 22),
        "PLC / HMI fault": (MACHINES, ["Comms timeout to PLC", "HMI watchdog reset"], 16),
    },
    "Material": {
        "Packaging ran out": (["Labeler", "Case packer", "Capper", "Depalletizer"],
                              ["Low supply: labels", "Low supply: caps", "Infeed empty"], 11),
        "Bad material lot": (["Capper", "Labeler", "Filler"],
                             ["Reject rate > 5 %", "Cap application failures"], 26),
        "Waiting on forklift": (["Depalletizer", "Palletizer"],
                                ["Pallet station empty", "Outfeed full"], 13),
    },
    "Changeover": {
        "Format change": (["Filler", "Capper", "Labeler", "Case packer"],
                          ["Manual stop: recipe change", "Format parts requested"], 45),
        "Product / flavour change": (["Filler", "Rinser"],
                                     ["Manual stop: product change", "Tank switch requested"], 30),
        "Cleaning (CIP)": (["Filler", "Rinser"], ["CIP sequence started", "Sanitation hold"], 40),
    },
    "Quality": {
        "Fill level out of spec": (["Filler"], ["Fill-level inspector rejects", "Underfill alarm"], 15),
        "Label or code defect": (["Labeler"], ["Vision reject: label", "Date code unreadable"], 10),
        "Seal / torque failure": (["Capper"], ["Torque check failed", "Leak tester rejects"], 18),
    },
    "People": {
        "No operator at station": (MACHINES, ["Manual stop: operator call", "Station unattended"], 12),
        "Break not covered": (MACHINES, ["Manual stop", "Line paused by operator"], 15),
        "Meeting / training": (MACHINES, ["Manual stop: planned", "Line paused by supervisor"], 20),
    },
}

CATEGORIES = list(TAXONOMY)
REASONS = {cat: list(reasons) for cat, reasons in TAXONOMY.items()}
ALL_REASONS = [(cat, r) for cat, rs in TAXONOMY.items() for r in rs]

ACTIONS = [
    "Cleared and restarted",
    "Adjusted settings",
    "Replaced part",
    "Called maintenance",
    "Waited for supply",
    "Planned stop",
]

# How often each reason happens: mechanical jams and changeovers dominate
WEIGHTS = {
    "Jam / blockage": 9, "Worn or broken part": 3, "Adjustment needed": 4,
    "Sensor fault": 4, "Motor / drive trip": 2, "PLC / HMI fault": 1,
    "Packaging ran out": 5, "Bad material lot": 2, "Waiting on forklift": 3,
    "Format change": 3, "Product / flavour change": 2, "Cleaning (CIP)": 1,
    "Fill level out of spec": 2, "Label or code defect": 3, "Seal / torque failure": 2,
    "No operator at station": 3, "Break not covered": 2, "Meeting / training": 1,
}

EVENT_ID = re.compile(r"^[0-9a-f]{12}$")


def now_minute():
    return int(time.time() // 60)


def new_event_id(rng=random, minute=None):
    minute = now_minute() if minute is None else minute
    return f"{minute:08x}{rng.getrandbits(16):04x}"


def event_from_id(event_id):
    """Rebuild a stop from its id. Returns None if the id is malformed."""
    if not EVENT_ID.match(event_id or ""):
        return None
    minute = int(event_id[:8], 16)
    rng = random.Random(event_id)
    cat, reason = rng.choices(ALL_REASONS, weights=[WEIGHTS[r] for _, r in ALL_REASONS])[0]
    machines, alarms, typical = TAXONOMY[cat][reason]
    minutes = max(2, round(rng.lognormvariate(0, 0.45) * typical))
    stopped = (minute - rng.randint(4, 180)) * 60
    return {
        "event_id": event_id,
        "line": rng.choice(LINES),
        "machine": rng.choice(machines),
        "alarm": rng.choice(alarms),
        "stopped_at": datetime.fromtimestamp(stopped, timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "minutes": minutes,
        "true_category": cat,
        "true_reason": reason,
    }


def id_is_recent(event_id, max_age_min=6 * 60):
    """Only accept ids issued in the last few hours and not in the future."""
    minute = int(event_id[:8], 16)
    return now_minute() - max_age_min <= minute <= now_minute() + 2


def new_batch(n=6):
    """A fresh batch of unclassified stops for one visitor's page load."""
    rng = random.SystemRandom()
    rows = []
    for _ in range(n):
        ev = event_from_id(new_event_id(rng))
        rows.append({k: ev[k] for k in ("event_id", "line", "machine", "alarm", "stopped_at", "minutes")}
                    | {"category": None, "reason": None, "action": None, "saved": False})
    rows.sort(key=lambda r: r["stopped_at"])
    return rows
