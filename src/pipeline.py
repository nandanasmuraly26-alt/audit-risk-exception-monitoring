import pandas as pd

from telecom_detection import load_telecom, build_telecom_exceptions
from warehouse_detection import load_warehouse, build_warehouse_exceptions
from anomaly_model import build_ml_exceptions
from risk_scoring import score_telecom, score_warehouse, combine_exceptions
from simulate_batch import simulate_batch


def run_pipeline(n_batches=0):
    """Run every control (rule-based and ML) and return one exception register."""
    sites, equipment, booking, rates = load_telecom()
    products, pos, dispatch, scans, weights = load_warehouse()

    # The ML model learns what "typical" looks like from the ORIGINAL packages only
    base_dispatch, base_weights = dispatch.copy(), weights.copy()

    for b in range(1, n_batches + 1):
        nb = simulate_batch(b, sites, equipment, booking, rates, products)
        equipment = pd.concat([equipment, nb["equipment"]], ignore_index=True)
        booking = pd.concat([booking, nb["booking"]], ignore_index=True)
        pos = pd.concat([pos, nb["pos"]], ignore_index=True)
        dispatch = pd.concat([dispatch, nb["dispatch"]], ignore_index=True)
        scans = pd.concat([scans, nb["scans"]], ignore_index=True)
        weights = pd.concat([weights, nb["weights"]], ignore_index=True)

    t_exc = score_telecom(build_telecom_exceptions(sites, equipment, booking, rates))
    w_rule = build_warehouse_exceptions(products, pos, dispatch, scans, weights)
    w_ml = build_ml_exceptions(dispatch, weights, base_dispatch, base_weights)
    w_exc = score_warehouse(pd.concat([w_rule, w_ml], ignore_index=True))

    register = combine_exceptions(t_exc, w_exc)
    totals = {"telecom_records": len(equipment) + len(booking),
              "warehouse_records": len(dispatch) + len(scans) + len(weights)}
    return register, totals


# ---------- Test run (only when this file is run directly) ----------
if __name__ == "__main__":
    register, totals = run_pipeline(0)
    print("Total register rows:", len(register))
    print("\nBy detection method:")
    print(register["detection_method"].value_counts().to_string())
    print("\nBy module and method:")
    print(pd.crosstab(register["module"], register["detection_method"]))
    rules = register[register["detection_method"] == "Rule-based"]
    print("\nRule-based alerts only:", len(rules))
    print(rules["risk_level"].value_counts().to_string())
    print("\nML alerts only:")
    print(register[register["detection_method"] == "ML anomaly"]["risk_level"].value_counts().to_string())