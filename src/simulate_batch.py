import numpy as np
import pandas as pd
from collections import Counter

from telecom_detection import AS_OF_DATE, load_telecom, build_telecom_exceptions
from warehouse_detection import load_warehouse, build_warehouse_exceptions


# ---------- Telecom batch ----------
def simulate_telecom_batch(sites, equipment, booking, rates, rng, batch_no, n=25):
    """New equipment deployments, mostly booked, a few not."""
    active = sites[sites["site_status"] == "Active"].reset_index(drop=True)
    cats = list(rates["equipment_category"])
    rate_of = dict(zip(rates["equipment_category"], rates["monthly_rate_inr"]))
    used = (set(zip(equipment["site_id"], equipment["equipment_category"]))
            | set(zip(booking["site_id"], booking["equipment_category"])))

    new_eq, new_bk, planted = [], [], []
    k, attempts = 0, 0
    while k < n and attempts < 2000:
        attempts += 1
        site_row = active.iloc[int(rng.integers(0, len(active)))]
        cat = cats[int(rng.integers(0, len(cats)))]
        if (site_row["site_id"], cat) in used:
            continue                       # only use combinations that do not exist yet
        used.add((site_row["site_id"], cat))
        k += 1

        qty = int(rng.integers(1, 4))
        roll = rng.random()
        if roll < 0.70:
            scenario = "NORMAL"
        elif roll < 0.82:
            scenario = "UNBOOKED"
        elif roll < 0.92:
            scenario = "PARTIAL_BOOKING" if qty >= 2 else "UNBOOKED"
        else:
            scenario = "PENDING"           # recent deployment, booking not yet raised

        days_ago = int(rng.integers(3, 21)) if scenario == "PENDING" else int(rng.integers(40, 150))
        deploy = AS_OF_DATE - pd.Timedelta(days=days_ago)
        effective = min(deploy + pd.Timedelta(days=int(rng.integers(0, 21))), AS_OF_DATE)

        new_eq.append({
            "equipment_id": f"EQPB{batch_no:02d}{k:03d}",
            "site_id": site_row["site_id"],
            "equipment_category": cat,
            "quantity": qty,
            "deployment_date": str(deploy.date()),
            "operational_status": "In Use",
            "vendor_id": site_row["vendor_id"],
            "last_updated_date": str(deploy.date()),
        })

        booked_qty = {"NORMAL": qty, "PARTIAL_BOOKING": qty - 1}.get(scenario, 0)
        if booked_qty > 0:
            new_bk.append({
                "booking_id": f"BKB{batch_no:02d}{k:03d}",
                "site_id": site_row["site_id"],
                "equipment_category": cat,
                "booked_quantity": booked_qty,
                "booking_status": "Active",
                "effective_date": str(effective.date()),
                "approval_reference": f"APR-2026-B{batch_no:02d}{k:03d}",
                "monthly_rate_inr": rate_of[cat],
            })
        planted.append(scenario)

    return pd.DataFrame(new_eq), pd.DataFrame(new_bk), Counter(planted)


# ---------- Warehouse batch ----------
SCENARIOS = ["NORMAL", "MISSING_SCAN", "BARCODE_PRODUCT_MISMATCH", "WEIGHT_ANOMALY",
             "QUANTITY_OVER_APPROVAL", "INVALID_BARCODE", "AFTER_HOURS"]
SCENARIO_P = [0.74, 0.04, 0.05, 0.04, 0.04, 0.04, 0.05]
DESTINATIONS = ["Mumbai", "Delhi", "Chennai", "Bengaluru", "Hyderabad", "Kochi",
                "Export - Dubai", "Export - Singapore"]


