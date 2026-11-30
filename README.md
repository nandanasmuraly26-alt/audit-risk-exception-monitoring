# AI-Powered Audit Risk & Exception Monitoring System

A prototype audit analytics platform in which two modules, **telecom revenue-leakage detection** and **warehouse dispatch monitoring**, feed one common exception register, risk-scored and shown in a dashboard.

> **Data statement:** All datasets used in this project are synthetically generated for demonstration and testing. They do not represent actual company transactions or confidential operational records.

> **Important:** Every alert is an *indicator for human investigation*, not a confirmed finding. The system never concludes that fraud or misconduct has occurred. All alerts start as "Pending Review". Monitoring is **simulated**: there is no live connection to any telecom system, ERP or warehouse management system.

## Overview and business problem

**Telecom revenue leakage.** An organisation bills customers for the equipment it has *booked*. If equipment is physically in use at a site but not booked (or only partly booked), revenue can be missed and records become unreliable. Module A reconciles *deployed* equipment against *booked* equipment and flags the differences for verification.

**Warehouse dispatch control gap.** A barcode scan proves that *a* barcode was scanned. It does not prove that the package contents match what was declared. Module B cross-checks purchase orders, dispatch manifests, barcode scans and package weights, so that mismatches are raised for physical verification.

A difference between two records is not a confirmed loss. Each alert is a lead that an auditor investigates before anything becomes a finding.

## Why this is relevant to Internal Audit and Risk Advisory

- **Exception-based, continuous monitoring.** Controls run over every record, not a sample, and surface only the exceptions.
- **Risk-based prioritisation.** Each alert has a transparent score (High / Medium / Low), so limited review time goes to the most significant items first.
- **Evidence and action built in.** Each alert carries a plain-language explanation and a recommended audit procedure.
- **Human judgement stays in charge.** No alert is treated as proof, and all are marked "Pending Review".
- **Honest testing.** Detectors are tested against an independent answer key, including normal cases that must *not* be flagged, and the results are reported with their limits.

## How it works

```mermaid
flowchart LR
    A["Generate synthetic CSV data"] --> B["data/raw"]
    A --> I["data/ground_truth: answer keys"]
    B --> C["Telecom controls: rules"]
    B --> D["Warehouse controls: rules"]
    B --> E["Isolation Forest on package weights: ML"]
    C --> F["Risk scoring"]
    D --> F
    E --> F
    F --> G["Common exception register"]
    G --> H["Streamlit dashboard and CSV export"]
    I -.->|used only for testing| J["Validation scripts"]
    G -.-> J
```

The detectors read only `data/raw`. The answer keys in `data/ground_truth` are read only by the test scripts.

## Techniques used

- **Rule-based controls (all main detection):** predefined business rules for known control gaps, such as deployed-but-not-booked equipment or an invalid barcode.
- **Machine learning (one component):** an Isolation Forest anomaly model on package-weight patterns. It is unsupervised: it learns what typical packages look like and scores how unusual each one is. It runs **separately** from the rule-based controls, and its alerts are labelled **"ML anomaly"** in the register and dashboard.
- **Template-based explanations:** fixed sentences with the details filled in. **No generative AI or LLM is integrated.**

## Project structure

```
audit_monitor/
    app.py                          Streamlit dashboard
    requirements.txt
    data/
        raw/                        Generated CSVs (the only data the detectors read)
        ground_truth/               Answer keys (used only by test scripts)
    src/
        generate_telecom_data.py    Creates telecom tables and plants test scenarios
        generate_warehouse_data.py  Creates warehouse tables and plants test scenarios
        telecom_detection.py        Telecom reconciliation and exceptions
        warehouse_detection.py      Warehouse rule-based checks and exceptions
        anomaly_model.py            Isolation Forest on package weights
        risk_scoring.py             Transparent points-based risk scoring
        pipeline.py                 Runs every control and builds the register
        simulate_batch.py           Simulated new batches of transactions
    tests/
        validate_detection.py       Rule-based controls vs the answer keys
        evaluate_ml.py              ML model evaluation on an unseen test group
        validate_combined.py        Simulated batches and the combined register
```

