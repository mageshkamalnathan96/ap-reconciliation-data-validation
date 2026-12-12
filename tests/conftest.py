import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def make_invoices(rows):
    df = pd.DataFrame(rows)
    defaults = {"invoice_number": "INV-1", "invoice_date": "2026-11-01", "due_date": "2026-12-01",
                "amount": 100.0, "currency": "CAD", "status": "OPEN", "po_number": "PO-1", "vendor_id": "V1"}
    for col, value in defaults.items():
        if col not in df.columns:
            df[col] = value
    for col in ("invoice_date", "due_date"):
        df[col] = pd.to_datetime(df[col], errors="coerce")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    return df


def make_payments(rows):
    df = pd.DataFrame(rows, columns=["payment_id", "vendor_id", "invoice_id", "payment_date", "amount", "method"])
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    return df


@pytest.fixture()
def vendors():
    return pd.DataFrame([
        {"vendor_id": "V1", "vendor_name": "Vendor One", "status": "ACTIVE", "payment_terms_days": 30},
        {"vendor_id": "V2", "vendor_name": "Vendor Two", "status": "ACTIVE", "payment_terms_days": 30},
        {"vendor_id": "V9", "vendor_name": "Closed Vendor", "status": "INACTIVE", "payment_terms_days": 30},
    ])


def rule_ids(found):
    return [e["rule_id"] for e in found]
