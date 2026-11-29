import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from pipeline import run_pipeline

st.set_page_config(page_title="Audit Risk & Exception Monitoring", layout="wide")

if "batches" not in st.session_state:
    st.session_state["batches"] = 0


@st.cache_data
def run_detection(n_batches):
    return run_pipeline(n_batches)


n = st.session_state["batches"]
register, totals = run_detection(n)
register = register.copy()

# Alerts that were not there before the latest batch are "new"
if n > 0:
    prev, _ = run_detection(n - 1)
    seen = set(zip(prev["module"], prev["record_id"], prev["exception_type"]))
    register["is_new"] = [(m, r, t) not in seen for m, r, t in
                          zip(register["module"], register["record_id"], register["exception_type"])]
else:
    register["is_new"] = False

# ---------- Header ----------
st.title("AI-Powered Audit Risk & Exception Monitoring System")
st.caption("Synthetic data for demonstration. Not actual company records.")
st.info("Every alert below is an indicator for human investigation. It is not a confirmed "
        "finding, and it is not proof of error, fraud or misconduct.")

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
    new_count = int(register["is_new"].sum())
    new_high = int((register["is_new"] & (register["risk_level"] == "High")).sum())
    st.success(f"Batch {n} processed: {new_count} new alert(s) detected ({new_high} High risk).")

# ---------- Headline numbers ----------
rule_n = int((register["detection_method"] == "Rule-based").sum())
ml_n = int((register["detection_method"] == "ML anomaly").sum())
telecom_exposure = int(register.loc[register["module"] == "Telecom", "exposure_inr"].sum())

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Source records analysed", f"{totals['telecom_records'] + totals['warehouse_records']:,}",
          help="Rows across the source tables (equipment, bookings, dispatches, scans, weights). "
               "Not a count of transactions.")
c2.metric("Total exceptions", f"{len(register):,}")
c3.metric("High risk", int((register["risk_level"] == "High").sum()))
c4.metric("Medium risk", int((register["risk_level"] == "Medium").sum()))
c5.metric("Low risk", int((register["risk_level"] == "Low").sum()))

d1, d2, d3 = st.columns(3)
d1.metric("Rule-based alerts", rule_n)
d2.metric("ML anomaly alerts", ml_n,
          help="Isolation Forest on package weights. A statistical second opinion, not a control.")
d3.metric("Telecom potential monthly exposure (INR, subject to verification)", f"{telecom_exposure:,}")

# ---------- Sidebar filters ----------
st.sidebar.header("Filters")
modules = st.sidebar.multiselect("Module", ["Telecom", "Warehouse"], default=["Telecom", "Warehouse"])
methods = st.sidebar.multiselect("Detection method", ["Rule-based", "ML anomaly"],
                                 default=["Rule-based", "ML anomaly"])
levels = st.sidebar.multiselect("Risk level", ["High", "Medium", "Low"], default=["High", "Medium", "Low"])
types = st.sidebar.multiselect("Exception type", sorted(register["exception_type"].unique()))

view = register[register["module"].isin(modules)
                & register["detection_method"].isin(methods)
                & register["risk_level"].isin(levels)]
if types:
    view = view[view["exception_type"].isin(types)]
view = view.reset_index(drop=True)

# ---------- Charts ----------
left, right = st.columns(2)
with left:
    st.subheader("Exceptions by risk level")
    by_level = (view["risk_level"].value_counts()
                .reindex(["High", "Medium", "Low"]).fillna(0).astype(int))
    st.bar_chart(by_level)
with right:
    st.subheader("Exceptions by type")
    st.bar_chart(view["exception_type"].value_counts(), horizontal=True)

st.subheader("Module-wise alerts: rule-based versus ML")
if len(view):
    st.bar_chart(pd.crosstab(view["module"], view["detection_method"]))
else:
    st.write("No alerts match the current filters.")

summary = (view.groupby("module")
           .agg(exceptions=("record_id", "count"),
                rule_based=("detection_method", lambda s: int((s == "Rule-based").sum())),
                ml_anomaly=("detection_method", lambda s: int((s == "ML anomaly").sum())),
                high=("risk_level", lambda s: int((s == "High").sum())),
                medium=("risk_level", lambda s: int((s == "Medium").sum())),
                low=("risk_level", lambda s: int((s == "Low").sum())),
                telecom_exposure_inr=("exposure_inr", "sum"))
           .reset_index())
st.dataframe(summary, use_container_width=True, hide_index=True)

# ---------- New alerts ----------
if n > 0:
    st.subheader("Newly detected alerts (latest batch)")
    new_view = view[view["is_new"]]
    st.dataframe(new_view[["module", "record_id", "exception_type", "detection_method",
                           "risk_level", "risk_score", "explanation"]],
                 use_container_width=True, hide_index=True)

# ---------- Register ----------
st.subheader(f"Exception register ({len(view):,} shown)")
st.dataframe(
    view[["module", "record_id", "exception_type", "detection_method", "risk_level",
          "risk_score", "explanation", "recommended_procedure", "status"]],
    use_container_width=True, hide_index=True)

st.download_button("Download filtered exceptions (CSV)",
                   view.to_csv(index=False).encode("utf-8"),
                   file_name="exception_report.csv", mime="text/csv")

# ---------- Alert detail ----------
st.subheader("Alert detail and recommended audit procedure")
if len(view):
    labels = (view["record_id"] + "  |  " + view["exception_type"]).tolist()
    pick = st.selectbox("Select an alert", options=list(range(len(view))),
                        format_func=lambda i: labels[i])
    row = view.iloc[pick]
    st.markdown(f"**{row['exception_type']}** ({row['detection_method']}) | "
                f"Risk: **{row['risk_level']}** (score {row['risk_score']}) | "
                f"Status: {row['status']}")
    st.markdown(f"**Why it was flagged:** {row['explanation']}")
    st.markdown(f"**Recommended audit procedure:** {row['recommended_procedure']}")
    if row["detection_method"] == "ML anomaly":
        st.caption("This alert comes from a statistical model that looks only at package weight. "
                   "It means the package looks unusual compared with typical packages. It does not "
                   "mean anything is wrong. In my testing the model flagged some normal packages.")
else:
    st.write("No alerts match the current filters.")