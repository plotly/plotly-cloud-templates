"""Generate 100% synthetic Zendesk Support-shaped data into ./data/*.csv.

Column names mirror the Zendesk Ticketing API. Nested objects are flattened the way
pandas.json_normalize flattens an API response ("via.channel", "satisfaction_rating.score",
"reply_time_in_minutes.calendar", ...), so a live pull can replace these CSVs without
changing app.py. Re-running with the same SEED reproduces identical files.

Built-in stories (all fictional):
  1. Product launch "v5" on 2026-09-14 floods the Integrations group; its first-reply SLA
     collapses for ~6 weeks and the backlog climbs.
  2. Chat and messaging grow steadily while email shrinks.
  3. A tag cluster (api_v5, webhook_errors, sso_login) drives most reopens.
  4. CSAT dips in Billing & Accounts during a pricing change (May–Sep 2026).
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 59
TODAY = pd.Timestamp("2026-11-10")
START = pd.Timestamp("2025-01-01")
LAUNCH = pd.Timestamp("2026-09-14")
PRICING = (pd.Timestamp("2026-05-01"), pd.Timestamp("2026-09-15"))
BIZ_OPEN, BIZ_CLOSE = 8 * 60, 18 * 60  # business hours Mon–Fri 08:00–18:00

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
rng = np.random.default_rng(SEED)

# ---------------------------------------------------------------- groups
GROUPS = pd.DataFrame({
    "id": [360001184211, 360001184231, 360001184251, 360001184271, 360001184291, 360001184311],
    "name": ["Tier 1 Support", "Billing & Accounts", "Technical Support", "Integrations",
             "Enterprise Success", "Onboarding"],
    "description": ["Front line, all channels", "Invoices, refunds and plans", "Product bugs and outages",
                    "API, webhooks and connected apps", "Named-account escalations", "New customer setup"],
})
GROUPS["created_at"] = "2023-02-14T09:12:00Z"
BASE_WEEKLY = dict(zip(GROUPS["id"], [25, 13, 17, 9, 6, 7]))
G = dict(zip(GROUPS["name"], GROUPS["id"]))

# ---------------------------------------------------------------- agents (users with role=agent)
FIRST = ["Avery", "Jordan", "Priya", "Marcus", "Elena", "Kenji", "Sofia", "Liam", "Amara", "Diego",
         "Hannah", "Ravi", "Chloe", "Mateo", "Nadia", "Owen", "Ines", "Tomas", "Yara", "Felix",
         "Leah", "Arjun", "Maren", "Caleb", "Zoe", "Hugo", "Noor", "Emil", "Talia", "Jonas"]
LAST = ["Brooks", "Chen", "Okafor", "Lindqvist", "Patel", "Moreau", "Tanaka", "Silva", "Novak", "Reyes",
        "Fischer", "Kim", "Duarte", "Walsh", "Haddad", "Ibarra", "Varga", "Nyberg", "Costa", "Mensah"]
AGENTS_PER_GROUP = dict(zip(GROUPS["id"], [8, 4, 5, 3, 3, 3]))
rows, uid = [], 381000004101
for gid, n in AGENTS_PER_GROUP.items():
    for _ in range(n):
        rows.append({"id": uid, "default_group_id": gid})
        uid += int(rng.integers(7, 40))
users = pd.DataFrame(rows)
first = rng.permutation(FIRST)[: len(users)]
users["name"] = [f"{f} {rng.choice(LAST)}" for f in first]
users["role"] = "agent"
users["email"] = [n.lower().replace(" ", ".") + "@support.example.com" for n in users["name"]]
users = users[["id", "name", "email", "role", "default_group_id"]]

# ---------------------------------------------------------------- weekly arrivals per group
weeks = pd.date_range(START - pd.Timedelta(days=START.weekday()), TODAY, freq="W-MON")
t_years = (weeks - START).days.to_numpy() / 365.25
trend = 1 + 0.22 * t_years                                    # business growth
season = 1 + 0.10 * np.cos(2 * np.pi * (weeks.day_of_year.to_numpy() - 20) / 365.25)  # Jan peak
season = np.where((weeks.month == 12) & (weeks.day > 18), 0.6, season)               # holiday lull
since_launch = (weeks - LAUNCH).days.to_numpy() / 7
launch_shape = np.where(since_launch >= 0, np.exp(-np.clip(since_launch, 0, None) / 4.5), 0)

lam = {}
for gid, base in BASE_WEEKLY.items():
    spike = 1.0
    if gid == G["Integrations"]:
        spike = 1 + 2.8 * launch_shape
    elif gid == G["Technical Support"]:
        spike = 1 + 0.45 * launch_shape
    elif gid == G["Tier 1 Support"]:
        spike = 1 + 0.25 * launch_shape
    elif gid == G["Billing & Accounts"]:
        spike = 1 + 0.25 * ((weeks >= PRICING[0]) & (weeks < PRICING[1]))
    lam[gid] = base * trend * season * spike

# staffing (capacity) grows with the plan, not with surprises → load factor drives reply times
load = {gid: lam[gid] / (BASE_WEEKLY[gid] * trend * season * 1.02) for gid in BASE_WEEKLY}

DOW_W = np.array([1.25, 1.15, 1.1, 1.05, 0.95, 0.32, 0.25])
HOUR_ASYNC = np.array([1, .6, .4, .3, .3, .5, 1, 2, 4, 6.5, 7, 6.5, 5, 5.5, 6, 5.5, 4.5, 3.5, 3, 2.6, 2.2, 1.9, 1.6, 1.2])
HOUR_LIVE = np.array([0, 0, 0, 0, 0, 0, 0, 1.5, 3, 5.5, 6.5, 6.5, 6, 6, 6.5, 6, 5, 4, 3.2, 2.8, 2.4, 1.8, 0, 0])

CHANNELS = ["email", "web", "chat", "native_messaging", "voice"]
SHARE_START = np.array([0.46, 0.24, 0.12, 0.08, 0.10])
SHARE_END = np.array([0.26, 0.18, 0.32, 0.18, 0.06])

recs = []
for gid in BASE_WEEKLY:
    counts = rng.poisson(lam[gid])
    for wi, (wk, n) in enumerate(zip(weeks, counts)):
        if n == 0:
            continue
        frac = min(max((wk - START).days / (TODAY - START).days, 0), 1)
        share = SHARE_START + (SHARE_END - SHARE_START) * frac
        if gid == G["Enterprise Success"]:
            share = share * np.array([1.8, 0.6, 0.6, 0.4, 1.4])
        elif gid == G["Integrations"]:
            share = share * np.array([1.6, 1.5, 0.45, 0.45, 0.4])
        share = share / share.sum()
        ch = rng.choice(CHANNELS, n, p=share)
        dow = rng.choice(7, n, p=DOW_W / DOW_W.sum())
        live = np.isin(ch, ["chat", "voice"])
        hr = np.where(live, rng.choice(24, n, p=HOUR_LIVE / HOUR_LIVE.sum()),
                      rng.choice(24, n, p=HOUR_ASYNC / HOUR_ASYNC.sum()))
        ts = wk + pd.to_timedelta(dow, "D") + pd.to_timedelta(hr * 60 + rng.integers(0, 60, n), "m") \
            + pd.to_timedelta(rng.integers(0, 60, n), "s")
        for c, t in zip(ch, ts):
            if START <= t < TODAY:
                recs.append((gid, c, t, load[gid][wi], wk))

t = pd.DataFrame(recs, columns=["group_id", "via.channel", "created_at", "load", "week"])
t = t.sort_values("created_at").reset_index(drop=True)
N = len(t)
t["id"] = np.arange(100421, 100421 + N)
gname = t["group_id"].map(dict(zip(GROUPS["id"], GROUPS["name"])))

# ---------------------------------------------------------------- priority, type, assignee, org
p_pri = np.tile([0.15, 0.58, 0.20, 0.07], (N, 1))
p_pri[gname == "Enterprise Success"] = [0.05, 0.45, 0.32, 0.18]
in_launch = (t["created_at"] >= LAUNCH) & (t["created_at"] < LAUNCH + pd.Timedelta(weeks=6))
p_pri[(gname == "Integrations") & in_launch] = [0.06, 0.44, 0.36, 0.14]
cum = p_pri.cumsum(1)
t["priority"] = np.array(["low", "normal", "high", "urgent"])[(rng.random(N)[:, None] > cum).sum(1)]
t["type"] = rng.choice(["question", "incident", "problem", "task"], N, p=[0.45, 0.30, 0.10, 0.15])

agents_by_group = users.groupby("default_group_id")["id"].apply(list).to_dict()
t["assignee_id"] = [rng.choice(agents_by_group[g]) for g in t["group_id"]]
org_ids = 361000000000 + np.sort(rng.choice(900000, 420, replace=False)) * 17
org_w = 1 / np.arange(1, 421) ** 0.8
t["organization_id"] = rng.choice(org_ids, N, p=org_w / org_w.sum())

# ---------------------------------------------------------------- tags & subjects
TAG_POOL = {
    "Tier 1 Support": (["password_reset", "how_to", "account_access", "feature_request", "bug_report", "mobile_app"],
                       [0.22, 0.26, 0.16, 0.12, 0.12, 0.12]),
    "Billing & Accounts": (["invoice", "refund", "payment_failed", "plan_change", "tax_vat"],
                           [0.28, 0.20, 0.18, 0.24, 0.10]),
    "Technical Support": (["bug_report", "performance", "data_export", "outage", "sso_login", "mobile_app"],
                          [0.30, 0.18, 0.14, 0.08, 0.15, 0.15]),
    "Integrations": (["api", "webhook_errors", "salesforce_sync", "slack_app", "sso_login"],
                     [0.30, 0.18, 0.22, 0.18, 0.12]),
    "Enterprise Success": (["escalation", "account_review", "sso_login", "data_export", "security_review"],
                           [0.30, 0.20, 0.18, 0.14, 0.18]),
    "Onboarding": (["setup", "data_import", "training", "sso_login", "how_to"],
                   [0.30, 0.24, 0.16, 0.14, 0.16]),
}
SUBJECT = {
    "password_reset": ["Can't reset my password", "Password reset email never arrives"],
    "how_to": ["How do I export a report?", "Where do I change notification settings?"],
    "account_access": ["Locked out of my account", "User can't log in after invite"],
    "feature_request": ["Request: bulk edit for records", "Can we get dark mode?"],
    "bug_report": ["Dashboard shows blank widgets", "Save button does nothing"],
    "mobile_app": ["iOS app crashes on launch", "Android push notifications missing"],
    "invoice": ["Need a copy of last month's invoice", "Invoice address is wrong"],
    "refund": ["Refund for duplicate charge", "Requesting refund after downgrade"],
    "payment_failed": ["Card declined on renewal", "Payment failed but account charged"],
    "plan_change": ["Upgrade to annual plan", "How do I add seats?"],
    "tax_vat": ["VAT ID missing on invoice", "Tax exemption certificate"],
    "pricing_change": ["Why did my price go up?", "Question about new pricing tiers"],
    "performance": ["Pages loading very slowly", "Search timing out"],
    "data_export": ["CSV export missing columns", "Scheduled export failed"],
    "outage": ["Service unavailable (503)", "App down for our whole team"],
    "sso_login": ["SSO login loop after update", "SAML assertion rejected"],
    "api": ["API returns 401 with valid key", "Rate limit questions for API"],
    "webhook_errors": ["Webhooks failing with timeout", "Webhook payload missing fields"],
    "salesforce_sync": ["Salesforce sync stuck", "Duplicate records from CRM sync"],
    "slack_app": ["Slack app not posting updates", "Reinstall Slack integration"],
    "api_v5": ["v5 API breaking change on /records", "Migrating to v5 endpoints"],
    "escalation": ["Escalation: renewal at risk", "Exec escalation on open bug"],
    "account_review": ["Quarterly account review prep", "Usage review request"],
    "security_review": ["Security questionnaire", "Need SOC 2 report"],
    "setup": ["Help with initial setup", "Configuring workspace defaults"],
    "data_import": ["Import failing on row 1,204", "Mapping fields during import"],
    "training": ["Book admin training session", "Training for new team members"],
}
tags, subjects = [], []
for i in range(N):
    g = gname.iat[i]
    pool, w = TAG_POOL[g]
    k = rng.choice([1, 2, 3], p=[0.55, 0.33, 0.12])
    tg = list(rng.choice(pool, k, replace=False, p=w))
    ts_ = t["created_at"].iat[i]
    if g == "Integrations" and LAUNCH <= ts_ < LAUNCH + pd.Timedelta(weeks=10) and rng.random() < 0.6:
        tg = ["api_v5"] + [x for x in tg if x != "api_v5"]
        if rng.random() < 0.45 and "webhook_errors" not in tg:
            tg.append("webhook_errors")
    if g == "Technical Support" and LAUNCH <= ts_ < LAUNCH + pd.Timedelta(weeks=8) and rng.random() < 0.3:
        tg = ["api_v5"] + tg
    if g == "Billing & Accounts" and PRICING[0] <= ts_ < PRICING[1] and rng.random() < 0.45:
        tg = ["pricing_change"] + tg
    tags.append(" ".join(dict.fromkeys(tg)))
    subjects.append(rng.choice(SUBJECT[tg[0]]))
t["tags"] = tags
t["subject"] = subjects


# ---------------------------------------------------------------- business-time helpers
def biz_cum(ts: pd.Series) -> np.ndarray:
    """Cumulative business minutes since an epoch (Mon–Fri 08:00–18:00)."""
    ts = pd.to_datetime(ts)
    d = ts.dt.normalize().to_numpy().astype("datetime64[D]")
    days = np.busday_count(np.datetime64("2024-01-01"), d)
    mod = (ts.dt.hour * 60 + ts.dt.minute + ts.dt.second / 60).to_numpy()
    part = np.where(np.is_busday(d), np.clip(mod - BIZ_OPEN, 0, BIZ_CLOSE - BIZ_OPEN), 0)
    return days * (BIZ_CLOSE - BIZ_OPEN) + part


def add_biz(start: pd.Timestamp, minutes: float) -> pd.Timestamp:
    """Advance `start` by `minutes` of business time."""
    cur = start
    while True:
        day0 = cur.normalize()
        if cur.weekday() >= 5 or cur >= day0 + pd.Timedelta(minutes=BIZ_CLOSE):
            cur = day0 + pd.Timedelta(days=1, minutes=BIZ_OPEN)
            continue
        if cur < day0 + pd.Timedelta(minutes=BIZ_OPEN):
            cur = day0 + pd.Timedelta(minutes=BIZ_OPEN)
        avail = (day0 + pd.Timedelta(minutes=BIZ_CLOSE) - cur).total_seconds() / 60
        if minutes <= avail:
            return cur + pd.Timedelta(minutes=minutes)
        minutes -= avail
        cur = day0 + pd.Timedelta(minutes=BIZ_CLOSE)


# ---------------------------------------------------------------- first reply
ch = t["via.channel"].to_numpy()
pri_f = t["priority"].map({"urgent": 0.2, "high": 0.5, "normal": 1.0, "low": 1.6}).to_numpy()
load_f = np.clip(t["load"].to_numpy(), 0.7, None) ** 2.0
grp_f = gname.map({"Tier 1 Support": 0.9, "Billing & Accounts": 1.1, "Technical Support": 1.0,
                   "Integrations": 1.0, "Enterprise Success": 0.6, "Onboarding": 0.9}).to_numpy()
# async channels: business-minute draw, worked only in business hours
async_draw = rng.lognormal(np.log(140), 0.95, N) * pri_f * load_f * grp_f
# a few email/web tickets fall through the cracks; Integrations' inbox is still triaging post-launch
async_draw *= np.where(rng.random(N) < 0.03, 6, 1)
recent_int = (gname == "Integrations").to_numpy() & (t["created_at"] >= TODAY - pd.Timedelta(days=12)).to_numpy()
async_draw *= np.where(recent_int, 4, 1)
live_med = np.select([ch == "chat", ch == "voice"], [2.5, 0.6], 9.0)
live_draw = rng.lognormal(np.log(live_med), 0.8, N) * load_f
reply_at = []
for i in range(N):
    c0 = t["created_at"].iat[i]
    if ch[i] in ("email", "web"):
        reply_at.append(add_biz(c0, async_draw[i]))
    elif ch[i] == "native_messaging" and not (7 <= c0.hour < 22):
        reply_at.append(add_biz(c0, live_draw[i]))
    else:
        reply_at.append(c0 + pd.Timedelta(minutes=float(live_draw[i])))
t["reply_at"] = pd.to_datetime(reply_at)

# ---------------------------------------------------------------- reopens & full resolution
REOPEN_LAM = {"api_v5": 0.55, "webhook_errors": 0.45, "sso_login": 0.38, "payment_failed": 0.16,
              "salesforce_sync": 0.14, "outage": 0.12}
lam_re = np.array([max([REOPEN_LAM.get(x, 0.06) for x in s.split()]) for s in t["tags"]])
t["reopens"] = rng.poisson(lam_re)

res_med = t["priority"].map({"urgent": 540, "high": 1300, "normal": 2700, "low": 4000}).to_numpy()  # business min
res_ch = pd.Series(ch).map({"chat": 0.5, "voice": 0.6, "native_messaging": 0.7, "email": 1.0, "web": 1.1}).to_numpy()
res_draw = rng.lognormal(np.log(res_med * res_ch), 0.95, N) * load_f ** 0.8 * grp_f
res_draw += t["reopens"].to_numpy() * rng.lognormal(np.log(900), 0.6, N)
first_contact = np.isin(ch, ["chat", "voice", "native_messaging"]) & (rng.random(N) < 0.5) & (t["reopens"] == 0)
solved_at = []
for i in range(N):
    if first_contact[i]:
        solved_at.append(t["reply_at"].iat[i] + pd.Timedelta(minutes=float(rng.lognormal(np.log(14), 0.6))))
    else:
        solved_at.append(max(add_biz(t["created_at"].iat[i], res_draw[i]),
                             t["reply_at"].iat[i] + pd.Timedelta(minutes=5)))
t["solved_at"] = pd.to_datetime(solved_at)
# a small tail of long-running tickets that stay on hold
stuck = rng.random(N) < 0.03
t.loc[stuck, "solved_at"] = t.loc[stuck, "created_at"] + pd.to_timedelta(rng.integers(15, 120, stuck.sum()), "D")

replied = t["reply_at"] < TODAY
solved = t["solved_at"] < TODAY
t.loc[~solved, "reopens"] = np.minimum(t.loc[~solved, "reopens"], 1)

# ---------------------------------------------------------------- status
status = np.where(t["solved_at"] < TODAY - pd.Timedelta(days=4), "closed", "solved").astype(object)
age_d = (TODAY - t["created_at"]).dt.days.to_numpy()
u = rng.random(N)
open_status = np.where(age_d > 21, np.where(u < 0.45, "hold", np.where(u < 0.8, "pending", "open")),
                       np.where(u < 0.12, "hold", np.where(u < 0.45, "pending", "open")))
status = np.where(solved, status, open_status)
status = np.where(~replied, np.where(rng.random(N) < 0.55, "new", "open"), status)
t["status"] = status
t.loc[t["status"] == "new", "assignee_id"] = np.nan

# ---------------------------------------------------------------- CSAT
bm = lambda a, b: biz_cum(b) - biz_cum(a)  # noqa: E731
full_biz = bm(t["created_at"], t["solved_at"])
FULL_TARGET = t["priority"].map({"urgent": 960, "high": 1800, "normal": 4800, "low": 7200}).to_numpy()
p_good = 0.93 - 0.12 * (full_biz > FULL_TARGET) - 0.10 * (t["reopens"] > 0)
in_pricing = (gname == "Billing & Accounts") & (t["created_at"] >= PRICING[0]) & (t["created_at"] < PRICING[1])
p_good = np.where(in_pricing, p_good - 0.24, p_good)
p_good = np.where(t["tags"].str.contains("pricing_change"), p_good - 0.06, p_good)
offered = solved & (rng.random(N) < 0.72)
answered = offered & (rng.random(N) < 0.36)
score = np.where(answered, np.where(rng.random(N) < p_good, "good", "bad"),
                 np.where(offered, "offered", "unoffered"))
t["satisfaction_rating.score"] = score

# ---------------------------------------------------------------- updated_at
last_touch = np.where(solved, t["solved_at"], t["reply_at"].where(replied, t["created_at"]))
last_touch = pd.to_datetime(last_touch)
closed_at = t["solved_at"] + pd.Timedelta(days=4)
upd = np.where(t["status"] == "closed", closed_at, last_touch)
upd = pd.Series(pd.to_datetime(upd))
gap = pd.to_timedelta(rng.uniform(0, 1, N) * (TODAY - upd).dt.total_seconds().clip(0, None).to_numpy() * 0.5, "s")
upd = upd + pd.Series(gap).where(~solved.to_numpy(), pd.Timedelta(0))
t["updated_at"] = pd.to_datetime(upd).clip(upper=TODAY - pd.Timedelta(minutes=1))

# ---------------------------------------------------------------- output tables
iso = lambda s: pd.to_datetime(s).dt.strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
tickets = pd.DataFrame({
    "id": t["id"],
    "created_at": iso(t["created_at"]),
    "updated_at": iso(t["updated_at"]),
    "subject": t["subject"],
    "status": t["status"],
    "priority": t["priority"],
    "type": t["type"],
    "via.channel": t["via.channel"],
    "group_id": t["group_id"],
    "assignee_id": t["assignee_id"].astype("Int64"),
    "organization_id": t["organization_id"],
    "tags": t["tags"],
    "satisfaction_rating.score": t["satisfaction_rating.score"],
})

cal = lambda a, b: ((pd.to_datetime(b) - pd.to_datetime(a)).dt.total_seconds() / 60).round()  # noqa: E731
reply_cal = cal(t["created_at"], t["reply_at"]).where(replied)
reply_biz = pd.Series(bm(t["created_at"], t["reply_at"])).round().where(replied)
full_cal = cal(t["created_at"], t["solved_at"]).where(solved)
full_bz = pd.Series(full_biz).round().where(solved)
first_res_cal = (full_cal / (1 + t["reopens"] * rng.uniform(0.6, 1.8, N))).round().where(solved)
first_res_biz = (full_bz * first_res_cal / full_cal.replace(0, np.nan)).fillna(0).round().where(solved)
metrics = pd.DataFrame({
    "id": 18000000000 + t["id"] * 7,
    "ticket_id": t["id"],
    "created_at": tickets["created_at"],
    "updated_at": tickets["updated_at"],
    "solved_at": iso(t["solved_at"]).where(solved),
    "reopens": t["reopens"],
    "replies": np.where(replied, 1 + rng.poisson(1.4 + 1.5 * t["reopens"]), 0),
    "reply_time_in_minutes.calendar": reply_cal.astype("Int64"),
    "reply_time_in_minutes.business": reply_biz.astype("Int64"),
    "first_resolution_time_in_minutes.calendar": first_res_cal.astype("Int64"),
    "first_resolution_time_in_minutes.business": first_res_biz.astype("Int64"),
    "full_resolution_time_in_minutes.calendar": full_cal.astype("Int64"),
    "full_resolution_time_in_minutes.business": full_bz.astype("Int64"),
})

# ---------------------------------------------------------------- organizations (fictional names, own RNG so
# the other tables stay byte-identical)
_rng_org = np.random.default_rng(SEED + 1)
_A = ["Bluepeak", "Northgate", "Lumen", "Harbor", "Quartz", "Summit", "Cedar", "Ironwood", "Brightpath", "Ember",
      "Tidewater", "Silverline", "Kestrel", "Maple", "Orbit", "Vantage", "Willow", "Granite", "Skyward", "Pioneer", "Aurora", "Basalt", "Cobalt", "Dune", "Falcon", "Juniper"]
_B = ["Logistics", "Labs", "Foods", "Systems", "Health", "Studios", "Energy", "Capital", "Retail", "Networks",
      "Robotics", "Mobility", "Media", "Analytics", "Supply", "Works", "Software", "Partners", "Outfitters", "Cloud", "Dynamics", "Freight", "Materials", "Security", "Textiles", "Ventures"]
_names, _seen = [], set()
for _i in range(len(org_ids)):
    while True:
        _n = f"{_rng_org.choice(_A)} {_rng_org.choice(_B)}"
        if _n not in _seen:
            _seen.add(_n)
            break
    _names.append(_n)
ORGS = pd.DataFrame({"id": org_ids, "name": _names,
                     "created_at": iso(pd.Series(START - pd.to_timedelta(_rng_org.integers(30, 900, len(org_ids)), "D")))})

if __name__ == "__main__":
    DATA_DIR.mkdir(exist_ok=True)
    ORGS.to_csv(DATA_DIR / "organizations.csv", index=False)
    GROUPS.to_csv(DATA_DIR / "groups.csv", index=False)
    users.to_csv(DATA_DIR / "users.csv", index=False)
    tickets.to_csv(DATA_DIR / "tickets.csv", index=False)
    metrics.to_csv(DATA_DIR / "ticket_metrics.csv", index=False)
    print(f"groups={len(GROUPS)} agents={len(users)} tickets={len(tickets)} metrics={len(metrics)}")
    print(f"created {tickets.created_at.min()} → {tickets.created_at.max()}")
    print("status:", tickets.status.value_counts().to_dict())
    ym = t["created_at"].dt.to_period("Q")
    print("chat+messaging share by quarter:",
          (t.assign(q=ym).groupby("q")["via.channel"].apply(lambda s: s.isin(["chat", "native_messaging"]).mean())
           .round(2).to_dict()))
    rated = tickets[tickets["satisfaction_rating.score"].isin(["good", "bad"])]
    print(f"CSAT overall {(rated['satisfaction_rating.score'] == 'good').mean():.1%} on {len(rated)} ratings")
    print(f"reopen rate {(metrics.reopens > 0).mean():.1%}")
