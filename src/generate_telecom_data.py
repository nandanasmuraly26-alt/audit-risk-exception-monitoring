import numpy as np
import pandas as pd
from pathlib import Path

# ---------- Settings ----------
SEED = 42
rng = np.random.default_rng(SEED)

RAW_DIR = Path("data/raw")
TRUTH_DIR = Path("data/ground_truth")
RAW_DIR.mkdir(parents=True, exist_ok=True)
TRUTH_DIR.mkdir(parents=True, exist_ok=True)

N_SITES = 1200

# ---------- 1. Site master ----------
locations = {
    "TN": ["Chennai", "Coimbatore", "Madurai", "Salem", "Tiruchirappalli", "Tirunelveli"],
    "KL": ["Kochi", "Thiruvananthapuram", "Kozhikode", "Thrissur", "Kannur"],
    "KA": ["Bengaluru", "Mysuru", "Mangaluru", "Hubballi"],
    "AP": ["Visakhapatnam", "Vijayawada", "Guntur", "Tirupati"],
}
circle_names = {"TN": "Tamil Nadu", "KL": "Kerala", "KA": "Karnataka", "AP": "Andhra Pradesh"}

circle_codes = rng.choice(list(locations.keys()), size=N_SITES, p=[0.40, 0.20, 0.25, 0.15])

rows = []
for i, code in enumerate(circle_codes, start=1):
    rows.append({
        "site_id": f"{code}{i:05d}",
        "circle": circle_names[code],
        "location": rng.choice(locations[code]),
        "site_category": rng.choice(
            ["Ground Based Tower", "Rooftop", "Pole", "In-Building Solution"],
            p=[0.50, 0.30, 0.12, 0.08]),
        "site_status": rng.choice(["Active", "Inactive", "Decommissioned"], p=[0.93, 0.04, 0.03]),
        "vendor_id": f"VND{rng.integers(1, 13):03d}",
    })

site_master = pd.DataFrame(rows)
site_master.to_csv(RAW_DIR / "site_master.csv", index=False)

print("Site master created")
print("Rows and columns:", site_master.shape)
print(site_master.head(8))

# ---------- 2. Rate card ----------
rate_card = pd.DataFrame({
    "equipment_category": [
        "Antenna", "Remote Radio Unit", "Microwave Dish",
        "Battery Bank", "DG Set", "Air Conditioner", "Rectifier",
    ],
    "monthly_rate_inr": [8500, 14000, 11000, 6000, 9500, 4500, 3500],
})
rate_card.to_csv(RAW_DIR / "rate_card.csv", index=False)

print("\nRate card created")
print(rate_card)

# ---------- 3. Equipment utilisation (clean baseline) ----------
AS_OF_DATE = pd.Timestamp("2026-10-31")   # the "today" of our synthetic data

qty_range = {                    # (min, max+1) units per site
    "Antenna": (2, 7),
    "Remote Radio Unit": (2, 7),
    "Microwave Dish": (1, 4),
    "Battery Bank": (1, 3),
    "DG Set": (1, 2),
    "Air Conditioner": (1, 3),
    "Rectifier": (1, 3),
}
presence = {                     # chance a site has this category at all
    "Antenna": 1.0, "Remote Radio Unit": 1.0, "Microwave Dish": 0.6,
    "Battery Bank": 0.95, "DG Set": 0.45, "Air Conditioner": 0.7, "Rectifier": 0.9,
}

util_rows = []
eq_counter = 1
for _, site in site_master.iterrows():
    if site["site_status"] == "Decommissioned":
        continue
    for category, (low, high) in qty_range.items():
        if rng.random() > presence[category]:
            continue
        deploy_date = pd.Timestamp("2021-01-01") + pd.Timedelta(days=int(rng.integers(0, 2090)))
        last_updated = min(deploy_date + pd.Timedelta(days=int(rng.integers(0, 400))), AS_OF_DATE)
        if site["site_status"] == "Inactive":
            status = "Idle"
        else:
            status = rng.choice(["In Use", "Idle", "Under Maintenance"], p=[0.92, 0.05, 0.03])
        util_rows.append({
            "equipment_id": f"EQP{eq_counter:06d}",
            "site_id": site["site_id"],
            "equipment_category": category,
            "quantity": int(rng.integers(low, high)),
            "deployment_date": deploy_date.date(),
            "operational_status": status,
            "vendor_id": site["vendor_id"],
            "last_updated_date": last_updated.date(),
        })
        eq_counter += 1

