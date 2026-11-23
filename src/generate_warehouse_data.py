import numpy as np
import pandas as pd
from pathlib import Path

# ---------- Settings ----------
SEED = 7
rng = np.random.default_rng(SEED)

RAW_DIR = Path("data/raw")
TRUTH_DIR = Path("data/ground_truth")
RAW_DIR.mkdir(parents=True, exist_ok=True)
TRUTH_DIR.mkdir(parents=True, exist_ok=True)


def ean13(first12):
    """Add the check digit to a 12-digit code to make a valid 13-digit barcode."""
    digits = [int(d) for d in first12]
    total = sum(d * (3 if i % 2 else 1) for i, d in enumerate(digits))
    check = (10 - total % 10) % 10
    return first12 + str(check)


def is_valid_ean13(code):
    return len(code) == 13 and code.isdigit() and ean13(code[:12]) == code


# ---------- 1. Product master ----------
# category: (SKU prefix, product name bases, number of products, value range INR, weight range kg)
categories = {
    "Watches": ("WTC", ["Chronex Shock Resistant Watch", "Chronex Digital Sports Watch",
                        "Chronex Analog Classic", "Tempora Dress Watch", "Tempora Smart Band"],
                12, (4000, 18000), (0.15, 0.35)),
    "Footwear": ("FTW", ["Strideline Running Shoes", "Strideline Casual Sneakers",
                         "Walkmore Leather Formal"],
                 12, (1500, 6500), (0.6, 1.1)),
    "Mobile Accessories": ("MOB", ["Voltix Fast Charger", "Voltix Wireless Earbuds",
                                   "Voltix Power Bank"],
                           10, (300, 2500), (0.05, 0.3)),
    "Consumer Electronics": ("ELC", ["Lumina Bluetooth Speaker", "Lumina Tablet",
                                     "Lumina Action Camera"],
                             10, (2500, 32000), (0.4, 2.5)),
    "Apparel": ("APL", ["Northfield Jacket", "Northfield Jeans", "Urbanweave T-Shirt Pack"],
                10, (500, 3500), (0.2, 0.8)),
    "Home Appliances": ("HAP", ["Aerobrew Coffee Maker", "Aerobrew Air Fryer",
                                "Kitchora Mixer Grinder"],
                        8, (2000, 15000), (1.5, 6.0)),
    "Cosmetics": ("COS", ["Veloura Perfume", "Veloura Skincare Set"],
                  8, (250, 1800), (0.1, 0.5)),
}

rows = []
used_barcodes = set()
pid = 1
for category, (prefix, base_names, count, (vmin, vmax), (wmin, wmax)) in categories.items():
    for k in range(count):
        base = base_names[k % len(base_names)]
        model_no = 100 + k * 10 + int(rng.integers(1, 9))
        while True:                                   # keep trying until the barcode is new
            digits = "".join(str(d) for d in rng.integers(0, 10, size=9))
            code = ean13("890" + digits)              # 890 = India prefix
            if code not in used_barcodes:
                break
        used_barcodes.add(code)
        rows.append({
            "product_id": f"P{pid:04d}",
            "product_name": f"{base} M{model_no}",
            "product_category": category,
            "sku": f"{prefix}-{pid:04d}",
            "barcode": code,
            "unit_value_inr": int(round(rng.uniform(vmin, vmax) / 100) * 100 - 1),
            "expected_weight_kg": round(float(rng.uniform(wmin, wmax)), 2),
        })
        pid += 1

product_master = pd.DataFrame(rows)
product_master.to_csv(RAW_DIR / "product_master.csv", index=False)

print("Product master created")
print("Rows and columns:", product_master.shape)
print(product_master.head(8).to_string())
print("\nProducts per category:")
print(product_master["product_category"].value_counts())
print("\nAll barcodes unique:", product_master["barcode"].is_unique)
print("All barcodes valid:", product_master["barcode"].apply(is_valid_ean13).all())

# ---------- 2. Purchase orders (clean baseline) ----------
N_PO = 1400
AS_OF_DATE = pd.Timestamp("2026-10-31")
suppliers = [f"SUP{n:03d}" for n in range(1, 16)]