def simulate_warehouse_batch(products, rng, batch_no, n=40):
    """New purchase orders, dispatches, scans and weights, mostly normal."""
    po_rows, disp_rows, scan_rows, weight_rows, planted = [], [], [], [], []

    for k in range(1, n + 1):
        prod = products.iloc[int(rng.integers(0, len(products)))]
        unit_value = int(prod["unit_value_inr"])
        ordered = int(rng.integers(1, 6)) if unit_value >= 10000 else int(rng.integers(2, 15))
        qty = int(rng.integers(1, ordered + 1))
        scenario = str(rng.choice(SCENARIOS, p=SCENARIO_P))

        declared_qty = ordered + 1 if scenario == "QUANTITY_OVER_APPROVAL" else qty
        day = pd.Timestamp("2026-10-01") + pd.Timedelta(days=int(rng.integers(0, 30)))
        po_no = f"PO-2026-B{batch_no:02d}{k:03d}"
        pkg = f"PKGB{batch_no:02d}{k:04d}"
        destination = str(rng.choice(DESTINATIONS))

        po_rows.append({
            "po_number": po_no, "product_id": prod["product_id"],
            "ordered_quantity": ordered, "approved_quantity": ordered,
            "supplier_id": f"SUP{int(rng.integers(1, 16)):03d}",
            "order_date": str((day - pd.Timedelta(days=10)).date()),
            "approval_status": "Approved"})

        disp_rows.append({
            "dispatch_id": f"DSPB{batch_no:02d}{k:04d}",
            "shipment_id": f"SHPB{batch_no:02d}{k:04d}",
            "po_number": po_no, "product_id": prod["product_id"],
            "declared_quantity": declared_qty,
            "declared_value_inr": declared_qty * unit_value,
            "package_id": pkg, "destination": destination,
            "dispatch_date": str(day.date()), "shipment_status": "Dispatched"})

        hour = int(rng.integers(0, 5)) if scenario == "AFTER_HOURS" else int(rng.integers(8, 19))
        scan_ts = day + pd.Timedelta(hours=hour, minutes=int(rng.integers(0, 60)),
                                     seconds=int(rng.integers(0, 60)))
        barcode, scanned_pid = prod["barcode"], prod["product_id"]
        if scenario == "BARCODE_PRODUCT_MISMATCH":
            others = products[products["product_id"] != prod["product_id"]]
            other = others.iloc[int(rng.integers(0, len(others)))]
            barcode, scanned_pid = other["barcode"], other["product_id"]
        elif scenario == "INVALID_BARCODE":
            bad = (int(barcode[-1]) + int(rng.integers(1, 10))) % 10
            barcode, scanned_pid = barcode[:12] + str(bad), None

        if scenario != "MISSING_SCAN":
            scan_rows.append({
                "scan_id": f"SCNB{batch_no:02d}{k:04d}", "package_id": pkg,
                "scanned_barcode": barcode, "product_id": scanned_pid,
                "scan_timestamp": scan_ts,
                "scan_location": "Export Gate" if destination.startswith("Export")
                                 else str(rng.choice(["Dock A", "Dock B", "Dock C"])),
                "scan_status": "Success"})

        expected = round(declared_qty * float(prod["expected_weight_kg"])
                         + 0.15 + 0.05 * declared_qty, 2)
        if scenario == "WEIGHT_ANOMALY":
            actual = round(expected * 1.35 + 0.3, 2)
        else:
            actual = round(expected * rng.normal(1.0, 0.02), 2)
        weight_rows.append({
            "package_id": pkg, "expected_weight_kg": expected,
            "actual_weight_kg": actual,
            "weight_difference_kg": round(actual - expected, 2),
            "weighing_timestamp": scan_ts - pd.Timedelta(minutes=int(rng.integers(1, 20)))})
        planted.append(scenario)

    # 'planted' (one scenario label per package, in order) is returned for TESTING only.
    return (pd.DataFrame(po_rows), pd.DataFrame(disp_rows), pd.DataFrame(scan_rows),
            pd.DataFrame(weight_rows), Counter(planted), planted)


# ---------- One call that makes a whole batch ----------
def simulate_batch(batch_no, sites, equipment, booking, rates, products):
    rng = np.random.default_rng(1000 + batch_no)      # same batch number = same batch
    t_eq, t_bk, t_planted = simulate_telecom_batch(sites, equipment, booking, rates, rng, batch_no)
    w_po, w_disp, w_scan, w_wt, w_planted, w_labels = simulate_warehouse_batch(products, rng, batch_no)
    return {"equipment": t_eq, "booking": t_bk, "pos": w_po, "dispatch": w_disp,
            "scans": w_scan, "weights": w_wt,
            "planted_telecom": t_planted, "planted_warehouse": w_planted,
            "warehouse_labels": pd.DataFrame({"package_id": w_disp["package_id"],
                                              "scenario": w_labels})}


# ---------- Test run (only when this file is run directly) ----------
if __name__ == "__main__":
    sites, equipment, booking, rates = load_telecom()
    products, pos, dispatch, scans, weights = load_warehouse()
    t_before = build_telecom_exceptions(sites, equipment, booking, rates)
    w_before = build_warehouse_exceptions(products, pos, dispatch, scans, weights)

    b = simulate_batch(1, sites, equipment, booking, rates, products)
    equipment2 = pd.concat([equipment, b["equipment"]], ignore_index=True)
    booking2 = pd.concat([booking, b["booking"]], ignore_index=True)
    pos2 = pd.concat([pos, b["pos"]], ignore_index=True)
    dispatch2 = pd.concat([dispatch, b["dispatch"]], ignore_index=True)
    scans2 = pd.concat([scans, b["scans"]], ignore_index=True)
    weights2 = pd.concat([weights, b["weights"]], ignore_index=True)

    t_after = build_telecom_exceptions(sites, equipment2, booking2, rates)
    w_after = build_warehouse_exceptions(products, pos2, dispatch2, scans2, weights2)

    t_new = t_after[~t_after["record_id"].isin(t_before["record_id"])]
    w_new = w_after[~w_after["record_id"].isin(w_before["record_id"])]

    print("Telecom: exceptions before", len(t_before), "| after", len(t_after),
          "| new", len(t_new))
    print("Telecom scenarios in this batch:", dict(b["planted_telecom"]))
    print(t_new["exception_type"].value_counts().to_string())
    print("\nWarehouse: exceptions before", len(w_before), "| after", len(w_after),
          "| new", len(w_new))
    print("Warehouse scenarios in this batch:", dict(b["planted_warehouse"]))
    print(w_new["exception_type"].value_counts().to_string())