equipment_clean = pd.DataFrame(util_rows)

print("\nEquipment utilisation (clean baseline) created")
print("Rows and columns:", equipment_clean.shape)
print(equipment_clean.head(8))
print("\nTotal units by category:")
print(equipment_clean.groupby("equipment_category")["quantity"].sum())

# ---------- 4. Equipment booking (clean baseline) ----------
rate_lookup = dict(zip(rate_card["equipment_category"], rate_card["monthly_rate_inr"]))

booking_rows = []
for n, eq in enumerate(equipment_clean.itertuples(index=False), start=1):
    lag_days = int(rng.integers(0, 46))
    effective = min(pd.Timestamp(eq.deployment_date) + pd.Timedelta(days=lag_days), AS_OF_DATE)
    booking_rows.append({
        "booking_id": f"BK{n:06d}",
        "site_id": eq.site_id,
        "equipment_category": eq.equipment_category,
        "booked_quantity": eq.quantity,
        "booking_status": "Active",
        "effective_date": effective.date(),
        "approval_reference": f"APR-{effective.year}-{n:05d}",
        "monthly_rate_inr": rate_lookup[eq.equipment_category],
    })

booking_clean = pd.DataFrame(booking_rows)

print("\nBooking (clean baseline) created")
print("Rows and columns:", booking_clean.shape)
print(booking_clean.head(5))

# Sanity check: totals should match the equipment table exactly
units_deployed = equipment_clean["quantity"].sum()
units_booked = booking_clean["booked_quantity"].sum()
print("\nUnits deployed:", units_deployed, "| Units booked:", units_booked)

# ---------- 5. Plant exception scenarios (batch 1) ----------
equipment = equipment_clean.copy()
booking = booking_clean.copy()
truth_rows = []

all_idx = list(equipment.index)
rng.shuffle(all_idx)

def take(n):
    """Take the next n unused equipment rows."""
    chosen = all_idx[:n]
    del all_idx[:n]
    return chosen

drop_booking_idx = []     # booking rows to delete
drop_equipment_idx = []   # equipment rows to delete

# Scenario 1: UNBOOKED - equipment deployed, booking removed
for i in take(150):
    e = equipment.loc[i]
    drop_booking_idx.append(i)
    truth_rows.append({"site_id": e.site_id, "equipment_category": e.equipment_category,
                       "scenario": "UNBOOKED", "should_flag": True,
                       "units_difference": int(e.quantity)})

# Scenario 2: PARTIAL_BOOKING - booked quantity reduced
partial_pool = [i for i in take(150) if equipment.loc[i, "quantity"] >= 2]
for i in partial_pool:
    e = equipment.loc[i]
    short = int(rng.integers(1, e.quantity))          # reduce by 1 .. quantity-1
    booking.loc[i, "booked_quantity"] = e.quantity - short
    truth_rows.append({"site_id": e.site_id, "equipment_category": e.equipment_category,
                       "scenario": "PARTIAL_BOOKING", "should_flag": True,
                       "units_difference": short})

# Scenario 3: BOOKED_NOT_IN_USE - equipment gone, booking still billed
for i in take(100):
    e = equipment.loc[i]
    drop_equipment_idx.append(i)
    truth_rows.append({"site_id": e.site_id, "equipment_category": e.equipment_category,
                       "scenario": "BOOKED_NOT_IN_USE", "should_flag": True,
                       "units_difference": -int(e.quantity)})