# Higher-value products are ordered in smaller quantities
def order_qty(unit_value):
    if unit_value >= 10000:
        return int(rng.integers(1, 6))
    if unit_value >= 3000:
        return int(rng.integers(2, 15))
    return int(rng.integers(5, 60))

po_rows = []
for n in range(1, N_PO + 1):
    prod = product_master.iloc[int(rng.integers(0, len(product_master)))]
    ordered = order_qty(prod.unit_value_inr)
    status = rng.choice(["Approved", "Partially Approved", "Pending", "Rejected"],
                        p=[0.86, 0.08, 0.04, 0.02])
    if status == "Approved":
        approved = ordered
    elif status == "Partially Approved":
        approved = max(1, int(ordered * rng.uniform(0.5, 0.9)))
    else:
        approved = 0
    order_date = pd.Timestamp("2026-04-01") + pd.Timedelta(days=int(rng.integers(0, 190)))
    po_rows.append({
        "po_number": f"PO-2026-{n:05d}",
        "product_id": prod.product_id,
        "ordered_quantity": ordered,
        "approved_quantity": approved,
        "supplier_id": suppliers[int(rng.integers(0, len(suppliers)))],
        "order_date": order_date.date(),
        "approval_status": status,
    })

purchase_orders = pd.DataFrame(po_rows)
purchase_orders.to_csv(RAW_DIR / "purchase_orders.csv", index=False)

print("\nPurchase orders created")
print("Rows and columns:", purchase_orders.shape)
print(purchase_orders.head(6).to_string())
print("\nPOs by approval status:")
print(purchase_orders["approval_status"].value_counts())
print("\nApproved quantity above ordered quantity:",
      (purchase_orders["approved_quantity"] > purchase_orders["ordered_quantity"]).sum())

      # ---------- 3. Dispatch manifest (clean baseline) ----------
destinations = ["Mumbai", "Delhi", "Chennai", "Bengaluru", "Hyderabad", "Kolkata",
                "Pune", "Ahmedabad", "Kochi", "Jaipur", "Export - Dubai", "Export - Singapore"]
dest_p = [0.16, 0.16, 0.12, 0.12, 0.10, 0.08, 0.06, 0.05, 0.04, 0.03, 0.05, 0.03]

value_lookup = dict(zip(product_master["product_id"], product_master["unit_value_inr"]))

dispatchable = purchase_orders[purchase_orders["approval_status"].isin(["Approved", "Partially Approved"])]
chosen_pos = dispatchable.sort_values("po_number")

dispatch_rows = []
ship_no = 1
for n, po in enumerate(chosen_pos.itertuples(index=False), start=1):
    qty = int(rng.integers(1, po.approved_quantity + 1))
    dispatch_date = pd.Timestamp(po.order_date) + pd.Timedelta(days=int(rng.integers(2, 30)))
    dispatch_date = min(dispatch_date, AS_OF_DATE)
    dispatch_rows.append({
        "dispatch_id": f"DSP{n:06d}",
        "shipment_id": f"SHP{ship_no:06d}",
        "po_number": po.po_number,
        "product_id": po.product_id,
        "declared_quantity": qty,
        "declared_value_inr": qty * value_lookup[po.product_id],
        "package_id": f"PKG{n:07d}",
        "destination": rng.choice(destinations, p=dest_p),
        "dispatch_date": dispatch_date.date(),
        "shipment_status": "Dispatched",
    })
    if rng.random() < 0.7:          # about 30% of dispatches share a shipment with the next one
        ship_no += 1

dispatch_clean = pd.DataFrame(dispatch_rows)
# Packages in one shipment leave on the same day (the latest date in the group)
dispatch_clean["dispatch_date"] = (
    pd.to_datetime(dispatch_clean["dispatch_date"])
    .groupby(dispatch_clean["shipment_id"]).transform("max").dt.date
)
print("Max distinct dispatch dates within one shipment:",
      dispatch_clean.groupby("shipment_id")["dispatch_date"].nunique().max())


print("\nDispatch manifest (clean baseline) created")
print("Rows and columns:", dispatch_clean.shape)
print(dispatch_clean.head(6).to_string())
print("\nDeclared value: smallest", dispatch_clean["declared_value_inr"].min(),
      "| median", int(dispatch_clean["declared_value_inr"].median()),
      "| largest", dispatch_clean["declared_value_inr"].max())
