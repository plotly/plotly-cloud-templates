"""Generate 100% synthetic SAP S/4HANA-shaped data into ./data/*.csv.

Column names mirror real S/4HANA API / CDS field names:
  ar_items.csv      Operational Journal Entry Items (I_OperationalAcctgDocItem / API_OPLACCTGDOCITEMCUBE_SRV),
                    customer line items only (FinancialAccountType = "D")
  customers.csv     Business partner / customer (API_BUSINESS_PARTNER → A_Customer)
  sales_orders.csv  Sales order headers (API_SALES_ORDER_SRV → A_SalesOrder)
  plant_stock.csv   Stock per Material/Plant/StorageLocation (API_MATERIAL_STOCK_SRV → A_MatlStkInAcctMod),
                    enriched with StandardPrice (A_ProductValuation) and the latest MATDOC PostingDate
Re-running with the same SEED reproduces identical files.

Built-in stories:
  1. Company code 1710 (US): customers pay later and later through 2026 → DSO balloons.
  2. Customer 11100007 in company code 1110 (UK) stopped paying in spring 2026 → large >90-day items.
  3. Plant 1720 (US) holds most of the slow-moving stock (no goods movement for 180+ days).
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 26
TODAY = pd.Timestamp("2026-11-10")
START = pd.Timestamp("2025-01-01")
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
rng = np.random.default_rng(SEED)

# ---------------------------------------------------------------- org structure
COMPANY_CODES = {  # code: (currency, monthly revenue in CC currency, customers)
    "1010": ("EUR", 9.0e6, 40),
    "1110": ("GBP", 3.2e6, 24),
    "1710": ("USD", 8.5e6, 40),
    "1810": ("CAD", 3.0e6, 20),
}
COUNTRY = {"1010": "DE", "1110": "GB", "1710": "US", "1810": "CA"}
PLANTS = {"1010": "1010", "1020": "1010", "1110": "1110", "1710": "1710", "1720": "1710", "1810": "1810"}
STORY_CUSTOMER = "11100007"

# ---------------------------------------------------------------- customers
PRE = ["North", "Iron", "Blue", "Granite", "Harbor", "Summit", "Cedar", "Atlas", "Vertex", "Polar", "Falcon",
       "Meridian", "Crescent", "Sterling", "Redwood", "Lumen", "Pioneer", "Orchid", "Nova", "Evergreen"]
MID = ["bridge", "field", "stone", "gate", "works", "line", "point", "wave", "peak", "brook"]
NOUN = ["Components", "Industrial", "Engineering", "Fluid Systems", "Process Tech", "Utilities", "Machinery",
        "Facilities", "Water Services", "Energy"]
SUFFIX = {"1010": "GmbH", "1110": "Ltd", "1710": "Inc.", "1810": "Corp."}

rows, used = [], set()
for cc, (_, _, n) in COMPANY_CODES.items():
    for i in range(1, n + 1):
        while True:
            name = f"{rng.choice(PRE)}{rng.choice(MID)} {rng.choice(NOUN)} {SUFFIX[cc]}"
            if name not in used:
                used.add(name)
                break
        rows.append({"Customer": f"{cc[:2]}{cc[2:]}{i:04d}", "CustomerName": name,
                     "Country": COUNTRY[cc], "CompanyCode": cc})
customers = pd.DataFrame(rows)
customers.loc[customers.Customer == STORY_CUSTOMER, "CustomerName"] = "Ironbridge Fluid Systems Ltd"
# customer size (Pareto) drives invoice share; the story customer is a big one
customers["weight"] = rng.pareto(1.3, len(customers)) + 0.3
uk = customers.CompanyCode == "1110"
customers.loc[customers.Customer == STORY_CUSTOMER, "weight"] = customers.loc[uk, "weight"].sum() * 0.06

# ---------------------------------------------------------------- AR items (invoices + clearing)
months = pd.date_range(START, TODAY, freq="MS")
items = []
doc_no = {cc: 90000000 for cc in COMPANY_CODES}
for cc, (cur, rev, _) in COMPANY_CODES.items():
    cust = customers[customers.CompanyCode == cc]
    p = (cust.weight / cust.weight.sum()).to_numpy()
    for m in months:
        season = 1 + 0.10 * np.sin((m.month - 3) / 12 * 2 * np.pi) + (0.12 if m.month in (3, 6, 9, 12) else 0)
        growth = 1 + 0.004 * ((m - START).days / 30)
        n = int(rng.poisson(60 if cc in ("1010", "1710") else 38))
        if m == months[-1]:
            n = int(n * (TODAY.day / 30))
        if n == 0:
            continue
        amt = rng.lognormal(0, 0.8, n)
        amt = amt / amt.sum() * rev * season * growth * rng.normal(1, 0.05)
        last_day = min(m + pd.offsets.MonthEnd(0), TODAY - pd.Timedelta(days=1))
        post = m + pd.to_timedelta(rng.integers(0, (last_day - m).days + 1, n), unit="D")
        who = rng.choice(cust.Customer.to_numpy(), n, p=p)
        # story customer: on credit block since August 2026 → no new invoices, old ones stay open
        blocked = (who == STORY_CUSTOMER) & (post >= pd.Timestamp("2026-08-01"))
        who[blocked] = rng.choice(cust.Customer[cust.Customer != STORY_CUSTOMER].to_numpy(), blocked.sum())
        terms = rng.choice([30, 30, 30, 45, 60], n)
        due = post + pd.to_timedelta(terms, unit="D")
        # lateness vs. due date (days). 1710: drifts later from mid-2025 onward (DSO story)
        t = np.clip(((post - pd.Timestamp("2025-06-01")).days.to_numpy()) / 520, 0, 1)
        base_late = {"1010": 4, "1110": 4, "1710": 3, "1810": 9}[cc]
        drift = 75 * t ** 1.4 if cc == "1710" else 0
        late = rng.gamma(2.0, (base_late + drift) / 2.0) - rng.uniform(0, 6, n)
        late = late + np.where(rng.random(n) < 0.04, rng.uniform(60, 160, n), 0)   # occasional disputes
        clear = due + pd.to_timedelta(np.round(late).astype(int), unit="D")
        clear = clear.where(clear > post, post + pd.Timedelta(days=3))
        never = rng.random(n) < 0.008
        story = (who == STORY_CUSTOMER) & (post >= pd.Timestamp("2026-04-01"))
        open_ = (clear > TODAY) | never | story
        for k in range(n):
            doc_no[cc] += 1
            a = float(amt[k]) * (2.2 if who[k] == STORY_CUSTOMER and story[k] else 1)
            items.append({
                "CompanyCode": cc,
                "FiscalYear": post[k].year,
                "AccountingDocument": str(doc_no[cc]),
                "AccountingDocumentItem": "001",
                "AccountingDocumentType": "DR",
                "FinancialAccountType": "D",
                "Customer": who[k],
                "PostingDate": post[k].strftime("%Y-%m-%d"),
                "DocumentDate": post[k].strftime("%Y-%m-%d"),
                "NetDueDate": due[k].strftime("%Y-%m-%d"),
                "ClearingDate": "" if open_[k] else clear[k].strftime("%Y-%m-%d"),
                "ClearingAccountingDocument": "" if open_[k] else str(14000000 + doc_no[cc] % 10000000),
                "AmountInCompanyCodeCurrency": round(a, 2),
                "CompanyCodeCurrency": cur,
            })
ar = pd.DataFrame(items).sort_values(["CompanyCode", "PostingDate"]).reset_index(drop=True)

# ---------------------------------------------------------------- sales orders (A_SalesOrder)
N_SO = 1400
so_cc = rng.choice(list(COMPANY_CODES), N_SO, p=[0.32, 0.16, 0.36, 0.16])
so_date = TODAY - pd.to_timedelta(rng.integers(0, 150, N_SO), unit="D")
age = (TODAY - so_date).days.to_numpy()
so_amt = np.array([COMPANY_CODES[c][1] for c in so_cc]) / 90 * rng.lognormal(0, 0.9, N_SO)
r = rng.random(N_SO)
# older orders are mostly delivered; 1710 has a pile of delivered-but-unbilled orders
p_full = np.clip(age / 45, 0, 0.97)
deliv = np.where(r < p_full, "C", np.where(r < p_full + (1 - p_full) * 0.35, "B", "A"))
unbilled_p = np.where(so_cc == "1710", 0.22, 0.04) * np.clip(age / 60, 0.3, 1.2)
billed = np.where(deliv == "C", np.where(rng.random(N_SO) < unbilled_p, "A", "C"),
                  np.where(deliv == "B", "B", "A"))
sales_orders = pd.DataFrame({
    "SalesOrder": [str(x) for x in range(5000100, 5000100 + N_SO)],
    "SalesOrderType": "OR",
    "SalesOrganization": so_cc,
    "SoldToParty": [rng.choice(customers.loc[customers.CompanyCode == c, "Customer"].to_numpy()) for c in so_cc],
    "SalesOrderDate": so_date.strftime("%Y-%m-%d"),
    "TotalNetAmount": np.round(so_amt, 2),
    "TransactionCurrency": [COMPANY_CODES[c][0] for c in so_cc],
    "OverallDeliveryStatus": deliv,
    "OverallOrdReltdBillgStatus": billed,
}).sort_values("SalesOrderDate").reset_index(drop=True)

# ---------------------------------------------------------------- plant stock (MARD / A_MatlStkInAcctMod)
GROUPS = {  # MaterialGroup: (prefix, price range in EUR, base unit)
    "PUMPS": ("PMP", (1800, 9000), "EA"),
    "VALVES": ("VLV", (150, 1400), "EA"),
    "MOTORS": ("MTR", (900, 6000), "EA"),
    "SEALS": ("SEL", (8, 90), "EA"),
    "SPARES": ("SPR", (20, 400), "EA"),
    "RAWMAT": ("RAW", (2, 12), "KG"),
}
mats = []
for g, (pre, (lo, hi), uom) in GROUPS.items():
    for i in range(1, 31):
        mats.append({"Material": f"{pre}-{1000 + i * 7}", "MaterialGroup": g, "MaterialBaseUnit": uom,
                     "StandardPrice": round(float(np.exp(rng.uniform(np.log(lo), np.log(hi)))), 2)})
mats = pd.DataFrame(mats)
FX_TO_LOCAL = {"EUR": 1.0, "GBP": 0.86, "USD": 1.09, "CAD": 1.50}

stock = []
for plant, cc in PLANTS.items():
    cur = COMPANY_CODES[cc][0]
    size = {"1010": 1.0, "1020": 0.6, "1110": 0.45, "1710": 0.9, "1720": 0.8, "1810": 0.4}[plant]
    pick = mats.sample(frac=0.7, random_state=int(plant))
    for _, m in pick.iterrows():
        for sloc in rng.choice(["0001", "0002"], rng.integers(1, 3), replace=False):
            base_qty = 3000 if m.MaterialBaseUnit == "KG" else (400 if m.MaterialGroup in ("SEALS", "SPARES") else 25)
            qty = max(1, round(base_qty * size * rng.lognormal(0, 0.8)))
            days_idle = rng.gamma(1.4, 35)
            if plant == "1720" and m.MaterialGroup in ("PUMPS", "MOTORS", "SPARES") and rng.random() < 0.75:
                days_idle = rng.uniform(200, 540)
                qty = int(qty * 2.2)
            elif rng.random() < 0.06:
                days_idle = rng.uniform(181, 400)
            stock.append({
                "Material": m.Material, "Plant": plant, "StorageLocation": sloc,
                "MaterialBaseUnit": m.MaterialBaseUnit,
                "MatlWrhsStkQtyInMatlBaseUnit": float(qty),
                "StandardPrice": round(m.StandardPrice * FX_TO_LOCAL[cur], 2),
                "Currency": cur,
                "LastMovementPostingDate": (TODAY - pd.Timedelta(days=int(days_idle))).strftime("%Y-%m-%d"),
            })
plant_stock = pd.DataFrame(stock).merge(mats[["Material", "MaterialGroup"]], on="Material")

if __name__ == "__main__":
    DATA_DIR.mkdir(exist_ok=True)
    ar.to_csv(DATA_DIR / "ar_items.csv", index=False)
    customers.drop(columns="weight").to_csv(DATA_DIR / "customers.csv", index=False)
    sales_orders.to_csv(DATA_DIR / "sales_orders.csv", index=False)
    plant_stock.to_csv(DATA_DIR / "plant_stock.csv", index=False)

    print(f"ar_items={len(ar)} customers={len(customers)} sales_orders={len(sales_orders)} "
          f"plant_stock={len(plant_stock)}")
    print(f"posting dates {ar.PostingDate.min()} → {ar.PostingDate.max()}")
    op = ar[ar.ClearingDate == ""]
    print("open AR by company code (CC currency):")
    print(op.groupby(["CompanyCode", "CompanyCodeCurrency"]).AmountInCompanyCodeCurrency.sum().round(-3).to_string())
    od = op[pd.to_datetime(op.NetDueDate) < TODAY - pd.Timedelta(days=90)]
    print("items >90 days overdue, top customers:")
    print(od.groupby("Customer").AmountInCompanyCodeCurrency.sum().nlargest(3).round(-3).to_string())
    ps = plant_stock.assign(v=plant_stock.MatlWrhsStkQtyInMatlBaseUnit * plant_stock.StandardPrice,
                            slow=(TODAY - pd.to_datetime(plant_stock.LastMovementPostingDate)).dt.days > 180)
    print("slow-moving stock value by plant (local currency):")
    print(ps[ps.slow].groupby("Plant").v.sum().round(-3).to_string())
