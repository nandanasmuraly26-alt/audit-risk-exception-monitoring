import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "src"))

from telecom_detection import load_telecom
from warehouse_detection import load_warehouse, check_weight_anomaly
from anomaly_model import build_ml_exceptions
from simulate_batch import simulate_batch
from pipeline import run_pipeline

N_BATCHES = 5

# Scenario the simulator planted -> alert type the rule-based controls should raise
EXPECTED_TYPE = {
    "MISSING_SCAN": "MISSING_SCAN",
    "BARCODE_PRODUCT_MISMATCH": "BARCODE_PRODUCT_MISMATCH",
    "WEIGHT_ANOMALY": "WEIGHT_ANOMALY",
    "QUANTITY_OVER_APPROVAL": "QUANTITY_OVER_APPROVAL",
    "INVALID_BARCODE": "INVALID_BARCODE",
    "AFTER_HOURS": "AFTER_HOURS_SCAN",
}

# ---------- Rebuild the same simulated batches the pipeline uses ----------
sites, equipment, booking, rates = load_telecom()
products, pos, dispatch, scans, weights = load_warehouse()
base_dispatch, base_weights = dispatch.copy(), weights.copy()

label_parts, disp_parts, weight_parts = [], [], []
telecom_planted = 0
telecom_pending = 0
for b in range(1, N_BATCHES + 1):
    nb = simulate_batch(b, sites, equipment, booking, rates, products)
    equipment = pd.concat([equipment, nb["equipment"]], ignore_index=True)
    booking = pd.concat([booking, nb["booking"]], ignore_index=True)
    pos = pd.concat([pos, nb["pos"]], ignore_index=True)
    dispatch = pd.concat([dispatch, nb["dispatch"]], ignore_index=True)
    scans = pd.concat([scans, nb["scans"]], ignore_index=True)
    weights = pd.concat([weights, nb["weights"]], ignore_index=True)
    label_parts.append(nb["warehouse_labels"])
    disp_parts.append(nb["dispatch"])
    weight_parts.append(nb["weights"])
    telecom_planted += nb["planted_telecom"]["UNBOOKED"] + nb["planted_telecom"]["PARTIAL_BOOKING"]
    telecom_pending += nb["planted_telecom"]["PENDING"]

labels = pd.concat(label_parts, ignore_index=True)
batch_dispatch = pd.concat(disp_parts, ignore_index=True)
batch_weights = pd.concat(weight_parts, ignore_index=True)

register, _ = run_pipeline(N_BATCHES)
register0, _ = run_pipeline(0)

print("=" * 70)
print(f"COMBINED VALIDATION: {N_BATCHES} simulated batches, {len(labels)} new packages")
print("=" * 70)

# ---------- 1. Rule-based controls on their own ----------
print("\n1. RULE-BASED CONTROLS")
t_now = int(((register["module"] == "Telecom")).sum())
t_base = int(((register0["module"] == "Telecom")).sum())
print(f"Telecom: new alerts {t_now - t_base} | planted unbooked/partial records {telecom_planted}"
      f" | pending look-alikes (should not be flagged) {telecom_pending}")

rule_w = register[(register["module"] == "Warehouse") & (register["detection_method"] == "Rule-based")]
types_by_pkg = rule_w.groupby("record_id")["exception_type"].apply(set).to_dict()

rows = []
for scenario, g in labels.groupby("scenario"):
    found = g["package_id"].map(lambda p: types_by_pkg.get(p, set()))
    if scenario == "NORMAL":
        rows.append({"scenario": scenario, "packages": len(g),
                     "detected_with_right_type": "-",
                     "wrongly_flagged": int(found.map(len).gt(0).sum())})
    else:
        expected = EXPECTED_TYPE[scenario]
        rows.append({"scenario": scenario, "packages": len(g),
                     "detected_with_right_type": int(found.map(lambda s: expected in s).sum()),
                     "wrongly_flagged": "-"})
print(pd.DataFrame(rows).to_string(index=False))

# ---------- 2. ML model on its own ----------
print("\n2. ML MODEL (learned from the original packages only)")
ml = build_ml_exceptions(batch_dispatch, batch_weights, base_dispatch, base_weights)
ml_pkgs = set(ml["package_id"])
rule_weight_pkgs = set(check_weight_anomaly(batch_weights)["package_id"])
labels["ml_flag"] = labels["package_id"].isin(ml_pkgs)
labels["rule_weight_flag"] = labels["package_id"].isin(rule_weight_pkgs)
print(labels.groupby("scenario")
      .agg(packages=("package_id", "count"), ml_flagged=("ml_flag", "sum"),
           rule_weight_flagged=("rule_weight_flag", "sum"))
      .reset_index().to_string(index=False))

wa = labels[labels["scenario"] == "WEIGHT_ANOMALY"]
normal = labels[labels["scenario"] == "NORMAL"]
print(f"\nPlanted weight anomalies: {len(wa)} | ML caught {int(wa['ml_flag'].sum())}"
      f" | weight rule caught {int(wa['rule_weight_flag'].sum())}")
print(f"ML alerts in total: {len(ml)} | on planted weight anomalies: {int(wa['ml_flag'].sum())}"
      f" | on packages with no planted problem: {int(normal['ml_flag'].sum())}"
      f" | on other planted problems: {len(ml) - int(wa['ml_flag'].sum()) - int(normal['ml_flag'].sum())}")

# ---------- 3. Whole register ----------
print("\n3. COMBINED REGISTER")
print("Total rows:", len(register))
print(register["detection_method"].value_counts().to_string())
ml_rows = register[register["detection_method"] == "ML anomaly"]
rule_ids = set(register[register["detection_method"] == "Rule-based"]["record_id"])
print("ML alerts on packages with no rule-based alert:",
      int((~ml_rows["record_id"].isin(rule_ids)).sum()), "of", len(ml_rows))

print("\nCAUTION: the simulator and the detectors were written by the same person, the sample is")
print("small, and the simulated weight problems are all about 35% heavy. These numbers show the")
print("system works as designed on synthetic data. They are not real-world accuracy.")