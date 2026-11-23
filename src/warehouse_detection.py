import pandas as pd
from pathlib import Path

RAW_DIR = Path("data/raw")


# ---------- Barcode validation ----------
def is_valid_ean13(code):
    """True if the code is 13 digits and its last digit is the correct check digit."""
    code = str(code)
    if len(code) != 13 or not code.isdigit():
        return False
    digits = [int(d) for d in code[:12]]
    total = sum(d * (3 if i % 2 else 1) for i, d in enumerate(digits))
    return (10 - total % 10) % 10 == int(code[12])


# ---------- Loading ----------
def load_warehouse():
    """Read the warehouse CSV files. Barcodes are read as text."""
    products = pd.read_csv(RAW_DIR / "product_master.csv", dtype={"barcode": str})
    pos = pd.read_csv(RAW_DIR / "purchase_orders.csv")
    dispatch = pd.read_csv(RAW_DIR / "dispatch_manifest.csv")
    scans = pd.read_csv(RAW_DIR / "barcode_scans.csv",
                        dtype={"scanned_barcode": str}, parse_dates=["scan_timestamp"])
    weights = pd.read_csv(RAW_DIR / "package_weights.csv", parse_dates=["weighing_timestamp"])
    return products, pos, dispatch, scans, weights


# ---------- Checks ----------
def check_missing_scans(dispatch, scans):
    """Dispatched packages with no scan record."""
    return dispatch[~dispatch["package_id"].isin(scans["package_id"])]


def check_duplicate_scans(scans):
    """Scan rows for packages that were scanned more than once."""
    counts = scans["package_id"].value_counts()
    repeated = counts[counts > 1].index
    return scans[scans["package_id"].isin(repeated)]


def check_invalid_barcodes(scans):
    """Scans whose barcode fails the check-digit test."""
    return scans[~scans["scanned_barcode"].apply(is_valid_ean13)]


def check_barcode_product_mismatch(dispatch, scans, products):
    """Valid barcodes that belong to a different product than the one declared."""
    first_scan = scans.drop_duplicates("package_id")
    valid = first_scan[first_scan["scanned_barcode"].apply(is_valid_ean13)]
    barcode_to_product = dict(zip(products["barcode"], products["product_id"]))

    merged = valid.merge(dispatch[["package_id", "product_id"]],
                         on="package_id", suffixes=("_scan", "_declared"))
    merged["scanned_product"] = merged["scanned_barcode"].map(barcode_to_product)
    return merged[merged["scanned_product"] != merged["product_id_declared"]]


# ---------- More checks ----------
WEIGHT_PCT_LIMIT = 0.15      # flag if weight is more than 15% away from expected
WEIGHT_KG_LIMIT = 0.3        # ...and more than 0.3 kg away
VALUE_TOLERANCE = 0.10       # flag if declared value is more than 10% below expected
NIGHT_START_HOUR = 22        # scans from 22:00 ...
NIGHT_END_HOUR = 6           # ... until 05:59 are after-hours


def check_quantity_over_approval(dispatch, pos):
    """Declared quantity above the approved quantity on the purchase order."""
    merged = dispatch.merge(pos[["po_number", "approved_quantity"]], on="po_number", how="left")
    return merged[merged["declared_quantity"] > merged["approved_quantity"]]


def check_value_under_declared(dispatch, products):
    """Declared value well below declared quantity x unit value."""
    merged = dispatch.merge(products[["product_id", "unit_value_inr"]], on="product_id", how="left")
    expected = merged["declared_quantity"] * merged["unit_value_inr"]
    return merged[merged["declared_value_inr"] < expected * (1 - VALUE_TOLERANCE)]


def check_weight_anomaly(weights):
    """Weight far from expected, by both a percentage and an absolute margin."""
    diff = (weights["actual_weight_kg"] - weights["expected_weight_kg"]).abs()
    pct = diff / weights["expected_weight_kg"]
    return weights[(pct > WEIGHT_PCT_LIMIT) & (diff > WEIGHT_KG_LIMIT)]


def check_after_hours(scans):
    """Scans made between 22:00 and 05:59 (first scan per package)."""
    first = scans.sort_values("scan_timestamp").drop_duplicates("package_id")
    hour = first["scan_timestamp"].dt.hour
    return first[(hour >= NIGHT_START_HOUR) | (hour < NIGHT_END_HOUR)]


