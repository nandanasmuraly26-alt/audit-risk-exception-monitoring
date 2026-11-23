import pandas as pd
from pathlib import Path

RAW_DIR = Path("data/raw")
AS_OF_DATE = pd.Timestamp("2026-10-31")
PENDING_WINDOW_DAYS = 30


# ---------- Loading ----------
def load_telecom():
    """Read the four telecom CSV files and return them as tables."""
    sites = pd.read_csv(RAW_DIR / "site_master.csv")
    equipment = pd.read_csv(RAW_DIR / "equipment_utilisation.csv")
    booking = pd.read_csv(RAW_DIR / "equipment_booking.csv")
    rates = pd.read_csv(RAW_DIR / "rate_card.csv")
    return sites, equipment, booking, rates


# ---------- Data-quality checks ----------
def check_duplicate_equipment(equipment):
    """Rows that repeat the same site, category, quantity and deployment date."""
    key = ["site_id", "equipment_category", "quantity", "deployment_date"]
    is_dup = equipment.duplicated(subset=key, keep="first")
    return equipment[is_dup]


def check_unknown_site_in_booking(booking, sites):
    """Bookings whose site_id is not in the site master."""
    return booking[~booking["site_id"].isin(sites["site_id"])]


def check_missing_approval(booking):
    """Bookings with a blank approval reference."""
    return booking[booking["approval_reference"].isna()]


# ---------- Reconciliation ----------
def reconcile(equipment, booking, rates):
    """Compare deployed units with booked units for each site + equipment category."""
    dup_flags = equipment.duplicated(
        subset=["site_id", "equipment_category", "quantity", "deployment_date"], keep="first")
    eq = equipment[~dup_flags].copy()
    eq["deployment_date"] = pd.to_datetime(eq["deployment_date"])

    deployed = (eq.groupby(["site_id", "equipment_category"])
                  .agg(deployed_units=("quantity", "sum"),
                       latest_deployment=("deployment_date", "max"))
                  .reset_index())
    booked = (booking[booking["booking_status"] == "Active"]
              .groupby(["site_id", "equipment_category"])
              .agg(booked_units=("booked_quantity", "sum"))
              .reset_index())

    rec = deployed.merge(booked, on=["site_id", "equipment_category"], how="outer")
    rec["deployed_units"] = rec["deployed_units"].fillna(0).astype(int)
    rec["booked_units"] = rec["booked_units"].fillna(0).astype(int)
    rec["difference"] = rec["deployed_units"] - rec["booked_units"]

    rec = rec.merge(rates, on="equipment_category", how="left")
    rec["potential_monthly_exposure_inr"] = (rec["difference"].clip(lower=0)
                                             * rec["monthly_rate_inr"])

    days_since = (AS_OF_DATE - rec["latest_deployment"]).dt.days
    rec["is_pending_window"] = (rec["booked_units"] == 0) & (days_since <= PENDING_WINDOW_DAYS)
    return rec


# ---------- Exceptions ----------
TEMPLATES = {
    "UNBOOKED": (
        "{site} has {dep} {cat} unit(s) in use and no active booking. "
        "{diff} unit(s) require verification.",
        "Review deployment records and confirm whether a booking and approval exist."),
    "PARTIAL_BOOKING": (
        "{site} has {dep} {cat} unit(s) deployed but only {bkd} booked. "
        "{diff} unit(s) require verification.",
        "Compare deployment records with the booking approval and check whether an amendment is pending."),
    "EXPIRED_BOOKING": (
        "{site} has {dep} {cat} unit(s) deployed but the booking has expired.",
        "Check whether the booking should be renewed or the equipment removed."),
    "BOOKED_NOT_IN_USE": (
        "{site} has {bkd} {cat} unit(s) booked but only {dep} deployed. "
        "The booking may relate to equipment no longer in use.",
        "Verify physical presence at the site and review whether the booking should be revised or closed."),
    "WRONG_SITE_ID": (
        "A booking of {bkd} {cat} unit(s) refers to site ID {site}, "
        "which does not exist in the site master.",
        "Trace the booking to its source document and correct the site ID; "
        "also review unbooked equipment of the same category."),
}


def build_telecom_exceptions(sites, equipment, booking, rates):
    """Turn reconciliation results and data-quality checks into one exception list."""
    rec = reconcile(equipment, booking, rates)
    valid_sites = set(sites["site_id"])
    expired = booking[booking["booking_status"] == "Expired"]
    expired_keys = set(zip(expired["site_id"], expired["equipment_category"]))
    rows = []

    def add(exc_type, site, cat, explanation, procedure, units=0, exposure=0):
        rows.append({
            "module": "Telecom",
            "record_id": f"{site}|{cat}",
            "exception_type": exc_type,
            "site_id": site,
            "equipment_category": cat,
            "units_difference": int(units),
            "potential_monthly_exposure_inr": int(exposure),
            "explanation": explanation,
            "recommended_procedure": procedure,
            "status": "Pending Review",
        })

    for r in rec.itertuples(index=False):
        if r.difference == 0:
            continue
        if r.site_id not in valid_sites:
            kind = "WRONG_SITE_ID"
        elif r.difference < 0:
            kind = "BOOKED_NOT_IN_USE"
        elif r.is_pending_window:
            continue
        elif r.booked_units > 0:
            kind = "PARTIAL_BOOKING"
        elif (r.site_id, r.equipment_category) in expired_keys:
            kind = "EXPIRED_BOOKING"
        else:
            kind = "UNBOOKED"
        text, procedure = TEMPLATES[kind]
        add(kind, r.site_id, r.equipment_category,
            text.format(site=r.site_id, cat=r.equipment_category, dep=r.deployed_units,
                        bkd=r.booked_units, diff=r.difference),
            procedure, r.difference, r.potential_monthly_exposure_inr)

    for e in check_duplicate_equipment(equipment).itertuples(index=False):
        add("DUPLICATE_EQUIPMENT", e.site_id, e.equipment_category,
            f"{e.site_id} has a repeated {e.equipment_category} entry (equipment ID "
            f"{e.equipment_id}) with the same quantity and deployment date as another record.",
            "Confirm whether this is one asset recorded twice before relying on unit counts.",
            e.quantity, 0)

    for b in check_missing_approval(booking).itertuples(index=False):
        add("MISSING_APPROVAL_REF", b.site_id, b.equipment_category,
            f"Booking {b.booking_id} for {b.site_id} ({b.equipment_category}) "
            f"has no approval reference.",
            "Obtain and file the approval document supporting this booking.", 0, 0)

    return pd.DataFrame(rows)


# ---------- Test run (only when this file is run directly) ----------
if __name__ == "__main__":
    from risk_scoring import score_telecom

    sites, equipment, booking, rates = load_telecom()
    exc = build_telecom_exceptions(sites, equipment, booking, rates)
    print("Total telecom exceptions:", len(exc))
    print("Potential monthly exposure (INR, subject to verification):",
          exc["potential_monthly_exposure_inr"].sum())

    scored = score_telecom(exc)
    print("\nRisk levels:")
    print(scored["risk_level"].value_counts())
    print("\nRisk level by exception type:")
    print(pd.crosstab(scored["exception_type"], scored["risk_level"]))
    