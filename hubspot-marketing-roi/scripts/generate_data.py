"""Generate 100% synthetic HubSpot Marketing Hub-shaped data into ./data/*.csv.

Column names mirror real HubSpot API names:
  campaigns.csv  – Campaigns API properties (hs_name, hs_start_date, hs_end_date, hs_campaign_status,
                   hs_budget_items_sum_amount, hs_spend_items_sum_amount) + a custom `campaign_type` label
  contacts.csv   – CRM contact properties (createdate, hs_analytics_source, hs_analytics_source_data_1,
                   lifecyclestage, hs_lifecyclestage_*_date, hs_analytics_first_touch_converting_campaign)
  deals.csv      – CRM deal properties (dealname, amount, dealstage, pipeline, createdate, closedate,
                   hs_analytics_source) + the associated contact id
  emails.csv     – Marketing email (id, name, subject, campaign, publishDate) + statistics counters
                   (sent, delivered, open, click, bounce, unsubscribed, spamreport)

Built-in stories:
  * Paid social drives contact volume but very little pipeline.
  * The "Data Leaders Webinar Series" massively over-performs (incl. vs. the other webinar program).
  * The "Promotions – All Subscribers" list was mailed more and more often in 2026 → rising
    unsubscribes, falling clicks (fatigue).
  * Organic search contacts grow steadily month over month.
Re-running with the same SEED reproduces identical files.
"""

import uuid
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 69
TODAY = pd.Timestamp("2026-11-10")
START = pd.Timestamp("2025-01-01")
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
rng = np.random.default_rng(SEED)
SCALE_CAMPAIGN, SCALE_INBOUND = 0.34, 0.33  # keeps contacts.csv around 5k rows


def guid() -> str:
    return str(uuid.UUID(int=int(rng.integers(0, 2**63)) << 64 | int(rng.integers(0, 2**63)), version=4))


# ---------------------------------------------------------------- Campaigns
# name, type, hs_analytics_source, source_data_1 choices, start, end, budget, contacts,
# p(MQL), p(SQL|MQL), p(deal|SQL), p(win), median deal size
CAMPAIGNS = [
    ("Data Leaders Webinar Series", "Webinar", "OFFLINE", ["INTEGRATION"], "2025-02-01", "2026-12-15", 42_000, 430, .58, .58, .62, .40, 46_000),
    ("Product Demo Webinars", "Webinar", "OFFLINE", ["INTEGRATION"], "2025-03-01", "2026-12-15", 30_000, 360, .30, .38, .48, .27, 24_000),
    ("LinkedIn Lead Gen – H1 2025", "Paid social", "PAID_SOCIAL", ["LinkedIn"], "2025-01-15", "2025-06-30", 95_000, 980, .12, .30, .40, .18, 17_000),
    ("Meta Retargeting Always-On", "Paid social", "PAID_SOCIAL", ["Facebook", "Instagram"], "2025-04-01", "2026-12-31", 88_000, 1050, .11, .28, .38, .16, 14_000),
    ("LinkedIn Thought Leadership 2026", "Paid social", "PAID_SOCIAL", ["LinkedIn"], "2026-01-10", "2026-12-31", 82_000, 820, .12, .30, .40, .18, 19_000),
    ("Google Ads – Brand", "Paid search", "PAID_SEARCH", ["google"], "2025-01-01", "2026-12-31", 36_000, 520, .34, .42, .52, .30, 29_000),
    ("Google Ads – Competitor Terms", "Paid search", "PAID_SEARCH", ["google", "bing"], "2025-05-01", "2026-12-31", 58_000, 610, .18, .32, .42, .22, 24_000),
    ("Analytics Guides Hub (SEO)", "Content", "ORGANIC_SEARCH", ["google", "bing"], "2025-01-01", "2026-12-31", 16_000, 700, .24, .40, .50, .27, 26_000),
    ("State of Analytics Report 2025", "Content", "ORGANIC_SEARCH", ["google"], "2025-03-10", "2025-09-30", 21_000, 380, .27, .36, .46, .25, 27_000),
    ("State of Analytics Report 2026", "Content", "ORGANIC_SEARCH", ["google"], "2026-03-09", "2026-10-31", 23_000, 340, .28, .37, .46, .26, 28_000),
    ("Customer Summit 2025", "Event", "OFFLINE", ["IMPORT"], "2025-08-15", "2025-10-15", 125_000, 520, .40, .45, .52, .33, 41_000),
    ("Data Expo 2026 Booth", "Event", "OFFLINE", ["IMPORT"], "2026-04-01", "2026-05-31", 64_000, 410, .22, .30, .40, .22, 30_000),
    ("Spring Product Launch 2025", "Product launch", "EMAIL_MARKETING", ["Spring Product Launch 2025"], "2025-04-07", "2025-06-30", 24_000, 300, .30, .35, .45, .26, 25_000),
    ("Fall Product Launch 2026", "Product launch", "EMAIL_MARKETING", ["Fall Product Launch 2026"], "2026-09-08", "2026-12-15", 26_000, 230, .28, .34, .44, .25, 26_000),
    ("Free Trial Nurture", "Email", "EMAIL_MARKETING", ["Free Trial Nurture"], "2025-01-01", "2026-12-31", 7_000, 420, .36, .34, .44, .28, 20_000),
    ("Monthly Newsletter", "Email", "EMAIL_MARKETING", ["Monthly Newsletter"], "2025-01-01", "2026-12-31", 4_500, 260, .20, .30, .40, .24, 21_000),
    ("Partner Co-marketing", "Partner", "REFERRALS", ["partnerhub.example.com", "dataweekly.example.org"], "2025-06-01", "2026-12-31", 15_000, 240, .38, .45, .52, .32, 33_000),
]
camp_rows = []
for name, ctype, src, _, s, e, budget, *_ in CAMPAIGNS:
    s, e = pd.Timestamp(s), pd.Timestamp(e)
    elapsed = np.clip((min(TODAY, e) - s).days / max((e - s).days, 1), 0, 1)
    spend = budget * elapsed * rng.uniform(0.88, 1.04)
    camp_rows.append({
        "hs_object_id": guid(), "hs_name": name, "campaign_type": ctype, "primary_source": src,
        "hs_start_date": s.date().isoformat(), "hs_end_date": e.date().isoformat(),
        "hs_campaign_status": "completed" if e < TODAY else "in_progress",
        "hs_budget_items_sum_amount": int(round(budget, -2)),
        "hs_spend_items_sum_amount": int(round(spend, -2)),
        "hs_currency_code": "USD",
    })