# Scenario 4: PENDING_APPROVAL - NOT an exception (recent deployment, booking in progress)
for i in take(60):
    e = equipment.loc[i]
    new_deploy = AS_OF_DATE - pd.Timedelta(days=int(rng.integers(3, 25)))
    equipment.loc[i, "deployment_date"] = new_deploy.date()
    equipment.loc[i, "last_updated_date"] = new_deploy.date()
    equipment.loc[i, "operational_status"] = "In Use"
    drop_booking_idx.append(i)
    truth_rows.append({"site_id": e.site_id, "equipment_category": e.equipment_category,
                       "scenario": "PENDING_APPROVAL", "should_flag": False,
                       "units_difference": int(e.quantity)})

booking = booking.drop(index=drop_booking_idx)
equipment = equipment.drop(index=drop_equipment_idx)

print("\nScenarios planted (batch 1)")
print("Equipment rows:", len(equipment), "| Booking rows:", len(booking))
truth = pd.DataFrame(truth_rows)
print(truth["scenario"].value_counts())

# ---------- 6. Plant exception scenarios (batch 2) ----------

# Scenario 5: DUPLICATE_EQUIPMENT - same equipment entered twice
dup_rows = []
for i in take(40):
    e = equipment.loc[i]
    copy_row = e.to_dict()
    copy_row["equipment_id"] = f"EQP{eq_counter:06d}"
    eq_counter += 1
    dup_rows.append(copy_row)
    truth_rows.append({"site_id": e.site_id, "equipment_category": e.equipment_category,
                       "scenario": "DUPLICATE_EQUIPMENT", "should_flag": True,
                       "units_difference": int(e.quantity)})

# Scenario 6: MISSING_APPROVAL_REF - booking exists but no approval reference
for i in take(50):
    e = equipment.loc[i]
    booking.loc[i, "approval_reference"] = None
    truth_rows.append({"site_id": e.site_id, "equipment_category": e.equipment_category,
                       "scenario": "MISSING_APPROVAL_REF", "should_flag": True,
                       "units_difference": 0})

# Scenario 7: EXPIRED_BOOKING - booking expired, equipment still in use
for i in take(40):
    e = equipment.loc[i]
    booking.loc[i, "booking_status"] = "Expired"
    equipment.loc[i, "operational_status"] = "In Use"
    truth_rows.append({"site_id": e.site_id, "equipment_category": e.equipment_category,
                       "scenario": "EXPIRED_BOOKING", "should_flag": True,
                       "units_difference": int(e.quantity)})

# Scenario 8: WRONG_SITE_ID - booking recorded against a site that does not exist
for i in take(30):
    e = equipment.loc[i]
    booking.loc[i, "site_id"] = f"{e.site_id[:2]}{int(rng.integers(90000, 99999))}"
    truth_rows.append({"site_id": e.site_id, "equipment_category": e.equipment_category,
                       "scenario": "WRONG_SITE_ID", "should_flag": True,
                       "units_difference": int(e.quantity)})

# Add the duplicate rows to the equipment table (done last so row numbers stay stable)
equipment = pd.concat([equipment, pd.DataFrame(dup_rows)], ignore_index=True)

print("\nScenarios planted (batch 2)")
print("Equipment rows:", len(equipment), "| Booking rows:", len(booking))
truth = pd.DataFrame(truth_rows)
print(truth["scenario"].value_counts())

# ---------- 7. Save files and preview ----------
equipment = equipment.sort_values("equipment_id").reset_index(drop=True)
booking = booking.reset_index(drop=True)

equipment.to_csv(RAW_DIR / "equipment_utilisation.csv", index=False)
booking.to_csv(RAW_DIR / "equipment_booking.csv", index=False)
truth.to_csv(TRUTH_DIR / "ground_truth_telecom.csv", index=False)

print("\n===== TELECOM DATA SUMMARY =====")
for name, df in [("site_master", site_master), ("rate_card", rate_card),
                 ("equipment_utilisation", equipment),
                 ("equipment_booking", booking),
                 ("ground_truth_telecom", truth)]:
    print(f"{name}: {df.shape[0]} rows, {df.shape[1]} columns")

print("\nBooking rows with missing approval reference:",
      booking["approval_reference"].isna().sum())
print("Booking rows with expired status:",
      (booking["booking_status"] == "Expired").sum())

      