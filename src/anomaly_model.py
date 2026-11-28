import pandas as pd
from sklearn.ensemble import IsolationForest

from warehouse_detection import load_warehouse

# The four numbers the model will look at for each package
FEATURES = ["weight_diff_pct", "weight_diff_kg", "declared_quantity", "expected_weight_kg"]

RANDOM_STATE = 42       # makes results repeatable
CONTAMINATION = 0.05    # review budget: flag roughly the most unusual 5% (chosen in advance)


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


# ---------- Test run (only when this file is run directly) ----------
if __name__ == "__main__":
    products, pos, dispatch, scans, weights = load_warehouse()
    feats = build_weight_features(dispatch, weights)

    train = feats.sample(frac=0.70, random_state=RANDOM_STATE)   # learning group
    test = feats.drop(train.index)                               # unseen group

    model = train_model(train)
    scored = score_packages(model, test)

    print("Learning group:", len(train), "packages | Unseen test group:", len(test))
    print("Flagged by the model in the test group:", int(scored["ml_flag"].sum()))
    print("\nFive most unusual test packages:")
    top = scored.sort_values("anomaly_score").head(5)
    print(top[["package_id"] + FEATURES + ["anomaly_score"]].round(3).to_string(index=False))