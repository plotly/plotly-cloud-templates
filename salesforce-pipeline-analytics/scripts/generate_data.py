"""Generate 100% synthetic Salesforce-shaped data into ./data/*.csv.

Column names mirror real Salesforce API field names (Account, User, Opportunity),
so a SOQL query result can replace these CSVs without changing app.py.
Re-running with the same SEED reproduces identical files.
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
N_ACCOUNTS = 450
N_OPPS = 3000
TODAY = pd.Timestamp("2026-11-10")
START = pd.Timestamp("2025-01-01")
END = pd.Timestamp("2027-06-30")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
rng = np.random.default_rng(SEED)

_ID_CHARS = np.array(list("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"))


def sf_ids(prefix: str, n: int) -> list[str]:
    """Salesforce-style 18-char Ids, e.g. 006Hs00001AbCdEfGh."""
    ids = set()
    while len(ids) < n:
        ids.add(prefix + "Hs0000" + "".join(rng.choice(_ID_CHARS, 9)))
    return sorted(ids)


# ---------------------------------------------------------------- Users (reps)
REGIONS = ["North America", "EMEA", "APAC", "LATAM"]
FIRST = ["Avery", "Jordan", "Priya", "Marcus", "Elena", "Kenji", "Sofia", "Liam",
         "Amara", "Diego", "Hannah", "Ravi", "Chloe", "Mateo", "Nadia", "Owen"]
LAST = ["Brooks", "Chen", "Okafor", "Lindqvist", "Patel", "Moreau", "Tanaka", "Silva",
        "Novak", "Reyes", "Fischer", "Kim", "Duarte", "Walsh", "Haddad", "Ibarra"]
rep_region = ["North America"] * 6 + ["EMEA"] * 5 + ["APAC"] * 3 + ["LATAM"] * 2
users = pd.DataFrame({
    "Id": sf_ids("005", 16),
    "Name": [f"{f} {l}" for f, l in zip(FIRST, rng.permutation(LAST))],
    "Region__c": rep_region,
})
users["Quota__c"] = (rng.choice([350, 400, 450, 500, 600], len(users)) * 1000).astype(int)  # quarterly
skill = dict(zip(users["Id"], rng.normal(0, 0.45, len(users))))  # rep win-rate skill (logit shift)

# ---------------------------------------------------------------- Accounts
PREFIX = ["North", "Blue", "Silver", "Iron", "Summit", "Harbor", "Cedar", "Bright", "Nova",
          "Pioneer", "Granite", "Lumen", "Atlas", "Crescent", "Vertex", "Evergreen", "Redwood",
          "Polar", "Quantum", "Sterling", "Orchid", "Falcon", "Meridian", "Aurora"]
SUFFIX = ["wind", "peak", "line", "field", "stone", "bridge", "point", "gate", "works", "wave"]
NOUN = {
    "Technology": ["Software", "Systems", "Labs", "Networks"],
    "Healthcare": ["Health", "Medical", "Biosciences", "Care"],
    "Financial Services": ["Capital", "Financial", "Bank", "Partners"],
    "Manufacturing": ["Industries", "Manufacturing", "Components", "Machining"],
    "Retail": ["Retail", "Outfitters", "Markets", "Brands"],
    "Energy": ["Energy", "Power", "Renewables", "Utilities"],
    "Media": ["Media", "Studios", "Publishing", "Digital"],
    "Logistics": ["Logistics", "Freight", "Shipping", "Transport"],
}
INDUSTRIES = list(NOUN)
COUNTRIES = {
    "North America": ["United States", "United States", "United States", "Canada"],
    "EMEA": ["United Kingdom", "Germany", "France", "Netherlands", "Sweden", "UAE"],
    "APAC": ["Japan", "Australia", "Singapore", "India"],
    "LATAM": ["Brazil", "Mexico", "Chile", "Colombia"],
}
names, inds, regs, ctry = set(), [], [], []
while len(names) < N_ACCOUNTS:
    ind = rng.choice(INDUSTRIES)
    n = f"{rng.choice(PREFIX)}{rng.choice(SUFFIX)} {rng.choice(NOUN[ind])}"
    if n in names:
        continue
    names.add(n)
    inds.append(ind)
    r = rng.choice(REGIONS, p=[0.45, 0.30, 0.15, 0.10])
    regs.append(r)
    ctry.append(rng.choice(COUNTRIES[r]))
accounts = pd.DataFrame({
    "Id": sf_ids("001", N_ACCOUNTS),
    "Name": list(names),
    "Industry": inds,
    "BillingCountry": ctry,
    "Region__c": regs,
})
size = rng.lognormal(6.0, 1.4, N_ACCOUNTS)
accounts["NumberOfEmployees"] = np.clip(size, 15, 250_000).astype(int)
accounts["AnnualRevenue"] = (accounts["NumberOfEmployees"] * rng.uniform(150_000, 400_000, N_ACCOUNTS)).round(-3).astype(int)

# ---------------------------------------------------------------- Opportunities
STAGES_OPEN = ["Prospecting", "Qualification", "Needs Analysis", "Value Proposition",
               "Id. Decision Makers", "Perception Analysis", "Proposal/Price Quote", "Negotiation/Review"]
STAGE_PROB = dict(zip(STAGES_OPEN, [10, 10, 20, 50, 60, 70, 75, 90]))
TYPES = ["New Business", "Existing Customer - Upgrade", "Existing Customer - Renewal"]
SOURCES = ["Web", "Partner Referral", "Trade Show", "Phone Inquiry", "Advertisement", "Employee Referral"]
PRODUCTS = ["Platform License", "Analytics Add-on", "Enterprise Support", "Data Integration",
            "Professional Services", "Seat Expansion"]

# Close dates: uniform over the window + extra mass in the last 3 weeks of each quarter
span = (END - START).days
base = START + pd.to_timedelta(rng.integers(0, span, N_OPPS), unit="D")
qe = base.to_period("Q").end_time.normalize()
pull = rng.random(N_OPPS) < 0.35
close = base.where(~pull, qe - pd.to_timedelta(rng.integers(0, 21, N_OPPS), unit="D"))

acc_idx = rng.integers(0, N_ACCOUNTS, N_OPPS)
acc = accounts.iloc[acc_idx].reset_index(drop=True)
# owner: rep from the account's region
owner = [rng.choice(users.loc[users.Region__c == r, "Id"].to_numpy()) for r in acc["Region__c"]]
otype = rng.choice(TYPES, N_OPPS, p=[0.55, 0.25, 0.20])
size_mult = np.where(otype == "New Business", 1.0, np.where(otype == "Existing Customer - Upgrade", 0.6, 0.8))
amount = rng.lognormal(10.6, 0.85, N_OPPS) * size_mult * (1 + np.log10(acc["NumberOfEmployees"].to_numpy()) / 4)
amount = (np.round(amount / 500) * 500).clip(2_500, 1_500_000).astype(int)

cycle = rng.gamma(3.0, 25, N_OPPS).astype(int) + 14
created = close - pd.to_timedelta(cycle, unit="D")
# Separate generator so the draws above (and the existing CSVs) are unchanged.
rng2 = np.random.default_rng(SEED + 1)
# Open deals can't have been created in the future: cap CreatedDate shortly before "today".
_cap = TODAY - pd.to_timedelta(rng2.integers(1, 120, N_OPPS), unit="D")
created = pd.DatetimeIndex(np.where((close >= TODAY) & (created > _cap), _cap, created))

is_closed = close < TODAY
logit = -1.15 + np.array([skill[o] for o in owner]) + np.where(otype != "New Business", 0.9, 0)
p_win = 1 / (1 + np.exp(-logit))
is_won = is_closed & (rng.random(N_OPPS) < p_win)

stage = np.empty(N_OPPS, dtype=object)
stage[is_won] = "Closed Won"
stage[is_closed & ~is_won] = "Closed Lost"
open_mask = ~is_closed
# open deals closing sooner are further along
days_out = (close[open_mask] - TODAY).days.to_numpy()
progress = np.clip(rng.beta(1.0, 2.6, open_mask.sum()) + 0.25 * (1 - days_out / days_out.max()) - 0.08, 0, 0.999)
stage[open_mask] = np.array(STAGES_OPEN)[(progress * len(STAGES_OPEN)).astype(int)]

prob = np.array([100 if s == "Closed Won" else 0 if s == "Closed Lost" else STAGE_PROB[s] for s in stage])
fc = np.select([stage == "Closed Won", stage == "Closed Lost", prob >= 75, prob >= 50],
               ["Closed", "Omitted", "Commit", "Best Case"], "Pipeline")

opps = pd.DataFrame({
    "Id": sf_ids("006", N_OPPS),
    "Name": [f"{a} - {p}" for a, p in zip(acc["Name"], rng.choice(PRODUCTS, N_OPPS))],
    "AccountId": acc["Id"],
    "OwnerId": owner,
    "StageName": stage,
    "Amount": amount,
    "Probability": prob,
    "CloseDate": close.strftime("%Y-%m-%d"),
    "CreatedDate": created.strftime("%Y-%m-%dT%H:%M:%S.000+0000"),
    "Type": otype,
    "LeadSource": rng.choice(SOURCES, N_OPPS, p=[0.30, 0.22, 0.14, 0.12, 0.10, 0.12]),
    "ForecastCategoryName": fc,
    "IsClosed": is_closed,
    "IsWon": is_won,
}).sort_values("CloseDate").reset_index(drop=True)


# ---------------------------------------------------------------- OpportunityHistory
# One row per stage / amount / close-date change, like the OpportunityHistory object.
FC_BY_PROB = lambda p: "Commit" if p >= 75 else "Best Case" if p >= 50 else "Pipeline"  # noqa: E731
hist_rows = []
for r in opps.itertuples(index=False):
    k_final = r.StageName
    if k_final == "Closed Won":
        depth = len(STAGES_OPEN) - 1
    elif k_final == "Closed Lost":
        depth = int(rng2.integers(0, len(STAGES_OPEN)))
    else:
        depth = STAGES_OPEN.index(k_final)
    path = [STAGES_OPEN[0]] + [s for s in STAGES_OPEN[1:depth] if rng2.random() > 0.12]
    if depth > 0:
        path.append(STAGES_OPEN[depth])
    if r.IsClosed:
        path.append(k_final)
    n = len(path)
    t0 = pd.Timestamp(r.CreatedDate[:10])
    t_end = pd.Timestamp(r.CloseDate) if r.IsClosed else TODAY
    span_d = max((t_end - t0).days, 1)
    fr = np.sort(rng2.random(n - 1)) if n > 1 else np.array([])
    times = [t0] + [t0 + pd.Timedelta(days=float(f) * span_d * 0.98) for f in fr]
    if r.IsClosed and n > 1:
        times[-1] = t_end
    # amounts: walk backwards from the final amount
    amts = [r.Amount] * n
    for i in range(n - 2, -1, -1):
        amts[i] = amts[i + 1] if rng2.random() < 0.82 else int(np.clip(np.round(amts[i + 1] / rng2.uniform(0.8, 1.25) / 500) * 500, 2500, None))
    # close date pushes
    cds = [pd.Timestamp(r.CloseDate)] * n
    if n > 1 and rng2.random() < 0.32:
        s_at = int(rng2.integers(1, n))
        push = pd.Timedelta(days=int(rng2.integers(14, 76)))
        for i in range(s_at):
            cds[i] = cds[i] - push
        if s_at > 1 and rng2.random() < 0.3:
            for i in range(s_at // 2 + 1):
                cds[i] = cds[i] - pd.Timedelta(days=int(rng2.integers(10, 40)))
    for i in range(n):
        st = path[i]
        pr = 100 if st == "Closed Won" else 0 if st == "Closed Lost" else STAGE_PROB[st]
        hist_rows.append((r.Id, st, amts[i], cds[i], times[i], pr,
                          "Closed" if st == "Closed Won" else "Omitted" if st == "Closed Lost" else FC_BY_PROB(pr)))
history = pd.DataFrame(hist_rows, columns=["OpportunityId", "StageName", "Amount", "CloseDate",
                                           "CreatedDate", "Probability", "ForecastCategory"])
history.insert(0, "Id", sf_ids("008", len(history)))
history["CloseDate"] = history["CloseDate"].dt.strftime("%Y-%m-%d")
history["CreatedDate"] = history["CreatedDate"].dt.strftime("%Y-%m-%dT%H:%M:%S.000+0000")

if __name__ == "__main__":
    DATA_DIR.mkdir(exist_ok=True)
    history.to_csv(DATA_DIR / "opportunity_history.csv", index=False)
    users.to_csv(DATA_DIR / "users.csv", index=False)
    accounts.to_csv(DATA_DIR / "accounts.csv", index=False)
    opps.to_csv(DATA_DIR / "opportunities.csv", index=False)
    closed = opps[opps.IsClosed]
    print(f"users={len(users)} accounts={len(accounts)} opportunities={len(opps)}")
    print(f"close dates {opps.CloseDate.min()} → {opps.CloseDate.max()}")
    print(f"win rate {closed.IsWon.mean():.1%} | open pipeline ${opps.loc[~opps.IsClosed, 'Amount'].sum():,.0f}")
    print(opps.StageName.value_counts().to_string())
    print(f"opportunity_history rows={len(history)} ({len(history) / len(opps):.1f} per opp)")
    print(f"open opps created in future: {(pd.to_datetime(opps.CreatedDate.str[:10]) > TODAY).sum()}")
