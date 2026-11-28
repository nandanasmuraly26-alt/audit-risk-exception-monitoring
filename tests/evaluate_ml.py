import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "src"))

from warehouse_detection import load_warehouse, check_weight_anomaly
from anomaly_model import build_weight_features, train_model, score_packages, RANDOM_STATE

# ---------- Same split and model as in anomaly_model.py ----------
products, pos, dispatch, scans, weights = load_warehouse()
feats = build_weight_features(dispatch, weights)
train = feats.sample(frac=0.70, random_state=RANDOM_STATE)
test = feats.drop(train.index)
scored = score_packages(train_model(train), test)

# ---------- The answer key is read ONLY here, after the model has scored ----------
truth = pd.read_csv("data/ground_truth/ground_truth_warehouse.csv")
label = dict(zip(truth["package_id"], truth["scenario"]))
scored["scenario"] = scored["package_id"].map(label).fillna("NONE (not planted)")
scored["rule_flag"] = scored["package_id"].isin(set(check_weight_anomaly(weights)["package_id"]))

print("=" * 70)
print("ML EVALUATION (unseen test group only)")
print("=" * 70)
print("Packages in test group:", len(scored), "| flagged by ML:", int(scored["ml_flag"].sum()))

by_scenario = (scored.groupby("scenario")
               .agg(packages=("package_id", "count"),
                    ml_flagged=("ml_flag", "sum"),
                    rule_flagged=("rule_flag", "sum"))
               .reset_index())
print("\nBy planted scenario:")
print(by_scenario.to_string(index=False))

wa = scored[scored["scenario"] == "WEIGHT_ANOMALY"]
look = scored[scored["scenario"] == "PACKAGING_VARIATION"]
none = scored[scored["scenario"] == "NONE (not planted)"]

print("\n--- Planted weight anomalies ---")
print("In test group:", len(wa))
print("Flagged by ML:", int(wa["ml_flag"].sum()), "| by the existing rule:", int(wa["rule_flag"].sum()))
print("ML only:", int((wa["ml_flag"] & ~wa["rule_flag"]).sum()),
      "| rule only:", int((~wa["ml_flag"] & wa["rule_flag"]).sum()),
      "| both:", int((wa["ml_flag"] & wa["rule_flag"]).sum()),
      "| neither:", int((~wa["ml_flag"] & ~wa["rule_flag"]).sum()))

print("\n--- Normal packaging look-alikes (should NOT be flagged) ---")
print("In test group:", len(look), "| flagged by ML:", int(look["ml_flag"].sum()))

print("\n--- Packages with no planted problem ---")
print("In test group:", len(none), "| flagged by ML:", int(none["ml_flag"].sum()))

print("\nML flags that were NOT a planted weight anomaly:",
      int((scored["ml_flag"] & (scored["scenario"] != "WEIGHT_ANOMALY")).sum()),
      "of", int(scored["ml_flag"].sum()))
print("\nSmall numbers: treat these as indicative only, not as a measured accuracy.")