# ---------- Exceptions ----------
WH_TEMPLATES = {
    "MISSING_SCAN": (
        "Package {pkg} (declared {qty} x {prod}, value INR {val}) was dispatched but has no barcode scan record.",
        "Review gate and dock records and CCTV for this package; confirm physically that the contents match the manifest."),
    "DUPLICATE_SCAN": (
        "Package {pkg} was scanned more than once.",
        "Check whether the repeat scan was a re-scan after an error or an attempt to reuse a barcode on another package."),
    "INVALID_BARCODE": (
        "Package {pkg} has a scanned barcode that fails the check-digit test, so it does not belong to any valid product.",
        "Inspect the package physically and compare the label against the manifest."),
    "BARCODE_PRODUCT_MISMATCH": (
        "Package {pkg} was declared as {prod} but the scanned barcode belongs to {scanned}.",
        "Open the package and verify its physical contents against the manifest."),
    "QUANTITY_OVER_APPROVAL": (
        "Package {pkg} declares {qty} unit(s), more than the approved quantity on {po}.",
        "Obtain the PO approval and any amendment supporting the higher quantity."),
    "VALUE_UNDER_DECLARED": (
        "Package {pkg} has a declared value of INR {val}, well below quantity x unit value.",
        "Reconcile the declared value with the price list and the invoice."),
    "WEIGHT_ANOMALY": (
        "Package {pkg} weighs {actual} kg against an expected {expected} kg.",
        "Re-weigh the package and inspect its contents for missing or substituted items."),
    "AFTER_HOURS_SCAN": (
        "Package {pkg} was scanned at {ts}, outside normal dispatch hours.",
        "Review who authorised the after-hours dispatch and compare against shift rosters."),
}


def build_warehouse_exceptions(products, pos, dispatch, scans, weights):
    """Turn all warehouse checks into one exception list in the common format."""
    disp = dispatch.set_index("package_id")
    name_of = dict(zip(products["product_id"], products["product_name"]))
    barcode_to_name = dict(zip(products["barcode"], products["product_name"]))
    rows = []

    def add(kind, pkg, **fields):
        d = disp.loc[pkg]
        text, procedure = WH_TEMPLATES[kind]
        fields.setdefault("qty", d["declared_quantity"])
        fields.setdefault("prod", name_of.get(d["product_id"], d["product_id"]))
        fields.setdefault("val", d["declared_value_inr"])
        rows.append({
            "module": "Warehouse",
            "record_id": pkg,
            "exception_type": kind,
            "package_id": pkg,
            "declared_value_inr": int(d["declared_value_inr"]),
            "destination": d["destination"],
            "explanation": text.format(pkg=pkg, **fields),
            "recommended_procedure": procedure,
            "status": "Pending Review",
        })

    for r in check_missing_scans(dispatch, scans).itertuples(index=False):
        add("MISSING_SCAN", r.package_id)
    for pkg in check_duplicate_scans(scans)["package_id"].unique():
        add("DUPLICATE_SCAN", pkg)
    for r in check_invalid_barcodes(scans).drop_duplicates("package_id").itertuples(index=False):
        add("INVALID_BARCODE", r.package_id)
    for r in check_barcode_product_mismatch(dispatch, scans, products).itertuples(index=False):
        add("BARCODE_PRODUCT_MISMATCH", r.package_id,
            scanned=barcode_to_name.get(r.scanned_barcode, "another product"))
    for r in check_quantity_over_approval(dispatch, pos).itertuples(index=False):
        add("QUANTITY_OVER_APPROVAL", r.package_id, po=r.po_number)
    for r in check_value_under_declared(dispatch, products).itertuples(index=False):
        add("VALUE_UNDER_DECLARED", r.package_id)
    for r in check_weight_anomaly(weights).itertuples(index=False):
        add("WEIGHT_ANOMALY", r.package_id,
            actual=r.actual_weight_kg, expected=r.expected_weight_kg)
    for r in check_after_hours(scans).itertuples(index=False):
        add("AFTER_HOURS_SCAN", r.package_id, ts=str(r.scan_timestamp))

    return pd.DataFrame(rows)


# ---------- Test run (only when this file is run directly) ----------
if __name__ == "__main__":
    from risk_scoring import score_warehouse

    products, pos, dispatch, scans, weights = load_warehouse()
    exc = build_warehouse_exceptions(products, pos, dispatch, scans, weights)
    scored = score_warehouse(exc)
    print("Total warehouse exceptions:", len(scored))
    print("\nRisk levels:")
    print(scored["risk_level"].value_counts())
    print("\nRisk level by exception type:")
    print(pd.crosstab(scored["exception_type"], scored["risk_level"]))