import os
import sys
from pathlib import Path

import pandas as pd

# Make the script work no matter where it is started from
ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "src"))

from telecom_detection import load_telecom, build_telecom_exceptions
from warehouse_detection import load_warehouse, build_warehouse_exceptions

TRUTH_DIR = Path("data/ground_truth")

# Planted scenario name -> detector exception type, where the names differ
WAREHOUSE_TYPE_MAP = {
    "QUANTITY_EXCEEDS_APPROVAL": "QUANTITY_OVER_APPROVAL",
    "HIGH_VALUE_MISMATCH": "BARCODE_PRODUCT_MISMATCH",
    "AFTER_HOURS_DISPATCH": "AFTER_HOURS_SCAN",
    "DECLARED_VALUE_MISMATCH": "VALUE_UNDER_DECLARED",
}


def evaluate(title, truth, exc, type_map):
    """Compare detector output with the answer key and print the results."""
    found = exc.groupby("record_id")["exception_type"].apply(set).to_dict()

    rows = []
    missed = {}
    for scenario, g in truth.groupby("scenario"):
        should_flag = bool(g["should_flag"].iloc[0])
        expected_type = type_map.get(scenario, scenario)
        is_flagged = g["key"].apply(lambda k: k in found)
        right_type = g["key"].apply(lambda k: expected_type in found.get(k, set()))
        rows.append({
            "scenario": scenario,
            "should_flag": should_flag,
            "planted": len(g),
            "flagged": int(is_flagged.sum()),
            "flagged_with_right_type": int(right_type.sum()),
        })
        if should_flag and not is_flagged.all():
            missed[scenario] = list(g.loc[~is_flagged, "key"])

    table = pd.DataFrame(rows).sort_values(["should_flag", "scenario"], ascending=[False, True])
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)
    print(table.to_string(index=False))

    true_rows = table[table["should_flag"]]
    normal_rows = table[~table["should_flag"]]

    planted = true_rows["planted"].sum()
    caught = true_rows["flagged"].sum()
    print(f"\nPlanted exceptions caught (any type): {caught} of {planted}"
          f" = {caught / planted:.1%}")

    if len(normal_rows):
        normal_total = normal_rows["planted"].sum()
        normal_flagged = normal_rows["flagged"].sum()
        print(f"Normal look-alikes wrongly flagged: {normal_flagged} of {normal_total}")

    # Flags on records that are not in the answer key at all
    ignore_types = {"WRONG_SITE_ID"}      # these point at fake site IDs, by design
    unexplained = exc[~exc["record_id"].isin(truth["key"])
                      & ~exc["exception_type"].isin(ignore_types)]
    print("Unexplained flags (records not in the answer key):", len(unexplained))

    flagged_keys = set(exc[~exc["exception_type"].isin(ignore_types)]["record_id"])
    true_keys = set(truth[truth["should_flag"]]["key"])
    precision = len(flagged_keys & true_keys) / len(flagged_keys)
    print(f"Precision (flagged records that were truly planted): {precision:.1%}")

    for scenario, keys in missed.items():
        print(f"\nMissed in {scenario} ({len(keys)}): {keys[:5]}")


# ---------- Telecom ----------
sites, equipment, booking, rates = load_telecom()
t_exc = build_telecom_exceptions(sites, equipment, booking, rates)
t_truth = pd.read_csv(TRUTH_DIR / "ground_truth_telecom.csv")
t_truth["key"] = t_truth["site_id"] + "|" + t_truth["equipment_category"]
evaluate("TELECOM VALIDATION", t_truth, t_exc, {})

# ---------- Warehouse ----------
products, pos, dispatch, scans, weights = load_warehouse()
w_exc = build_warehouse_exceptions(products, pos, dispatch, scans, weights)
w_truth = pd.read_csv(TRUTH_DIR / "ground_truth_warehouse.csv")
w_truth["key"] = w_truth["package_id"]
evaluate("WAREHOUSE VALIDATION", w_truth, w_exc, WAREHOUSE_TYPE_MAP)