print("Unique packages:", dispatch_clean["package_id"].is_unique)
print("Unique shipments:", dispatch_clean["shipment_id"].nunique())

# ---------- 4 & 5. Barcode scans and package weights (clean baseline) ----------
barcode_lookup = dict(zip(product_master["product_id"], product_master["barcode"]))
weight_lookup = dict(zip(product_master["product_id"], product_master["expected_weight_kg"]))
scan_locations = ["Dock A", "Dock B", "Dock C", "Export Gate"]

scan_rows = []
weight_rows = []
for n, d in enumerate(dispatch_clean.itertuples(index=False), start=1):
    dispatch_ts = pd.Timestamp(d.dispatch_date)
    scan_ts = dispatch_ts + pd.Timedelta(hours=int(rng.integers(8, 19)),
                                         minutes=int(rng.integers(0, 60)),
                                         seconds=int(rng.integers(0, 60)))
    location = "Export Gate" if d.destination.startswith("Export") else rng.choice(scan_locations[:3])
    scan_rows.append({
        "scan_id": f"SCN{n:07d}",
        "package_id": d.package_id,
        "scanned_barcode": barcode_lookup[d.product_id],
        "product_id": d.product_id,
        "scan_timestamp": scan_ts,
        "scan_location": location,
        "scan_status": "Success",
    })

    packaging = round(0.15 + 0.05 * d.declared_quantity, 2)         # box + filler
    expected_w = round(d.declared_quantity * weight_lookup[d.product_id] + packaging, 2)
    actual_w = round(expected_w * rng.normal(1.0, 0.02), 2)         # normal variation, about 2%
    weight_rows.append({
        "package_id": d.package_id,
        "expected_weight_kg": expected_w,
        "actual_weight_kg": actual_w,
        "weight_difference_kg": round(actual_w - expected_w, 2),
        "weighing_timestamp": scan_ts - pd.Timedelta(minutes=int(rng.integers(1, 20))),
    })

scans_clean = pd.DataFrame(scan_rows)
weights_clean = pd.DataFrame(weight_rows)

print("\nBarcode scans (clean baseline) created")
print("Rows and columns:", scans_clean.shape)
print(scans_clean.head(4).to_string())
print("\nPackage weights (clean baseline) created")
print("Rows and columns:", weights_clean.shape)
print(weights_clean.head(4).to_string())

pct = (weights_clean["weight_difference_kg"] / weights_clean["expected_weight_kg"] * 100).abs()
print("\nLargest weight difference (% of expected):", round(pct.max(), 1))
print("Average weight difference (% of expected):", round(pct.mean(), 2))

# ---------- 6. Plant warehouse exceptions (batch 1) ----------
dispatch = dispatch_clean.copy()
scans = scans_clean.copy()
weights = weights_clean.copy()
w_truth = []

all_idx = list(dispatch.index)
rng.shuffle(all_idx)

def take(n, pool=None):
    """Take n unused dispatch rows (optionally only from a given pool)."""
    source = all_idx if pool is None else [i for i in all_idx if i in pool]
    chosen = source[:n]
    for i in chosen:
        all_idx.remove(i)
    return chosen

drop_scan_idx = []

# Scenario 1: MISSING_SCAN
for i in take(45):
    d = dispatch.loc[i]
    drop_scan_idx.append(i)
    w_truth.append({"package_id": d.package_id, "scenario": "MISSING_SCAN", "should_flag": True})

# Scenario 2: BARCODE_PRODUCT_MISMATCH (scanned barcode is another product's)
for i in take(40):
    d = dispatch.loc[i]
    other = product_master[product_master["product_id"] != d.product_id].sample(
        n=1, random_state=int(rng.integers(0, 10**6))).iloc[0]
    scans.loc[i, "scanned_barcode"] = other.barcode
    scans.loc[i, "product_id"] = other.product_id
    w_truth.append({"package_id": d.package_id, "scenario": "BARCODE_PRODUCT_MISMATCH", "should_flag": True})