campaigns = pd.DataFrame(camp_rows)
CAMP_ID = dict(zip(campaigns["hs_name"], campaigns["hs_object_id"]))

# ---------------------------------------------------------------- Contacts
rows = []  # (createdate, source, source_data_1, campaign_id, quality tuple)


def add_contacts(dates, src, sd1_choices, camp_id, q):
    for d in dates:
        rows.append((d, src, rng.choice(sd1_choices), camp_id, q))


for name, _, src, sd1, s, e, _, n, *q in CAMPAIGNS:
    s, e = pd.Timestamp(s), min(pd.Timestamp(e), TODAY - pd.Timedelta(days=1))
    n = int(n * SCALE_CAMPAIGN)
    days = (e - s).days
    if name.endswith("Webinar Series") or "Webinars" in name:
        # contacts arrive in bursts around monthly webinar dates
        sessions = pd.date_range(s, e, freq="MS") + pd.Timedelta(days=14)
        sess = rng.choice(sessions, n)
        dates = pd.DatetimeIndex(sess) - pd.to_timedelta(rng.integers(0, 18, n), unit="D")
        dates = dates.where(dates < e, e)
    elif "SEO" in name:
        # steadily growing inbound
        u = rng.random(n) ** (1 / 1.8)
        dates = s + pd.to_timedelta((u * days).astype(int), unit="D")
    else:
        dates = s + pd.to_timedelta(rng.integers(0, max(days, 1), n), unit="D")
    add_contacts(dates, src, sd1, CAMP_ID[name], tuple(q))