## Installation and execution

Developed and run on Python 3.13 on Windows.

```
pip install -r requirements.txt
streamlit run app.py
```

The generated data is already included in `data/`. To regenerate it (fixed random seeds, so the same data is produced) and re-run the tests:

```
python src/generate_telecom_data.py
python src/generate_warehouse_data.py
python tests/validate_detection.py
python tests/evaluate_ml.py
python tests/validate_combined.py
```

Run all commands from the project's main folder.

## Audit logic: what each control checks and why

Every alert gets a plain-language explanation and a recommended procedure. All alerts start as **Pending Review**.

### Module A: Telecom controls

Equipment is compared per **site and equipment category**: units physically deployed (after removing duplicate entries) against units under an **active** booking. A deployment in the last 30 days with no booking is treated as a normal timing difference and is not flagged.

| Control | What is checked | Why it matters to an auditor | Evidence to examine | Action when raised |
|---|---|---|---|---|
| `UNBOOKED` | Equipment is deployed, but there is no active booking for that site and category | Equipment in use but not billed is potential revenue leakage and a record-keeping gap | Deployment records, site visit or photos, booking system, approval history | Confirm the equipment is really in use, then have it booked or documented as exempt |
| `PARTIAL_BOOKING` | Booked units are fewer than deployed units | Part of the equipment is billed and part is not, which understates revenue | Deployment quantity against booking quantity and the booking approval | Check whether an amendment is pending, and book the difference if confirmed |
| `EXPIRED_BOOKING` | Equipment is deployed, but the only booking has expired | Billing may have stopped while the equipment is still in use | Expiry date, renewal requests, the customer's usage | Renew the booking or confirm the equipment was removed |
| `BOOKED_NOT_IN_USE` | Booked units are more than deployed units | Billing for equipment that is not there is a customer-dispute and credibility risk | Site inspection, removal or decommissioning records | Verify physically, then revise or close the booking |
| `WRONG_SITE_ID` | A booking refers to a site ID that does not exist in the site master | Billing is attached to a site that cannot be verified, and the real site may then look unbooked | Booking source document, site master, nearby site IDs | Trace the booking to its source and correct the ID. Also review `UNBOOKED` alerts of the same category |
| `DUPLICATE_EQUIPMENT` | The same site, category, quantity and deployment date appear under different equipment IDs | Double-counted units overstate what is deployed and distort every comparison | The asset register and the creation history of both records | Confirm whether it is one asset recorded twice, and clean the register |
| `MISSING_APPROVAL_REF` | A booking has a blank approval reference | A booking without an approval trail is a control weakness | Approval workflow records and the booking creator | Obtain and file the approval, or escalate if none exists |

**Financial exposure** is the unit difference multiplied by the monthly rate card. It is shown as *potential monthly exposure, subject to verification* and is never a confirmed loss.

### Module B: Warehouse controls (rule-based)

