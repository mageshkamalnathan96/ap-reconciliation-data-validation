# Data Validation Test Plan: AP Reconciliation Toolkit

## 1. Purpose
Confirm that the reconciliation rules find every real problem in the AP extracts and raise no false alarms,
before the toolkit is used for month-end close.

## 2. Scope
| In scope | Out of scope |
|---|---|
| Invoice data-quality rules (DQ-01 to DQ-07) | Source system (ERP) fixes |
| Subledger vs payments reconciliation (RC-01 to RC-04, RC-06, RC-07) | Bank statement reconciliation |
| Subledger vs GL control account (RC-05) and the reconciling-items breakdown | Foreign exchange revaluation |
| Aging buckets and totals | Approval workflow |
| CLI behaviour: exit codes, missing files, missing columns | |

## 3. Approach
1. **Unit tests per rule** (`tests/test_rules.py`): the smallest data that proves each rule fires, plus a
   clean case that proves it does not over-report.
2. **Boundary value analysis:** amount tolerance (0.01 vs 0.02), amount > 0 (0.00, -0.01, 0.01), due date
   equal to invoice date, aging limits (0/1, 30/31, 60/61, 90/91 days).
3. **Planted-defect testing** (`tests/test_pipeline.py`): `data/generate_data.py` creates 211 invoices,
   127 payments and 333 GL entries, and plants 22 known defects. The test requires:
   - **Recall = 100%:** every planted defect is reported.
   - **Precision = 100%:** nothing else is reported.
4. **Control total checks:** aging buckets add up to the open invoice total; the GL difference is fully
   explained by reconciling items (unexplained = 0.00).
5. **Negative tests:** missing input folder (exit code 2), missing column (stops with SchemaError).

## 4. Entry and exit criteria
**Entry:** the four extracts are present with the required columns.
**Exit:** all tests pass; unexplained GL difference is 0.00 or explained in writing; every ERROR record
is assigned to an owner.

## 5. Defects found during testing
| ID | Found by | Description | Fix |
|---|---|---|---|
| D-01 | Planted-defect test | GL entries for invoices already excluded for data-quality errors were reported again as "unknown reference" (6 false positives) | Pass all subledger invoice IDs to the GL check |
| D-02 | Boundary test (100.01 vs 100.00) | Floating-point error made a 1-cent difference look larger than the 1-cent tolerance | Compare money in rounded cents |

## 6. Roles
| Role | Responsibility |
|---|---|
| AP Analyst | Investigates and clears exceptions |
| GL Accountant | Clears RC-05 reconciling items |
| QA (author) | Maintains rules and tests |
| AP Manager | Signs off the month-end reconciliation |