# Non-campaign inbound: organic search grows steadily; the rest is flat-ish.
BASE = {  # source: (sd1 choices, start/month, growth/month, quality)
    "ORGANIC_SEARCH": (["google", "bing", "duckduckgo"], 95, 7.5, (.25, .40, .50, .27, 26_000)),
    "DIRECT_TRAFFIC": (["/pricing", "/", "/demo"], 70, 0.5, (.22, .42, .50, .28, 27_000)),
    "SOCIAL_MEDIA": (["LinkedIn", "Twitter", "YouTube"], 40, 0.3, (.12, .30, .40, .22, 18_000)),
    "REFERRALS": (["g2.example.com", "analyticsforum.example.net"], 28, 0.2, (.30, .42, .50, .28, 28_000)),
}
months = pd.date_range(START, TODAY, freq="MS")
for i, m in enumerate(months):
    month_days = min((m + pd.offsets.MonthEnd(0) - m).days + 1, (TODAY - m).days)
    season = 1 - 0.12 * (m.month in (7, 8, 12))
    for src, (sd1, base, growth, q) in BASE.items():
        lam = (base + growth * i) * season * month_days / 30 * SCALE_INBOUND
        n = rng.poisson(lam)
        dates = m + pd.to_timedelta(rng.integers(0, month_days, n), unit="D")
        add_contacts(dates, src, sd1, "", q)

c = pd.DataFrame(rows, columns=["createdate", "hs_analytics_source", "hs_analytics_source_data_1",
                                "hs_analytics_first_touch_converting_campaign", "q"])
c = c.sort_values("createdate").reset_index(drop=True)
N = len(c)
c["createdate"] = pd.to_datetime(c["createdate"]).dt.normalize() + pd.to_timedelta(rng.integers(7 * 3600, 20 * 3600, N), unit="s")
q = np.array(c["q"].tolist())
p_mql, p_sql, p_deal, p_win, deal_med = q.T

mql_at = c["createdate"] + pd.to_timedelta(rng.gamma(2, 8, N), unit="D")
sql_at = mql_at + pd.to_timedelta(rng.gamma(2, 11, N), unit="D")
deal_at = sql_at + pd.to_timedelta(rng.gamma(1.5, 4, N), unit="D")
is_mql = (rng.random(N) < p_mql) & (mql_at < TODAY)
is_sql = is_mql & (rng.random(N) < p_sql) & (sql_at < TODAY)
has_deal = is_sql & (rng.random(N) < p_deal) & (deal_at < TODAY)

c["hs_object_id"] = np.arange(10_501, 10_501 + N) * 7 + rng.integers(0, 7, N)
c["hs_lifecyclestage_marketingqualifiedlead_date"] = mql_at.where(is_mql)
c["hs_lifecyclestage_salesqualifiedlead_date"] = sql_at.where(is_sql)

# ---------------------------------------------------------------- Deals
d_idx = np.flatnonzero(has_deal)
nd = len(d_idx)
created = deal_at.iloc[d_idx].dt.normalize().reset_index(drop=True)
cycle = rng.gamma(3, 22, nd).astype(int) + 14
close = created + pd.to_timedelta(cycle, unit="D")
closed = close < TODAY
won = closed & (rng.random(nd) < p_win[d_idx])
amount = (np.round(rng.lognormal(np.log(deal_med[d_idx]), 0.55) / 250) * 250).clip(3_000, 400_000)
OPEN_STAGES = ["appointmentscheduled", "qualifiedtobuy", "presentationscheduled", "decisionmakerboughtin", "contractsent"]
progress = np.clip(rng.beta(1.6, 1.8, nd) + 0.4 * (1 - np.clip((close - TODAY).dt.days.to_numpy() / 120, 0, 1)) - 0.2, 0, 0.999)
stage = np.where(won, "closedwon", np.where(closed, "closedlost",
                 np.array(OPEN_STAGES)[(progress * len(OPEN_STAGES)).astype(int)]))
PREFIX = ["North", "Blue", "Silver", "Iron", "Summit", "Harbor", "Cedar", "Bright", "Nova", "Granite",
          "Lumen", "Atlas", "Vertex", "Evergreen", "Polar", "Quantum", "Orchid", "Falcon", "Meridian", "Aurora"]