# Scenario 4: WEIGHT_ANOMALY (15 to 45% off expected)
for i in take(45):
    d = dispatch.loc[i]
    exp = weights.loc[i, "expected_weight_kg"]
    factor = 1 + rng.choice([-1, 1]) * rng.uniform(0.15, 0.45)
    weights.loc[i, "actual_weight_kg"] = round(exp * factor, 2)
    weights.loc[i, "weight_difference_kg"] = round(exp * factor - exp, 2)
    w_truth.append({"package_id": d.package_id, "scenario": "WEIGHT_ANOMALY", "should_flag": True})

# Scenario 5: QUANTITY_EXCEEDS_APPROVAL
approved_lookup = dict(zip(purchase_orders["po_number"], purchase_orders["approved_quantity"]))
for i in take(35):
    d = dispatch.loc[i]
    new_qty = approved_lookup[d.po_number] + int(rng.integers(1, 4))
    dispatch.loc[i, "declared_quantity"] = new_qty
    dispatch.loc[i, "declared_value_inr"] = new_qty * value_lookup[d.product_id]
    w_truth.append({"package_id": d.package_id, "scenario": "QUANTITY_EXCEEDS_APPROVAL", "should_flag": True})

# Scenario 7: PACKAGING_VARIATION (NOT an exception: 8 to 12% off, explained by packaging)
for i in take(60):
    d = dispatch.loc[i]
    exp = weights.loc[i, "expected_weight_kg"]
    factor = 1 + rng.choice([-1, 1]) * rng.uniform(0.08, 0.12)
    weights.loc[i, "actual_weight_kg"] = round(exp * factor, 2)
    weights.loc[i, "weight_difference_kg"] = round(exp * factor - exp, 2)
    w_truth.append({"package_id": d.package_id, "scenario": "PACKAGING_VARIATION", "should_flag": False})

# Scenario 3: DUPLICATE_SCAN (same package scanned twice, minutes apart)
dup_scans = []
scan_counter = len(scans_clean) + 1
for i in take(40):
    d = dispatch.loc[i]
    row = scans.loc[i].to_dict()
    row["scan_id"] = f"SCN{scan_counter:07d}"
    scan_counter += 1
    row["scan_timestamp"] = row["scan_timestamp"] + pd.Timedelta(minutes=int(rng.integers(1, 10)))
    dup_scans.append(row)
    w_truth.append({"package_id": d.package_id, "scenario": "DUPLICATE_SCAN", "should_flag": True})

# Scenario 6: HIGH_VALUE_MISMATCH (expensive item declared, cheap item's barcode scanned)
high_value_pool = set(dispatch.index[dispatch["declared_value_inr"] >= 20000])
cheap_products = product_master[product_master["unit_value_inr"] < 1500]
for i in take(25, pool=high_value_pool):
    d = dispatch.loc[i]
    cheap = cheap_products.sample(n=1, random_state=int(rng.integers(0, 10**6))).iloc[0]
    scans.loc[i, "scanned_barcode"] = cheap.barcode
    scans.loc[i, "product_id"] = cheap.product_id
    w_truth.append({"package_id": d.package_id, "scenario": "HIGH_VALUE_MISMATCH", "should_flag": True})

scans = scans.drop(index=drop_scan_idx)
scans = pd.concat([scans, pd.DataFrame(dup_scans)], ignore_index=True)

w_truth_df = pd.DataFrame(w_truth)
print("\nWarehouse scenarios planted (batch 1)")
print("Dispatch rows:", len(dispatch), "| Scan rows:", len(scans), "| Weight rows:", len(weights))
print(w_truth_df["scenario"].value_counts())
# ---------- 6b. Plant warehouse exceptions (batch 2) ----------

def scan_mask(package_id):
    return scans["package_id"] == package_id

# Scenario 8: INVALID_BARCODE (check digit is wrong, so it belongs to no product)
for i in take(30):
    d = dispatch.loc[i]
    m = scan_mask(d.package_id)
    good = scans.loc[m, "scanned_barcode"].iloc[0]
    bad_digit = (int(good[-1]) + int(rng.integers(1, 10))) % 10
    scans.loc[m, "scanned_barcode"] = good[:12] + str(bad_digit)
    scans.loc[m, "product_id"] = None
    w_truth.append({"package_id": d.package_id, "scenario": "INVALID_BARCODE", "should_flag": True})

