"""Load the four AP extracts into pandas DataFrames with consistent types."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

FILES = {
    "vendors": "vendor_master.csv",
    "invoices": "ap_invoices.csv",
    "payments": "payments.csv",
    "gl": "gl_ap_control.csv",
}

REQUIRED_COLUMNS = {
    "vendors": ["vendor_id", "vendor_name", "status", "payment_terms_days"],
    "invoices": ["invoice_id", "vendor_id", "invoice_number", "invoice_date", "due_date",
                 "amount", "currency", "status", "po_number"],
    "payments": ["payment_id", "vendor_id", "invoice_id", "payment_date", "amount", "method"],
    "gl": ["je_id", "posting_date", "source_ref", "debit", "credit"],
}


class SchemaError(ValueError):
    """Raised when an extract is missing columns, so the run stops before producing wrong results."""


def load(input_dir: str | Path) -> dict[str, pd.DataFrame]:
    input_dir = Path(input_dir)
    data = {}
    for key, filename in FILES.items():
        path = input_dir / filename
        if not path.exists():
            raise FileNotFoundError(f"Missing extract: {path}")
        df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])
        missing = [c for c in REQUIRED_COLUMNS[key] if c not in df.columns]
        if missing:
            raise SchemaError(f"{filename} is missing columns: {missing}")
        data[key] = df

    for col in ("invoice_date", "due_date"):
        data["invoices"][col] = pd.to_datetime(data["invoices"][col], errors="coerce")
    data["invoices"]["amount"] = pd.to_numeric(data["invoices"]["amount"], errors="coerce")
    data["payments"]["payment_date"] = pd.to_datetime(data["payments"]["payment_date"], errors="coerce")
    data["payments"]["amount"] = pd.to_numeric(data["payments"]["amount"], errors="coerce")
    data["gl"]["posting_date"] = pd.to_datetime(data["gl"]["posting_date"], errors="coerce")
    for col in ("debit", "credit"):
        data["gl"][col] = pd.to_numeric(data["gl"][col], errors="coerce").fillna(0.0)
    data["vendors"]["payment_terms_days"] = pd.to_numeric(data["vendors"]["payment_terms_days"], errors="coerce")
    return data