SUFFIX = ["wind", "peak", "line", "field", "stone", "bridge", "point", "gate", "works", "wave"]
NOUN = ["Logistics", "Health", "Capital", "Retail", "Energy", "Labs", "Foods", "Media", "Systems", "Insurance"]
PRODUCT = ["Analytics Platform", "Team Plan", "Enterprise Plan", "Data Connectors", "Onboarding Package"]
deals = pd.DataFrame({
    "hs_object_id": np.arange(nd) * 13 + 880_001,
    "dealname": [f"{rng.choice(PREFIX)}{rng.choice(SUFFIX)} {rng.choice(NOUN)} – {rng.choice(PRODUCT)}" for _ in range(nd)],
    "amount": amount.astype(int),
    "dealstage": stage,
    "pipeline": "default",
    "createdate": created.dt.strftime("%Y-%m-%dT09:00:00Z"),
    "closedate": close.dt.strftime("%Y-%m-%dT17:00:00Z"),
    "hs_analytics_source": c["hs_analytics_source"].to_numpy()[d_idx],
    "hs_analytics_source_data_1": c["hs_analytics_source_data_1"].to_numpy()[d_idx],
    "associated_contact_id": c["hs_object_id"].to_numpy()[d_idx],
})

# lifecycle stage (current value)
life = np.select([is_sql, is_mql], ["salesqualifiedlead", "marketingqualifiedlead"], "lead").astype(object)
sub = (~is_mql) & (rng.random(N) < 0.35)
life[sub] = "subscriber"
life[d_idx] = np.where(won, "customer", np.where(closed, "other", "opportunity"))
c["lifecyclestage"] = life
contacts = c[["hs_object_id", "createdate", "hs_analytics_source", "hs_analytics_source_data_1", "lifecyclestage",
              "hs_lifecyclestage_marketingqualifiedlead_date", "hs_lifecyclestage_salesqualifiedlead_date",
              "hs_analytics_first_touch_converting_campaign"]].copy()
for col in ["createdate", "hs_lifecyclestage_marketingqualifiedlead_date", "hs_lifecyclestage_salesqualifiedlead_date"]:
    contacts[col] = contacts[col].dt.strftime("%Y-%m-%dT%H:%M:%SZ")

# ---------------------------------------------------------------- Marketing emails + statistics
# list: (campaign, sends schedule fn(week_start) -> n sends that week, list size, open, click, unsub)
weeks = pd.date_range(START, TODAY, freq="W-MON")


def promo_freq(w):
    return 1 if w < pd.Timestamp("2026-01-01") else 2 if w < pd.Timestamp("2026-07-01") else 3


