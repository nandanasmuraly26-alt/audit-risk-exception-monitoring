import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from telecom_detection import load_telecom, build_telecom_exceptions
from warehouse_detection import load_warehouse, build_warehouse_exceptions
from risk_scoring import score_telecom, score_warehouse, combine_exceptions
from simulate_batch import simulate_batch

st.set_page_config(page_title="Audit Risk & Exception Monitoring", layout="wide")

if "batches" not in st.session_state:
    st.session_state["batches"] = 0


def detect(n_batches):
    """Run both detectors on the original data plus n simulated batches (in memory only)."""
    sites, equipment, booking, rates = load_telecom()
    products, pos, dispatch, scans, weights = load_warehouse()
    for b in range(1, n_batches + 1):
        nb = simulate_batch(b, sites, equipment, booking, rates, products)
        equipment = pd.concat([equipment, nb["equipment"]], ignore_index=True)
        booking = pd.concat([booking, nb["booking"]], ignore_index=True)
        pos = pd.concat([pos, nb["pos"]], ignore_index=True)
        dispatch = pd.concat([dispatch, nb["dispatch"]], ignore_index=True)
        scans = pd.concat([scans, nb["scans"]], ignore_index=True)
        weights = pd.concat([weights, nb["weights"]], ignore_index=True)
    t_exc = score_telecom(build_telecom_exceptions(sites, equipment, booking, rates))
    w_exc = score_warehouse(build_warehouse_exceptions(products, pos, dispatch, scans, weights))
    totals = {"telecom_records": len(equipment) + len(booking),
              "warehouse_records": len(dispatch) + len(scans) + len(weights)}
    return combine_exceptions(t_exc, w_exc), totals


@st.cache_data
def run_detection(n_batches):
    return detect(n_batches)


n = st.session_state["batches"]
all_exc, totals = run_detection(n)

# Alerts that were not there before the latest batch are "new"
if n > 0:
    prev_exc, _ = run_detection(n - 1)
    seen = set(zip(prev_exc["module"], prev_exc["record_id"], prev_exc["exception_type"]))
    all_exc = all_exc.copy()
    all_exc["is_new"] = [(m, r, t) not in seen for m, r, t in
                         zip(all_exc["module"], all_exc["record_id"], all_exc["exception_type"])]
else:
    all_exc = all_exc.copy()
    all_exc["is_new"] = False
st.title("AI-Powered Audit Risk & Exception Monitoring System")
st.caption("Synthetic data for demonstration. Alerts are indicators for review, "
           "not confirmed findings or proof of misconduct.")
st.markdown("**Simulated monitoring.** The button below simulates a new batch of transactions "
            "arriving. It is not connected to any live system.")
b1, b2 = st.columns([1, 1])
if b1.button("Process new simulated batch"):
    st.session_state["batches"] += 1
    st.rerun()
if b2.button("Reset to original data"):
    st.session_state["batches"] = 0
    st.rerun()

if n > 0:
    new_count = int(all_exc["is_new"].sum())
    st.success(f"Batch {n} processed: {new_count} new alert(s) detected "
               f"({int(((all_exc['is_new']) & (all_exc['risk_level'] == 'High')).sum())} High risk).")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Records analysed", f"{totals['telecom_records'] + totals['warehouse_records']:,}")
c2.metric("Exceptions", f"{len(all_exc):,}")
c3.metric("High risk", int((all_exc["risk_level"] == "High").sum()))
c4.metric("Medium risk", int((all_exc["risk_level"] == "Medium").sum()))
c5.metric("Low risk", int((all_exc["risk_level"] == "Low").sum()))

st.metric("Potential monthly revenue exposure (INR, subject to verification)",
          f"{int(all_exc['exposure_inr'].sum()):,}")

# ---------- Sidebar filters ----------
st.sidebar.header("Filters")
modules = st.sidebar.multiselect("Module", ["Telecom", "Warehouse"],
                                 default=["Telecom", "Warehouse"])
levels = st.sidebar.multiselect("Risk level", ["High", "Medium", "Low"],
                                default=["High", "Medium", "Low"])
types = st.sidebar.multiselect("Exception type", sorted(all_exc["exception_type"].unique()))

view = all_exc[all_exc["module"].isin(modules) & all_exc["risk_level"].isin(levels)]
if types:
    view = view[view["exception_type"].isin(types)]

# ---------- Charts ----------
left, right = st.columns(2)
with left:
    st.subheader("Exceptions by risk level")
    by_level = (view["risk_level"].value_counts()
                .reindex(["High", "Medium", "Low"]).fillna(0).astype(int))
    st.bar_chart(by_level)
with right:
    st.subheader("Exceptions by type")
    st.bar_chart(view["exception_type"].value_counts())

st.subheader("Module summary")
summary = (view.groupby("module")
           .agg(exceptions=("record_id", "count"),
                high=("risk_level", lambda s: int((s == "High").sum())),
                medium=("risk_level", lambda s: int((s == "Medium").sum())),
                low=("risk_level", lambda s: int((s == "Low").sum())),
                exposure_inr=("exposure_inr", "sum"))
           .reset_index())
st.dataframe(summary, use_container_width=True, hide_index=True)

# ---------- Register and download ----------
if n > 0:
    st.subheader("Newly detected alerts (latest batch)")
    new_view = view[view["is_new"]]
    st.dataframe(new_view[["module", "record_id", "exception_type", "risk_level",
                           "risk_score", "explanation"]],
                 use_container_width=True, hide_index=True)
st.subheader(f"Exception register ({len(view):,} shown)")
st.dataframe(
    view[["module", "record_id", "exception_type", "risk_level", "risk_score",
          "explanation", "recommended_procedure", "status"]],
    use_container_width=True, hide_index=True)

st.download_button("Download filtered exceptions (CSV)",
                   view.to_csv(index=False).encode("utf-8"),
                   file_name="exception_report.csv", mime="text/csv")