# Scenario 9: AFTER_HOURS_DISPATCH (scanned between 00:00 and 04:59)
for i in take(30):
    d = dispatch.loc[i]
    m = scan_mask(d.package_id)
    old_ts = scans.loc[m, "scan_timestamp"].iloc[0]
    new_ts = old_ts.normalize() + pd.Timedelta(hours=int(rng.integers(0, 5)),
                                               minutes=int(rng.integers(0, 60)))
    scans.loc[m, "scan_timestamp"] = new_ts
    weights.loc[i, "weighing_timestamp"] = new_ts - pd.Timedelta(minutes=int(rng.integers(1, 20)))
    w_truth.append({"package_id": d.package_id, "scenario": "AFTER_HOURS_DISPATCH", "should_flag": True})

# Scenario 10: LATE_SHIFT_SCAN (NOT an exception: 19:00 to 21:59 is a normal late shift)
for i in take(40):
    d = dispatch.loc[i]
    m = scan_mask(d.package_id)
    old_ts = scans.loc[m, "scan_timestamp"].iloc[0]
    new_ts = old_ts.normalize() + pd.Timedelta(hours=int(rng.integers(19, 22)),
                                               minutes=int(rng.integers(0, 60)))
    scans.loc[m, "scan_timestamp"] = new_ts
    weights.loc[i, "weighing_timestamp"] = new_ts - pd.Timedelta(minutes=int(rng.integers(1, 20)))
    w_truth.append({"package_id": d.package_id, "scenario": "LATE_SHIFT_SCAN", "should_flag": False})

# Scenario 11: DECLARED_VALUE_MISMATCH (declared value 30 to 60% below quantity x unit value)
for i in take(30):
    d = dispatch.loc[i]
    dispatch.loc[i, "declared_value_inr"] = int(d.declared_value_inr * rng.uniform(0.4, 0.7))
    w_truth.append({"package_id": d.package_id, "scenario": "DECLARED_VALUE_MISMATCH", "should_flag": True})

w_truth_df = pd.DataFrame(w_truth)
print("\nWarehouse scenarios planted (batch 2)")
print(w_truth_df["scenario"].value_counts())
print("\nCheck: scans with an invalid barcode:",
      (~scans["scanned_barcode"].apply(is_valid_ean13)).sum())
print("Check: scans between 00:00 and 05:59:", (scans["scan_timestamp"].dt.hour < 6).sum())
print("Check: scans between 19:00 and 21:59:", scans["scan_timestamp"].dt.hour.between(19, 21).sum())
print("Check: declared value differs from quantity x unit value:",
      (dispatch["declared_value_inr"] !=
       dispatch["declared_quantity"] * dispatch["product_id"].map(value_lookup)).sum())
# ---------- 7. Save files and preview ----------
dispatch = dispatch.reset_index(drop=True)
scans = scans.sort_values("scan_id").reset_index(drop=True)
weights = weights.reset_index(drop=True)

dispatch.to_csv(RAW_DIR / "dispatch_manifest.csv", index=False)
scans.to_csv(RAW_DIR / "barcode_scans.csv", index=False)
weights.to_csv(RAW_DIR / "package_weights.csv", index=False)
w_truth_df.to_csv(TRUTH_DIR / "ground_truth_warehouse.csv", index=False)

print("\n===== WAREHOUSE DATA SUMMARY =====")
for name, df in [("product_master", product_master), ("purchase_orders", purchase_orders),
                 ("dispatch_manifest", dispatch), ("barcode_scans", scans),
                 ("package_weights", weights), ("ground_truth_warehouse", w_truth_df)]:
    print(f"{name}: {df.shape[0]} rows, {df.shape[1]} columns")

print("\nPackages with no scan record:", (~dispatch["package_id"].isin(scans["package_id"])).sum())
print("Packages scanned more than once:", (scans["package_id"].value_counts() > 1).sum())
print("Dispatches above PO approved quantity:",
      (dispatch["declared_quantity"] >
       dispatch["po_number"].map(approved_lookup)).sum())
