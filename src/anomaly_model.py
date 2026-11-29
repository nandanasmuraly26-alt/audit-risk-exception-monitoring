import pandas as pd
from sklearn.ensemble import IsolationForest

from warehouse_detection import load_warehouse, check_weight_anomaly

# The four numbers the model will look at for each package
FEATURES = ["weight_diff_pct", "weight_diff_kg", "declared_quantity", "expected_weight_kg"]

RANDOM_STATE = 42       # makes results repeatable
CONTAMINATION = 0.05    # review budget: flag roughly the most unusual 5% (chosen in advance)

FEATURE_NAMES = {
    "weight_diff_pct": "weight difference (%)",
    "weight_diff_kg": "weight difference (kg)",
    "declared_quantity": "declared quantity",
    "expected_weight_kg": "expected weight (kg)",
}


def build_weight_features(dispatch, weights):
    """One row per package, with numbers describing how its weight behaves."""
    df = weights.merge(dispatch[["package_id", "declared_quantity"]],
                       on="package_id", how="left")
    df["weight_diff_kg"] = df["actual_weight_kg"] - df["expected_weight_kg"]
    df["weight_diff_pct"] = df["weight_diff_kg"] / df["expected_weight_kg"]
    return df


def train_model(train_features):
    """Teach the model what typical packages look like. No labels are used."""
    model = IsolationForest(n_estimators=200, contamination=CONTAMINATION,
                            random_state=RANDOM_STATE)
    model.fit(train_features[FEATURES])
    return model


def score_packages(model, features):
    """Add an anomaly score (lower = more unusual) and a flag to each package."""
    out = features.copy()
    out["anomaly_score"] = model.decision_function(out[FEATURES])
    out["ml_flag"] = model.predict(out[FEATURES]) == -1
    return out


# ---------- Turning flags into exception-register rows ----------
def _show(feature, value):
    if feature == "weight_diff_pct":
        return f"{value:+.1%}"
    if feature == "weight_diff_kg":
        return f"{value:+.2f} kg"
    if feature == "declared_quantity":
        return f"{value:.0f} units"
    return f"{value:.2f} kg"


def explain_flag(row, baseline):
    """Name the two numbers on which this package looks most unusual."""
    ranks = {f: (baseline[f] < row[f]).mean() for f in FEATURES}
    top_two = sorted(FEATURES, key=lambda f: abs(ranks[f] - 0.5), reverse=True)[:2]
    parts = []
    for f in top_two:
        r = ranks[f]
        if r >= 0.5:
            share = max(1, round((1 - r) * 100))
            parts.append(f"{FEATURE_NAMES[f]} of {_show(f, row[f])} is among the highest {share}% of baseline packages")
        else:
            share = max(1, round(r * 100))
            parts.append(f"{FEATURE_NAMES[f]} of {_show(f, row[f])} is among the lowest {share}% of baseline packages")
    return "; ".join(parts)


def build_ml_exceptions(dispatch, weights, baseline_dispatch, baseline_weights):
    """Learn from the baseline packages, then flag unusual packages in 'dispatch/weights'."""
    baseline = build_weight_features(baseline_dispatch, baseline_weights)
    model = train_model(baseline)
    scored = score_packages(model, build_weight_features(dispatch, weights))
    flagged = scored[scored["ml_flag"]].merge(
        dispatch[["package_id", "declared_value_inr", "destination"]],
        on="package_id", how="left")

    rows = []
    for _, r in flagged.iterrows():
        rows.append({
            "module": "Warehouse",
            "record_id": r["package_id"],
            "exception_type": "ML_WEIGHT_ANOMALY",
            "package_id": r["package_id"],
            "declared_value_inr": int(r["declared_value_inr"]),
            "destination": r["destination"],
            "explanation": (f"Package {r['package_id']} was flagged by an Isolation Forest model "
                            f"as statistically unusual. " + explain_flag(r, baseline) + "."),
            "recommended_procedure": ("Re-weigh the package and compare its contents with the "
                                      "manifest. This is a statistical pattern for review, "
                                      "not evidence of a problem."),
            "status": "Pending Review",
            "detection_method": "ML anomaly",
            "anomaly_score": round(float(r["anomaly_score"]), 4),
        })
    return pd.DataFrame(rows)


# ---------- Test run (only when this file is run directly) ----------
if __name__ == "__main__":
    products, pos, dispatch, scans, weights = load_warehouse()
    ml = build_ml_exceptions(dispatch, weights, dispatch, weights)

    rule_ids = set(check_weight_anomaly(weights)["package_id"])
    print("Packages scored:", len(weights))
    print("ML alerts:", len(ml))
    print("  also flagged by the existing weight rule:", int(ml["package_id"].isin(rule_ids).sum()))
    print("  not flagged by the weight rule:", int((~ml["package_id"].isin(rule_ids)).sum()))
    print("\nColumns:", list(ml.columns))
    print("\nExample explanation:")
    print(ml.iloc[0]["explanation"])