LISTS = {
    "Monthly Newsletter": dict(freq=lambda w: int(w.day <= 7), size=9_000, grow=60, open=.34, click=.042, unsub=.0018),
    "Product Updates": dict(freq=lambda w: int(w.isocalendar().week % 2 == 0), size=6_500, grow=45, open=.38, click=.051, unsub=.0012),
    "Webinar Invitations": dict(freq=lambda w: int(w.isocalendar().week % 4 in (0, 2)), size=5_200, grow=70, open=.41, click=.078, unsub=.0010),
    "Trial Nurture": dict(freq=lambda w: 1, size=1_400, grow=10, open=.47, click=.093, unsub=.0022),
    "Promotions – All Subscribers": dict(freq=promo_freq, size=15_500, grow=40, open=.27, click=.031, unsub=.0024),
}
SUBJECTS = {
    "Monthly Newsletter": ["The Analytics Digest – {m}", "{m}: what's new in data teams"],
    "Product Updates": ["New in the platform: {f}", "Release notes: {f}"],
    "Webinar Invitations": ["Live session: {t}", "Save your seat – {t}"],
    "Trial Nurture": ["Day {d}: get more from your trial", "Tip #{d}: connect your first data source"],
    "Promotions – All Subscribers": ["Last chance: {p}% off annual plans", "Flash offer – {p}% off this week",
                                     "Don't miss {p}% off", "Upgrade today and save {p}%"],
}
FEATS = ["scheduled exports", "row-level security", "AI summaries", "new connectors", "dashboard themes"]
TOPICS = ["Modern data stacks", "Forecasting 101", "Metrics layers", "Self-serve BI", "Data quality"]
email_rows, eid = [], 160_000_000_000
promo_size = LISTS["Promotions – All Subscribers"]["size"]
for i, w in enumerate(weeks):
    for lst, cfg in LISTS.items():
        n_send = cfg["freq"](w)
        for k in range(n_send):
            pub = w + pd.Timedelta(days=int(1 + k * 2 if n_send > 1 else rng.integers(1, 4)), hours=int(rng.integers(8, 16)))
            if pub >= TODAY:
                continue
            eid += int(rng.integers(1_000, 90_000))
            if lst.startswith("Promotions"):
                f = promo_freq(w)
                months_in = max((w - pd.Timestamp("2026-01-01")).days / 30, 0)
                size = promo_size
                click_r = cfg["click"] / (1 + 0.55 * (f - 1)) * (1 - 0.025 * months_in)
                open_r = cfg["open"] / (1 + 0.25 * (f - 1))
                unsub_r = cfg["unsub"] * (1 + 1.25 * (f - 1)) * (1 + 0.06 * months_in)
            else:
                size = cfg["size"] + cfg["grow"] * i
                click_r, open_r, unsub_r = cfg["click"], cfg["open"], cfg["unsub"]
                if lst == "Webinar Invitations":
                    click_r *= 1 + 0.15 * np.sin(i / 6)
            sent = int(size * rng.uniform(0.95, 1.03))
            bounce = rng.binomial(sent, rng.uniform(0.004, 0.011))
            delivered = sent - bounce
            opened = rng.binomial(delivered, np.clip(open_r * rng.normal(1, 0.06), 0.05, 0.9))
            click = rng.binomial(delivered, np.clip(click_r * rng.normal(1, 0.10), 0.002, 0.3))
            unsub = rng.binomial(delivered, np.clip(unsub_r * rng.normal(1, 0.12), 0.0002, 0.05))
            spam = rng.binomial(delivered, 0.00008 * (3 if lst.startswith("Promotions") and w.year == 2026 else 1))
            if lst.startswith("Promotions"):
                promo_size = max(promo_size - unsub - bounce // 2 + int(rng.integers(5, 25)), 8_000)
            camp = {"Monthly Newsletter": "Monthly Newsletter", "Trial Nurture": "Free Trial Nurture",
                    "Webinar Invitations": "Data Leaders Webinar Series" if i % 2 else "Product Demo Webinars",
                    "Product Updates": "Spring Product Launch 2025" if w.year == 2025 else "Fall Product Launch 2026",
                    "Promotions – All Subscribers": ""}[lst]
            subj = rng.choice(SUBJECTS[lst]).format(m=w.strftime("%B %Y"), f=rng.choice(FEATS), t=rng.choice(TOPICS),
                                                     d=int(rng.integers(2, 14)), p=int(rng.choice([15, 20, 25, 30])))
            email_rows.append({
                "id": eid, "name": f"{lst} – {pub:%Y-%m-%d}", "subject": subj,
                "campaign": CAMP_ID.get(camp, ""), "publishDate": pub.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "contact_list": lst, "sent": sent, "delivered": delivered, "open": opened, "click": click,
                "bounce": bounce, "unsubscribed": unsub, "spamreport": spam,
            })
emails = pd.DataFrame(email_rows)

if __name__ == "__main__":
    DATA_DIR.mkdir(exist_ok=True)
    campaigns.to_csv(DATA_DIR / "campaigns.csv", index=False)
    contacts.to_csv(DATA_DIR / "contacts.csv", index=False)
    deals.to_csv(DATA_DIR / "deals.csv", index=False)
    emails.to_csv(DATA_DIR / "emails.csv", index=False)
    print(f"campaigns={len(campaigns)} contacts={len(contacts):,} deals={len(deals):,} emails={len(emails):,}")
    print(f"contacts {contacts.createdate.min()} → {contacts.createdate.max()}")
    m = contacts.merge(campaigns[["hs_object_id", "hs_name"]], how="left",
                       left_on="hs_analytics_first_touch_converting_campaign", right_on="hs_object_id")
    pipe = deals.merge(m[["hs_object_id_x", "hs_name"]], left_on="associated_contact_id", right_on="hs_object_id_x")
    pipe = pipe.groupby("hs_name")["amount"].sum()  # pipeline created (all deals)
    roi = (pipe / campaigns.set_index("hs_name")["hs_spend_items_sum_amount"]).sort_values(ascending=False)
    print("pipeline per $1 spend (top / bottom):")
    print(roi.round(1).to_string())
    print(contacts.hs_analytics_source.value_counts().to_string())
    e = emails.assign(q=pd.to_datetime(emails.publishDate.str[:10]).dt.to_period("Q")).groupby(["contact_list", "q"])[["delivered", "click", "unsubscribed"]].sum()
    e = e.loc["Promotions – All Subscribers"]
    print("Promotions list by quarter: click rate / unsub rate")
    print((e[["click", "unsubscribed"]].div(e["delivered"], axis=0) * 100).round(2).to_string())