| Control | What is checked | Why it matters to an auditor | Evidence to examine | Action when raised |
|---|---|---|---|---|
| `MISSING_SCAN` | A dispatched package has no barcode scan record | Goods may have left without passing the scan control | Gate and dock logs, CCTV, the dispatch manifest | Physically verify the package contents against the manifest |
| `DUPLICATE_SCAN` | The same package was scanned more than once | Could be a harmless re-scan, or a barcode being reused on another package | Scan timestamps and locations, operator IDs | Establish why it was rescanned, and check the second scan's context |
| `INVALID_BARCODE` | The barcode's check digit fails the EAN-13 test, so it cannot belong to a valid product | A label that cannot be valid should not pass a control | The physical label, the scanner log, the product master | Inspect the package and compare the label with the manifest |
| `BARCODE_PRODUCT_MISMATCH` | The scanned barcode is valid but belongs to a different product than the one declared | A successful scan does not prove the contents match the declaration. This is the control gap behind the "barcode scanned, contents differ" case | Manifest, product master, physical contents | Open the package and verify the contents against the manifest |
| `QUANTITY_OVER_APPROVAL` | Declared quantity is above the quantity approved on the purchase order | Goods may be dispatched beyond the approved authority | The PO, any amendment, the approval record | Obtain the supporting approval, or hold the shipment |
| `VALUE_UNDER_DECLARED` | Declared value is more than 10% below quantity multiplied by unit value | Under-declared value can affect insurance, tax or export documentation, and can hide the real value of the goods | Invoice, price list, manifest | Reconcile the declared value with the invoice and the price list |
| `WEIGHT_ANOMALY` | Package weight is more than 15% **and** more than 0.3 kg from the expected weight | A large weight difference can mean missing, extra or substituted items | Re-weighing, packing list, contents | Re-weigh and inspect. Ordinary packaging variation is deliberately not flagged |
| `AFTER_HOURS_SCAN` | The first scan was between 22:00 and 05:59 | Dispatch outside normal hours has less supervision | Shift rosters, authorisation records, access logs | Check who authorised the dispatch. Late-shift scans (19:00 to 21:59) are not flagged |

**Declared value affects risk, not detection.** High-value packages score higher in the risk model. A high-value item dispatched with the barcode of a cheap product is caught by `BARCODE_PRODUCT_MISMATCH` and scores High because of its value.

### Not implemented, to avoid overstating the project

- No control for **duplicate booking records**. The duplicate control checks duplicate *equipment* entries.
- No separate check that the **product on a dispatch matches the product on its purchase order**. Dispatch quantity is checked against the PO, and the scanned product is checked against the declared product.
- No standalone **suspicious high-value pattern** control. High value raises the risk score instead.
- No image-based package inspection.

## Dashboard

Run with `streamlit run app.py`. The dashboard shows:

- Source records analysed (rows across the source tables, not a count of transactions), total exceptions, and High / Medium / Low counts
- **Rule-based versus ML anomaly** alert counts, and a chart of each module's alerts by detection method
- Filters for module, detection method, risk level and exception type
- The full exception register, with a CSV download of whatever is currently filtered
- An alert-detail panel showing why an alert was raised and the recommended audit procedure
- A **Process new simulated batch** button that adds new simulated records, re-runs every control, and highlights the newly detected alerts

A banner on the page states that every alert needs human investigation.

### Screenshots

All screenshots are taken from the running dashboard on the synthetic data.

**Overview.** Headline counts, the human-investigation banner, and rule-based versus ML alert totals (original data, before any simulated batch).

![Dashboard overview](docs/screenshots/01_overview.png)

**Rule-based versus ML alerts by module.** Telecom alerts are all rule-based. Warehouse alerts include the 65 ML anomaly alerts, shown as the lighter band.

![Module-wise alerts and summary table](docs/screenshots/02_charts.png)

**An ML alert explained.** The alert names the two package-weight measures on which it looks most unusual, and carries a caution that it is a statistical signal and not evidence of a problem.

![ML alert detail](docs/screenshots/03_ml_alert_detail.png)

**Simulated batch.** After processing one simulated batch, 24 new alerts are detected and highlighted (this is simulated data, not a live feed).

![Simulated batch processed](docs/screenshots/04_simulated_batch.png)

## Datasets and how they connect

All data is generated by the scripts in `src/` with fixed random seeds, so the same data is produced every time. All names, IDs, sites, vendors and products are fictional.

**Telecom (Module A)**

