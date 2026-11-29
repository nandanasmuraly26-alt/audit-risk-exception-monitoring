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
├── app.py                        Streamlit dashboard
├── requirements.txt
├── data/
│   ├── raw/                      Generated CSVs (the only data the detectors read)
│   └── ground_truth/             Answer keys (used only by test scripts)
├── src/
│   ├──