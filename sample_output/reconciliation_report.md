# AP Reconciliation Report (as of 2026-11-30)

## Control account
| Measure | Amount |
|---|---:|
| AP subledger open balance | 846,715.69 |
| GL AP control balance | 850,425.56 |
| **Difference (GL - subledger)** | **3,709.87** |

### Reconciling items
| Reference | GL net | Subledger net | Difference |
|---|---:|---:|---:|
| AP-0175 | 16,917.31 | 16,667.31 | 250.00 |
| AP-0185 | 0.00 | 7,606.67 | -7,606.67 |
| AP-8888 | 1,500.00 | 0.00 | 1,500.00 |
| P-0001 | 0.00 | -9,566.54 | 9,566.54 |
| **Explained** | | | **3,709.87** |
| **Unexplained** | | | **0.00** |

Records checked: 211 invoices, 127 payments, 333 GL entries.
Exceptions: **6 errors**, **16 warnings**.

## Exceptions by rule
| Rule | Severity | Description | Count |
|---|---|---|---:|
| DQ-01 | ERROR | Required invoice field is missing | 2 |
| DQ-02 | ERROR | Invoice amount must be greater than zero | 1 |
| DQ-03 | ERROR | Due date is before invoice date | 1 |
| DQ-04 | ERROR | Vendor does not exist in vendor master | 1 |
| DQ-05 | WARNING | Open invoice for an inactive vendor | 1 |
| DQ-06 | WARNING | Duplicate invoice (same vendor and invoice number) | 2 |
| DQ-07 | ERROR | Currency is not allowed | 1 |
| RC-01 | WARNING | Payment does not match any invoice | 2 |
| RC-02 | WARNING | Payment amount differs from invoice amount | 2 |
| RC-03 | WARNING | Invoice marked PAID but no payment found | 2 |
| RC-04 | WARNING | Invoice paid more than once | 1 |
| RC-05 | WARNING | Subledger document and GL entry do not agree | 4 |
| RC-06 | WARNING | Payment vendor differs from invoice vendor | 1 |
| RC-07 | WARNING | Invoice still OPEN although a payment exists | 1 |

## Aging of open invoices
| Bucket | Invoices | Amount | % |
|---|---:|---:|---:|
| Current | 21 | 263,448.62 | 30.8 |
| 1-30 | 20 | 274,160.43 | 32.0 |
| 31-60 | 22 | 223,505.53 | 26.1 |
| 61-90 | 12 | 93,524.37 | 10.9 |
| 90+ | 1 | 1,488.71 | 0.2 |

## Exception detail
| Rule | Record | Vendor | Amount | Detail |
|---|---|---|---:|---|
| DQ-01 | AP-0901 | V2002 | 640.00 | 'invoice_number' is empty |
| DQ-01 | AP-0902 | V2003 |  | 'amount' is empty |
| DQ-02 | AP-0903 | V2004 | -450.00 | amount is -450.00 |
| DQ-03 | AP-0904 | V2005 | 1,200.00 | due 2026-10-31 is before invoice date 2026-11-10 |
| DQ-04 | AP-0905 | V2999 | 300.00 | vendor V2999 not in master |
| DQ-07 | AP-0906 | V2006 | 980.00 | currency 'EUR' |
| DQ-05 | AP-0907 | V2011 | 2,150.00 | vendor V2011 is INACTIVE; confirm before paying |
| DQ-06 | AP-0908 | V2009 | 21,346.11 | 'si 10069' duplicates AP-0069 ('SI-10069') |
| DQ-06 | AP-0909 | V2006 | 19,909.05 | 'inv 10189' duplicates AP-0189 ('INV-10189') |
| RC-01 | P-9001 | V2007 | 5,400.00 | references invoice 'AP-9999', which does not exist |
| RC-01 | P-9002 | V2009 | 760.00 | references invoice '', which does not exist |
| RC-02 | P-0025 | V2004 | 6,056.26 | paid 6056.26 against invoice AP-0043 for 6156.26 (difference -100.00) |
| RC-02 | P-0113 | V2010 | 14,838.91 | paid 14838.91 against invoice AP-0178 for 14838.41 (difference +0.50) |
| RC-03 | AP-0072 | V2012 | 21,134.52 | no payment record |
| RC-03 | AP-0082 | V2012 | 15,482.92 | no payment record |
| RC-04 | AP-0117 | V2005 | 38,006.24 | 2 payments: P-0077, P-9003 |
| RC-05 | AP-0175 | V2010 | 16,667.31 | GL credit 16917.31 ≠ invoice 16667.31 |
| RC-05 | AP-0185 | V2012 | 7,606.67 | not posted to GL |
| RC-05 | AP-8888 |  | 1,500.00 | GL entry references 'AP-8888', which is not in the AP subledger |
| RC-05 | P-0001 | V2006 | 9,566.54 | not posted to GL |
| RC-06 | P-0031 | V2012 | 19,405.59 | paid to V2012 but invoice AP-0051 is from V2009 |
| RC-07 | AP-0079 | V2006 | 23,635.79 | payment P-0049 exists; status not updated to PAID |
