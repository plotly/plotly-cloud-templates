"""Generate 100% synthetic Gainsight CS-shaped data into ./data/*.csv.

Column names mirror Gainsight CS objects (Company, Call To Action, scorecard history),
so a Company Read API / CTA list API / bulk export can replace these CSVs without changing app.py.
Re-running with the same SEED reproduces identical files.

Three stories are built in:
  1. Product Usage collapses in the Mid-Market segment from Aug 2026 (a forced migration).
  2. ~20 accounts lose their champion (Sponsor score craters, a "Champion Left" Risk CTA opens).
  3. One Mid-Market CSM carries twice the normal book: Engagement decays and CTAs go overdue.
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 17
N_COMPANIES = 420
TODAY = pd.Timestamp("2026-11-10")
SNAPSHOTS = pd.date_range("2025-12-01", "2026-11-01", freq="MS")  # 12 monthly scorecard snapshots
MEASURES = ["Product Usage", "Support", "NPS", "Engagement", "Sponsor"]

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
rng = np.random.default_rng(SEED)

_GSID_CHARS = np.array(list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"))


def gsids(n: int) -> list[str]:
    """Gainsight-style 36-char GSIDs, e.g. 1P02ABCD...; unique within this run."""
    ids = set()
    while len(ids) < n:
        ids.add("1P0" + "".join(rng.choice(_GSID_CHARS, 33)))
    return sorted(ids, key=lambda _: rng.random())


# ---------------------------------------------------------------- CSMs (Gainsight Users)
FIRST = ["Avery", "Jordan", "Priya", "Marcus", "Elena", "Kenji", "Sofia", "Liam", "Amara", "Diego"]
LAST = ["Brooks", "Okafor", "Lindqvist", "Moreau", "Tanaka", "Novak", "Fischer", "Duarte", "Haddad", "Ibarra"]
csm_names = [f"{f} {l}" for f, l in zip(FIRST, rng.permutation(LAST))]
csm_ids = gsids(len(csm_names))
CSM_SEGMENT = ["Enterprise"] * 3 + ["Mid-Market"] * 4 + ["SMB"] * 3
OVERLOADED = 3  # index of the overloaded Mid-Market CSM

# ---------------------------------------------------------------- Companies
PREFIX = ["North", "Blue", "Silver", "Iron", "Summit", "Harbor", "Cedar", "Bright", "Nova", "Pioneer",
          "Granite", "Lumen", "Atlas", "Crescent", "Vertex", "Evergreen", "Redwood", "Polar", "Quantum",
          "Sterling", "Orchid", "Falcon", "Meridian", "Aurora", "Willow", "Copper"]
SUFFIX = ["wind", "peak", "line", "field", "stone", "bridge", "point", "gate", "works", "wave", "crest"]
NOUN = {
    "Technology": ["Software", "Systems", "Labs", "Networks"],
    "Healthcare": ["Health", "Medical", "Biosciences", "Care"],
    "Financial Services": ["Capital", "Financial", "Partners", "Lending"],
    "Manufacturing": ["Industries", "Components", "Machining", "Fabrication"],
    "Retail": ["Retail", "Outfitters", "Markets", "Brands"],
    "Media": ["Media", "Studios", "Publishing", "Digital"],
}
INDUSTRIES = list(NOUN)
names, inds = set(), []
while len(names) < N_COMPANIES:
    ind = rng.choice(INDUSTRIES)
    n = f"{rng.choice(PREFIX)}{rng.choice(SUFFIX)} {rng.choice(NOUN[ind])}"
    if n not in names:
        names.add(n)
        inds.append(ind)

segment = rng.choice(["Enterprise", "Mid-Market", "SMB"], N_COMPANIES, p=[0.2, 0.42, 0.38])
arr_mu = {"Enterprise": 12.7, "Mid-Market": 11.35, "SMB": 10.0}
arr = np.array([rng.lognormal(arr_mu[s], 0.45) for s in segment])
arr = (np.round(arr / 500) * 500).clip(6_000, 2_400_000).astype(int)
emp_mu = {"Enterprise": 8.6, "Mid-Market": 6.6, "SMB": 4.8}
employees = np.array([int(rng.lognormal(emp_mu[s], 0.5)) for s in segment])

# CSM assignment: within segment; the overloaded CSM gets ~2.3x the weight of peers
csm_idx = np.empty(N_COMPANIES, dtype=int)
for seg in ["Enterprise", "Mid-Market", "SMB"]:
    pool = [i for i, s in enumerate(CSM_SEGMENT) if s == seg]
    w = np.array([2.3 if i == OVERLOADED else 1.0 for i in pool])
    m = segment == seg
    csm_idx[m] = rng.choice(pool, m.sum(), p=w / w.sum())

# Annual contracts: every account renews once in the next 12 months, bunched toward quarter ends
offset = rng.integers(1, 365, N_COMPANIES)
renewal = TODAY + pd.to_timedelta(offset, unit="D")
qe = renewal.to_period("Q").end_time.normalize()
pull = (rng.random(N_COMPANIES) < 0.3) & (qe < TODAY + pd.Timedelta(days=364))
renewal = renewal.where(~pull, qe - pd.to_timedelta(rng.integers(0, 10, N_COMPANIES), unit="D"))
tenure_years = rng.integers(1, 6, N_COMPANIES)
original = renewal - pd.to_timedelta(365 * tenure_years, unit="D")

company_ids = gsids(N_COMPANIES)

# ---------------------------------------------------------------- Scorecard history (monthly, 0–100)
T = len(SNAPSHOTS)
t = np.arange(T)
base = {m: rng.normal(loc, 9, N_COMPANIES).clip(35, 97)
        for m, loc in zip(MEASURES, [74, 72, 68, 70, 73])}
scores = {m: np.repeat(base[m][:, None], T, axis=1) + rng.normal(0, 3.5, (N_COMPANIES, T)) for m in MEASURES}

# Story 1 — Mid-Market usage drop from Aug 2026 (index 8) for ~75% of Mid-Market accounts
aug = list(SNAPSHOTS).index(pd.Timestamp("2026-08-01"))
mm_hit = (segment == "Mid-Market") & (rng.random(N_COMPANIES) < 0.75)
drop = rng.uniform(18, 38, N_COMPANIES)
ramp = np.clip((t - aug + 1) / 4, 0, 1)  # reaches full drop by Nov
scores["Product Usage"][mm_hit] -= drop[mm_hit, None] * ramp[None, :]
scores["Engagement"][mm_hit] -= 0.25 * drop[mm_hit, None] * ramp[None, :]

# Story 2 — champion left for ~20 accounts (skewed to larger ARR), Jun–Oct 2026
champ_pool = np.argsort(-arr + rng.normal(0, arr.std() * 0.8, N_COMPANIES))[:120]
champ = rng.choice(champ_pool, 21, replace=False)
champ_month = rng.integers(list(SNAPSHOTS).index(pd.Timestamp("2026-06-01")), T - 1, len(champ))
for c, mo in zip(champ, champ_month):
    after = t >= mo
    scores["Sponsor"][c, after] = rng.uniform(10, 28) + rng.normal(0, 3, after.sum())
    scores["Engagement"][c, after] -= rng.uniform(8, 16)
    scores["NPS"][c, after] -= rng.uniform(5, 12)

# Story 3 — overloaded CSM: engagement decays over the year, support slips a little
ov = csm_idx == OVERLOADED
scores["Engagement"][ov] -= rng.uniform(15, 30, ov.sum())[:, None] * (t / (T - 1))[None, :]
scores["Support"][ov] -= rng.uniform(3, 10, ov.sum())[:, None] * (t / (T - 1))[None, :]

# Background noise: a handful of support escalations in the last 2 months
esc = rng.choice(N_COMPANIES, 25, replace=False)
scores["Support"][esc, -2:] -= rng.uniform(20, 35, (25, 1))

hist = pd.concat([
    pd.DataFrame({
        "CompanyId": np.repeat(company_ids, T),
        "MeasureName": m,
        "SnapshotDate": np.tile(SNAPSHOTS.strftime("%Y-%m-%d"), N_COMPANIES),
        "Score": np.round(scores[m].clip(1, 100)).astype(int).ravel(),
    }) for m in MEASURES
], ignore_index=True)

WEIGHTS = dict(zip(MEASURES, [0.30, 0.15, 0.15, 0.20, 0.20]))
overall_now = sum(WEIGHTS[m] * scores[m][:, -1].clip(1, 100) for m in MEASURES)

stage = np.where(overall_now < 45, "Will Churn",
                 np.where(overall_now > 80, "Will Expand",
                          rng.choice(["Adopting", "Launched", "Adopting"], N_COMPANIES)))
companies = pd.DataFrame({
    "Gsid": company_ids,
    "Name": list(names),
    "Arr": arr,
    "RenewalDate": renewal.strftime("%Y-%m-%d"),
    "OriginalContractDate": original.strftime("%Y-%m-%d"),
    "Stage": stage,
    "Status": "Active",
    "Csm": [csm_ids[i] for i in csm_idx],
    "CsmName": [csm_names[i] for i in csm_idx],  # Csm__gr.Name lookup
    "Industry": inds,
    "Employees": employees,
    "Segment__gc": segment,
}).sort_values("RenewalDate").reset_index(drop=True)

# ---------------------------------------------------------------- CTAs (Cockpit)
rows = []


def add_cta(ci, type_, reason, name, priority, created, due, status):
    rows.append(dict(CompanyId=company_ids[ci], Name=name, TypeName=type_, ReasonName=reason,
                     PriorityName=priority, StatusName=status, CreatedDate=created.strftime("%Y-%m-%d"),
                     DueDate=due.strftime("%Y-%m-%d"), OwnerName=csm_names[csm_idx[ci]]))


def status_for(ci, due, closed_p=0.55):
    if due < TODAY - pd.Timedelta(days=45) or rng.random() < (closed_p if due < TODAY else 0.05):
        if not (ov[ci] and rng.random() < 0.7):  # overloaded CSM leaves things open
            return rng.choice(["Closed Success", "Closed Lost"], p=[0.8, 0.2])
    return rng.choice(["New", "Work In Progress"], p=[0.45, 0.55])


usage_now = scores["Product Usage"][:, -1]
support_now = scores["Support"][:, -1]
for ci in range(N_COMPANIES):
    # Lifecycle: renewal kickoff CTA 120 days before renewal (if already created)
    kickoff = renewal[ci] - pd.Timedelta(days=120)
    if kickoff <= TODAY:
        add_cta(ci, "Lifecycle", "Renewal", "Renewal kickoff", "Medium", kickoff,
                kickoff + pd.Timedelta(days=30), status_for(ci, kickoff + pd.Timedelta(days=30)))
    # Risk: usage drop
    if usage_now[ci] < 52 and rng.random() < 0.8:
        c = TODAY - pd.Timedelta(days=int(rng.integers(5, 80)))
        due = c + pd.Timedelta(days=int(rng.integers(14, 45)))
        add_cta(ci, "Risk", "Product Usage Drop", "Usage down — run adoption review",
                "High" if usage_now[ci] < 42 else "Medium", c, due, status_for(ci, due, 0.2))
    # Risk: support
    if support_now[ci] < 50 and rng.random() < 0.85:
        c = TODAY - pd.Timedelta(days=int(rng.integers(3, 50)))
        due = c + pd.Timedelta(days=int(rng.integers(7, 30)))
        add_cta(ci, "Risk", "Support Escalation", "Escalated tickets — exec follow-up",
                rng.choice(["High", "Medium"]), c, due, status_for(ci, due, 0.25))
    # Expansion on healthy accounts
    if overall_now[ci] > 76 and rng.random() < 0.5:
        c = TODAY - pd.Timedelta(days=int(rng.integers(5, 120)))
        due = c + pd.Timedelta(days=int(rng.integers(30, 90)))
        add_cta(ci, "Expansion", "Upsell", "Expansion opportunity — additional seats",
                rng.choice(["Medium", "Low"]), c, due, status_for(ci, due))
    # Background historic risk CTAs (mostly closed)
    for _ in range(rng.poisson(0.8)):
        c = pd.Timestamp("2025-12-01") + pd.Timedelta(days=int(rng.integers(0, 300)))
        due = c + pd.Timedelta(days=int(rng.integers(14, 45)))
        add_cta(ci, "Risk", rng.choice(["Budget Cuts", "Competitive Threat", "Product Usage Drop"]),
                rng.choice(["Budget review with sponsor", "Competitor evaluation in progress", "Low logins"]),
                rng.choice(["High", "Medium", "Low"], p=[0.2, 0.5, 0.3]), c, due, status_for(ci, due, 0.9))

for c, mo in zip(champ, champ_month):
    created = SNAPSHOTS[mo] + pd.Timedelta(days=int(rng.integers(3, 20)))
    due = created + pd.Timedelta(days=21)
    add_cta(c, "Risk", "Champion Left", "Champion left — identify new sponsor", "High",
            created, due, rng.choice(["New", "Work In Progress"]))

ctas = pd.DataFrame(rows)
ctas.insert(0, "Gsid", gsids(len(ctas)))
ctas = ctas.sort_values("CreatedDate").reset_index(drop=True)

if __name__ == "__main__":
    DATA_DIR.mkdir(exist_ok=True)
    companies.to_csv(DATA_DIR / "companies.csv", index=False)
    hist.to_csv(DATA_DIR / "scorecard_history.csv", index=False)
    ctas.to_csv(DATA_DIR / "ctas.csv", index=False)

    print(f"companies={len(companies)} scorecard_history={len(hist)} ctas={len(ctas)}")
    print(f"total ARR ${companies.Arr.sum():,.0f} | renewals {companies.RenewalDate.min()} → {companies.RenewalDate.max()}")
    print("accounts per CSM:\n" + companies.CsmName.value_counts().to_string())
    last = hist[hist.SnapshotDate == hist.SnapshotDate.max()].merge(
        companies[["Gsid", "Segment__gc"]], left_on="CompanyId", right_on="Gsid")
    print("current avg score by segment × measure:")
    print(last.pivot_table(index="Segment__gc", columns="MeasureName", values="Score").round(0).to_string())
    print("open CTAs by type/reason:")
    op = ctas[ctas.StatusName.isin(["New", "Work In Progress"])]
    print(op.groupby(["TypeName", "ReasonName"]).size().to_string())
