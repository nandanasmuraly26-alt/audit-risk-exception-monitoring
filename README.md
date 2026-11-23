# AI-Powered Audit Risk & Exception Monitoring System

A prototype audit analytics platform with two modules that feed one common exception register:

- **Module A: Telecom Revenue Leakage Detection.** Reconciles equipment actually deployed at sites against equipment booked for billing, and flags potential unbilled equipment for verification.
- **Module B: Warehouse Audit & Suspicious Dispatch Detection.** Cross-checks purchase orders, dispatch manifests, barcode scans and package weights to flag mismatches for physical verification.

> **Data statement:** All datasets used in this project are synthetically generated for demonstration and testing. They do not represent actual company transactions or confidential operational records.

> **Important:** Every alert is an *indicator for review*, not a confirmed finding. The system never concludes that fraud or misconduct has occurred. All exceptions start as "Pending Review" and need human verification. Monitoring is **simulated**: there is no live connection to any telecom system, ERP or warehouse management system.

## What it does

- Generates realistic, connected synthetic datasets (11 tables) with planted exception scenarios, normal look-alikes and a separate answer key.
- Detects exceptions using transparent, rule-based controls.
- Scores each exception with an explainable points system (High / Medium / Low).
- Shows everything in a Streamlit dashboard with filters, charts and a CSV download.
- Simulates new batches of transactions arriving and highlights the newly detected alerts.
- Validates the detectors against the answer key, which the detectors never see.

## How to run

```
pip install -r requirements.txt
python src/generate_telecom_data.py
python src/generate_warehouse_data.py
python tests/validate_detection.py
streamlit run app.py
```

## Project structure

```
audit_monitor/
├── app.py                      Streamlit dashboard
├── requirements.txt
├── data/
│   ├── raw/                    Generated CSVs (the only data the detectors see)
│   └── ground_truth/           Answer keys (used only for testing)
├── src/
│   ├── generate_telecom_data.py
│   ├── generate_warehouse_data.py
│   ├── telecom_detection.py
│   ├── warehouse_detection.py
│   ├── risk_scoring.py
│   └── simulate_batch.py
└── tests/
    └── validate_detection.py
```

## How it works

**Data flow:** generate CSVs, load them, run detection rules, score risk, combine into one exception register, display in the dashboard.

### Module A: Telecom
Deployed units per site and equipment category (duplicates removed first) are compared with active booked units. A positive difference is flagged as potential unbooked equipment. A deployment in the last 30 days with no booking is treated as a normal timing difference and is **not** flagged.

Exception types: `UNBOOKED`, `PARTIAL_BOOKING`, `BOOKED_NOT_IN_USE`, `EXPIRED_BOOKING`, `WRONG_SITE_ID`, `DUPLICATE_EQUIPMENT`, `MISSING_APPROVAL_REF`.

Financial exposure = unit difference x monthly rate card. It is labelled **"potential monthly exposure, subject to verification"**, never a confirmed loss.

### Module B: Warehouse
Exception types: `MISSING_SCAN`, `DUPLICATE_SCAN`, `INVALID_BARCODE` (EAN-13 check digit fails), `BARCODE_PRODUCT_MISMATCH`, `QUANTITY_OVER_APPROVAL`, `VALUE_UNDER_DECLARED`, `WEIGHT_ANOMALY`, `AFTER_HOURS_SCAN`.

Key thresholds (judgement calls, not scientific facts):
- Weight anomaly: more than 15% **and** more than 0.3 kg from expected. Normal packaging variation (about 8 to 12%) is not flagged.
- After-hours: scans between 22:00 and 05:59. Late-shift scans (19:00 to 21:59) are not flagged.
- Value under-declared: more than 10% below quantity x unit value.

### Risk scoring
Transparent points: base points by exception type, plus points for financial size (telecom exposure or declared dispatch value), plus small extras (large unit gap, export destination). Score 60 or more is High, 35 to 59 is Medium, below 35 is Low. The point values are assumptions an auditor could weight differently.

## Techniques used
- **Rule-based exception detection:** all current detection. These are predefined business rules, not machine learning.
- **Template-based explanations:** fixed sentences with the details filled in. **No generative AI or LLM is integrated.**
- **Machine learning / statistical anomaly detection:** not implemented in this version (planned enhancement).

## Validation
`tests/validate_detection.py` compares detector output with the answer key. On the original synthetic data:
- Telecom: 510 of 510 planted exceptions flagged; 0 of 60 normal look-alikes flagged.
- Warehouse: 313 of 320 planted exceptions flagged; 0 of 100 normal look-alikes flagged. The 7 misses are all weight anomalies on light packages, caused by the 0.3 kg minimum.

**These scores are not real-world accuracy.** The data and the rules were both written by the same person for known scenarios, so a high score is expected. It shows the code implements the intended rules and the false-positive protections work. It does not show how the system would perform on real company data.

## Assumptions and limitations
- All data is synthetic. Monitoring is simulated; there are no live integrations.
- One product line per package (simplification).
- A booking under a wrong site ID is reported twice: as `WRONG_SITE_ID` on the fake ID and as `UNBOOKED` on the real site.
- Warehouse exposure is not expressed as monthly revenue, so the dashboard exposure figure is telecom only.
- Thresholds are judgement calls and would need calibration on real data.
- Alerts need human review before becoming audit findings.

## Future enhancements
Isolation Forest anomaly detection on package weights, LLM-generated explanations, image-based package inspection, connection to real ERP/WMS data, and a case-management workflow.

## About
Concept, design and requirements by Nandana S Muraly, drawing on my operational monitoring experience in telecom infrastructure. Built using Claude (AI assistant) as a development tool. I reviewed, ran and validated each stage against an independent answer key.