| File | Rows | Purpose |
|---|---|---|
| `site_master.csv` | 1,200 | Master list of sites (circle, location, category, status, vendor) |
| `equipment_utilisation.csv` | 6,501 | What is physically deployed at each site |
| `equipment_booking.csv` | 6,351 | What is booked and billed, with status and approval reference |
| `rate_card.csv` | 7 | Monthly rate per equipment category, used for exposure |

Utilisation and booking are matched on `site_id` + `equipment_category`. Every `site_id` should exist in `site_master`, and a booking that points to a missing site is itself an exception.

**Warehouse (Module B)**

| File | Rows | Purpose |
|---|---|---|
| `product_master.csv` | 70 | Products with barcode (valid EAN-13), unit value and expected weight |
| `purchase_orders.csv` | 1,400 | Ordered and approved quantities and approval status |
| `dispatch_manifest.csv` | 1,295 | What was declared as dispatched, one product line per package |
| `barcode_scans.csv` | 1,290 | Scans at the gate, linked by `package_id` |
| `package_weights.csv` | 1,295 | Expected and actual weight per package, linked by `package_id` |

The manifest links to purchase orders by `po_number`, and to products by `product_id`. Scans and weights link to the manifest by `package_id`. A scanned barcode is checked against `product_master.barcode`.

**Answer keys (test use only):** `data/ground_truth/ground_truth_telecom.csv` (570 rows) and `ground_truth_warehouse.csv` (420 rows) list the scenarios planted in the data, including **normal look-alikes that must not be flagged** (pending approvals, packaging variation, late-shift scans). The detectors and the model never read them.

## Risk scoring

Each alert gets a transparent points score. It is not a statistical model.

| Component | Telecom | Warehouse |
|---|---|---|
| Base points by alert type | 40 `UNBOOKED`, 35 `EXPIRED_BOOKING`, 30 `PARTIAL_BOOKING` and `WRONG_SITE_ID`, 25 `BOOKED_NOT_IN_USE`, 20 `DUPLICATE_EQUIPMENT` and `MISSING_APPROVAL_REF` | 40 `BARCODE_PRODUCT_MISMATCH`, 35 `MISSING_SCAN`, 30 `INVALID_BARCODE`, `WEIGHT_ANOMALY` and `VALUE_UNDER_DECLARED`, 25 `QUANTITY_OVER_APPROVAL`, 20 `AFTER_HOURS_SCAN`, `DUPLICATE_SCAN` and `ML_WEIGHT_ANOMALY` |
| Financial size | +30 if potential monthly exposure is INR 50,000 or more, +20 if 20,000 or more, +10 if 5,000 or more | The same bands, applied to the declared dispatch value |
| Other | +10 if the unit difference is 3 or more | +10 if the destination is an export market |

**Levels:** 60 or more is **High**, 35 to 59 is **Medium**, below 35 is **Low**.

The point values and bands are judgement calls an auditor could weight differently. The ML alert gets a lower base (20) than the rule-based weight alert (30) because it is an unverified statistical signal.

## Machine-learning component: Isolation Forest on package weights

**What it does.** The model looks at four numbers per package: weight difference (%), weight difference (kg), declared quantity and expected weight. It is **unsupervised**, meaning it is never told which packages are problems. It learns what typical packages look like, then scores how unusual each package is. It is configured to flag roughly the most unusual 5% (`contamination = 0.05`), a review-budget setting chosen in advance and not tuned against the answer key.

**How it is kept separate and honest.**

- It lives in its own file (`src/anomaly_model.py`) and its alerts are labelled **ML anomaly**, with the type `ML_WEIGHT_ANOMALY`.
- It learns from the original packages only. New simulated packages are scored without being used for training.
- It never reads the answer key. The key is read only by the test scripts, after scoring.
- Each alert explains itself by naming the two numbers on which the package looks most unusual, compared with baseline packages. This is a description of why the model found the package unusual, not proof of a problem.

**Results (synthetic data, small samples):**

