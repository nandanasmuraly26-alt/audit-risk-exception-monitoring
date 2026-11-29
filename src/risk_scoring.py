import pandas as pd

# ---------- Telecom scoring ----------
BASE_POINTS = {
    "UNBOOKED": 40,
    "EXPIRED_BOOKING": 35,
    "PARTIAL_BOOKING": 30,
    "WRONG_SITE_ID": 30,
    "BOOKED_NOT_IN_USE": 25,
    "DUPLICATE_EQUIPMENT": 20,
    "MISSING_APPROVAL_REF": 20,
}


def exposure_points(exposure):
    if exposure >= 50000:
        return 30
    if exposure >= 20000:
        return 20
    if exposure >= 5000:
        return 10
    return 0


def level_from_score(score):
    if score >= 60:
        return "High"
    if score >= 35:
        return "Medium"
    return "Low"


def score_telecom(exc):
    """Add risk_score and risk_level columns to the telecom exceptions."""
    exc = exc.copy()
    scores = []
    for r in exc.itertuples(index=False):
        s = BASE_POINTS.get(r.exception_type, 20)
        s += exposure_points(r.potential_monthly_exposure_inr)
        if abs(r.units_difference) >= 3:
            s += 10
        scores.append(s)
    exc["risk_score"] = scores
    exc["risk_level"] = exc["risk_score"].apply(level_from_score)
    return exc


# ---------- Warehouse scoring ----------
WH_BASE_POINTS = {
    "BARCODE_PRODUCT_MISMATCH": 40,
    "MISSING_SCAN": 35,
    "INVALID_BARCODE": 30,
    "WEIGHT_ANOMALY": 30,
    "VALUE_UNDER_DECLARED": 30,
    "QUANTITY_OVER_APPROVAL": 25,
    "AFTER_HOURS_SCAN": 20,
    "DUPLICATE_SCAN": 20,
    "ML_WEIGHT_ANOMALY": 20,     # statistical signal, unverified, so lower than the rule-based weight alert
}


def value_points(value):
    if value >= 50000:
        return 30
    if value >= 20000:
        return 20
    if value >= 5000:
        return 10
    return 0


def score_warehouse(exc):
    """Add risk_score and risk_level columns to the warehouse exceptions."""
    exc = exc.copy()
    scores = []
    for r in exc.itertuples(index=False):
        s = WH_BASE_POINTS.get(r.exception_type, 20)
        s += value_points(r.declared_value_inr)
        if str(r.destination).startswith("Export"):
            s += 10
        scores.append(s)
    exc["risk_score"] = scores
    exc["risk_level"] = exc["risk_score"].apply(level_from_score)
    return exc


# ---------- Common exception register ----------
def combine_exceptions(telecom_scored, warehouse_scored):
    """Stack both modules into one common exception register."""
    t = telecom_scored.copy()
    w = warehouse_scored.copy()
    t["exposure_inr"] = t["potential_monthly_exposure_inr"]
    w["exposure_inr"] = 0
    t["location"] = t["site_id"]
    w["location"] = w["destination"]

    # How was each alert found? Rule-based unless the row says otherwise.
    for df in (t, w):
        if "detection_method" not in df.columns:
            df["detection_method"] = "Rule-based"
        df["detection_method"] = df["detection_method"].fillna("Rule-based")
        if "anomaly_score" not in df.columns:
            df["anomaly_score"] = float("nan")

    cols = ["module", "record_id", "exception_type", "detection_method", "risk_level",
            "risk_score", "location", "exposure_inr", "anomaly_score",
            "explanation", "recommended_procedure", "status"]
    return pd.concat([t[cols], w[cols]], ignore_index=True)