| Test | Result |
|---|---|
| First test, 389 unseen packages, 12 planted weight anomalies (15 to 45% off, heavier or lighter) | ML flagged 6 of 12. The existing weight rule flagged 9 of 12. ML found none that the rule missed. 3 were missed by both |
| Same test, normal packages | ML flagged 4 of 24 packaging look-alikes (8 to 12% off, which is normal) and 9 of 267 packages with no planted problem |
| 5 simulated batches, 200 new packages, 15 planted weight anomalies | ML and the rule each flagged 15 of 15. ML flagged 1 of 147 normal packages |
| Combined register after those batches | 1,009 alerts: 928 rule-based and 81 ML. 36 of the 81 ML alerts were on packages with no rule-based alert |

**How to read this.** The model catches large weight deviations, but on this data it found nothing the existing rule missed, and it flags some ordinary packages. In the simulated batches every weight problem was the same (about 35% heavy), so that test is easy. The model is useful as a *review-prioritisation signal*, not as a replacement for the rule. These are results on small synthetic samples, so they say nothing about real-world accuracy.

## Validation

**Rule-based controls, original data** (`tests/validate_detection.py`):

- Telecom: 510 of 510 planted exceptions flagged, 0 of 60 normal look-alikes flagged
- Warehouse: 313 of 320 planted exceptions flagged, 0 of 100 normal look-alikes flagged
- Combined: **823 of 830 planted exceptions flagged, 0 of 160 normal look-alikes flagged**

**False negatives:** 7 planted weight anomalies were missed. All are light packages that were more than 15% off but less than 0.3 kg off, so the rule's 0.3 kg minimum let them through. The minimum protects small packages from false alarms and creates this blind spot.

**Alert-type note:** all 30 planted wrong-site bookings were detected, but under `UNBOOKED` on the real site, not as `WRONG_SITE_ID`. The same underlying issue also produces a `WRONG_SITE_ID` alert on the fake ID.

**Simulated batches** (`tests/validate_combined.py`, 5 batches, 200 new packages): every planted warehouse scenario was detected with the right alert type, and 0 of 147 normal packages were wrongly flagged by the rules. For telecom, the 22 planted unbooked or partial records produced 22 new alerts, and the 9 pending-approval look-alikes produced none.

**Detecting planted problems is not the same as audit effectiveness.** The data, the planted problems and the detection rules were all written by the same person, and some thresholds (such as the 15% weight limit) were chosen after looking at the same synthetic data. High scores therefore show that the code implements the intended rules and that the false-positive protections work. They do not show how the system would perform on real company data, which has unplanned, messier problems. A real deployment would need calibration on real data, review of false positives with the process owner, and ongoing monitoring.

## Assumptions and limitations

- All data is synthetic. Monitoring is simulated, with no live integrations.
- One product line per package (simplification).
- A booking under a wrong site ID is reported twice (on the fake ID and as `UNBOOKED` on the real site), which inflates the telecom alert count and exposure.
- Warehouse exposure is not expressed as monthly revenue, so the dashboard exposure figure is telecom only.
- "Source records analysed" counts rows across tables, not transactions.
- Thresholds, point values and risk bands are judgement calls.
- The ML model sees only package weight, flags a fixed share of packages by design, and was tested on small synthetic samples.
- Explanations are templates. No LLM is integrated.
- Alerts need human review before becoming audit findings.

## Future enhancements

- Calibrate thresholds and the ML review budget on real data, with process-owner feedback on false positives
- Link a wrong-site booking to its likely real site, to avoid double reporting
- Extend anomaly detection beyond package weight, for example dispatch timing and value patterns
- LLM-generated explanations
- Image-based package inspection
- Connection to real ERP / WMS data, and a case-management workflow

## About

Concept, design and requirements by Nandana S Muraly, drawing on my operational monitoring experience in telecom infrastructure, where I identified unbooked equipment across about 1,500 sites. Built using Claude (AI assistant) as a development tool. I reviewed, ran and validated each stage against an independent answer key.
