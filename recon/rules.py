"""Validation and reconciliation rules.

Every rule returns a list of exception dicts:
    {rule_id, severity, entity, record_id, vendor_id, amount, message}

Severity:
  ERROR    - record is not usable; excluded from reconciliation and aging
  WARNING  - record is usable but needs follow-up by the AP team
"""
from __future__ import annotations

import re

import pandas as pd

AMOUNT_TOLERANCE = 0.01
ALLOWED_CURRENCIES = {"CAD", "USD"}

RULE_CATALOGUE = {
    "DQ-01": ("ERROR", "Required invoice field is missing"),
    "DQ-02": ("ERROR", "Invoice amount must be greater than zero"),
    "DQ-03": ("ERROR", "Due date is before invoice date"),
    "DQ-04": ("ERROR", "Vendor does not exist in vendor master"),
    "DQ-05": ("WARNING", "Open invoice for an inactive vendor"),
    "DQ-06": ("WARNING", "Duplicate invoice (same vendor and invoice number)"),
    "DQ-07": ("ERROR", "Currency is not allowed"),
    "RC-01": ("WARNING", "Payment does not match any invoice"),
    "RC-02": ("WARNING", "Payment amount differs from invoice amount"),
    "RC-03": ("WARNING", "Invoice marked PAID but no payment found"),
    "RC-04": ("WARNING", "Invoice paid more than once"),
    "RC-05": ("WARNING", "Subledger document and GL entry do not agree"),
    "RC-06": ("WARNING", "Payment vendor differs from invoice vendor"),
    "RC-07": ("WARNING", "Invoice still OPEN although a payment exists"),
}


def differs(a: float, b: float) -> bool:
    """True if two money amounts differ by more than the tolerance (compared in cents to avoid float error)."""
    return round(abs(float(a) - float(b)), 2) > AMOUNT_TOLERANCE


def _exc(rule_id, entity, record_id, vendor_id, amount, message):
    severity = RULE_CATALOGUE[rule_id][0]
    return {
        "rule_id": rule_id,
        "severity": severity,
        "entity": entity,
        "record_id": record_id,
        "vendor_id": vendor_id if isinstance(vendor_id, str) else "",
        "amount": None if amount is None or pd.isna(amount) else round(float(amount), 2),
        "message": message,
    }


def normalize_invoice_number(number) -> str:
    """'INV-007781', 'inv 7781' and 'INV7781' are the same invoice number."""
    cleaned = re.sub(r"[^A-Za-z0-9]", "", str(number or "")).upper()
    letters = re.match(r"^[A-Z]*", cleaned).group(0)
    return letters + cleaned[len(letters):].lstrip("0")


# ----------------------------------------------------------------- data quality ----

def dq_required_fields(invoices: pd.DataFrame) -> list[dict]:
    found = []
    for col in ["vendor_id", "invoice_number", "invoice_date", "due_date", "amount", "currency"]:
        for _, r in invoices[invoices[col].isna()].iterrows():
            found.append(_exc("DQ-01", "invoice", r.invoice_id, r.vendor_id, r.amount, f"'{col}' is empty"))
    return found


def dq_positive_amount(invoices: pd.DataFrame) -> list[dict]:
    bad = invoices[invoices["amount"].notna() & (invoices["amount"] <= 0)]
    return [_exc("DQ-02", "invoice", r.invoice_id, r.vendor_id, r.amount, f"amount is {r.amount:.2f}")
            for _, r in bad.iterrows()]


def dq_due_after_invoice_date(invoices: pd.DataFrame) -> list[dict]:
    both = invoices["invoice_date"].notna() & invoices["due_date"].notna()
    bad = invoices[both & (invoices["due_date"] < invoices["invoice_date"])]
    return [_exc("DQ-03", "invoice", r.invoice_id, r.vendor_id, r.amount,
                 f"due {r.due_date.date()} is before invoice date {r.invoice_date.date()}")
            for _, r in bad.iterrows()]


def dq_vendor_exists(invoices: pd.DataFrame, vendors: pd.DataFrame) -> list[dict]:
    known = set(vendors["vendor_id"])
    bad = invoices[invoices["vendor_id"].notna() & ~invoices["vendor_id"].isin(known)]
    return [_exc("DQ-04", "invoice", r.invoice_id, r.vendor_id, r.amount, f"vendor {r.vendor_id} not in master")
            for _, r in bad.iterrows()]


def dq_inactive_vendor(invoices: pd.DataFrame, vendors: pd.DataFrame) -> list[dict]:
    inactive = set(vendors.loc[vendors["status"].str.upper() == "INACTIVE", "vendor_id"])
    bad = invoices[invoices["vendor_id"].isin(inactive) & (invoices["status"] == "OPEN")]
    return [_exc("DQ-05", "invoice", r.invoice_id, r.vendor_id, r.amount,
                 f"vendor {r.vendor_id} is INACTIVE; confirm before paying")
            for _, r in bad.iterrows()]


def dq_duplicate_invoices(invoices: pd.DataFrame) -> list[dict]:
    """Flags every copy after the first (by invoice date, then id). Cancelled invoices are ignored."""
    live = invoices[(invoices["status"] != "CANCELLED") & invoices["invoice_number"].notna()].copy()
    live["_key"] = live["vendor_id"].fillna("") + "|" + live["invoice_number"].map(normalize_invoice_number)
    live = live.sort_values(["invoice_date", "invoice_id"])
    found = []
    for _, group in live.groupby("_key"):
        if len(group) < 2:
            continue
        first = group.iloc[0]
        for _, r in group.iloc[1:].iterrows():
            found.append(_exc("DQ-06", "invoice", r.invoice_id, r.vendor_id, r.amount,
                              f"'{r.invoice_number}' duplicates {first.invoice_id} ('{first.invoice_number}')"))
    return found


def dq_currency(invoices: pd.DataFrame) -> list[dict]:
    bad = invoices[invoices["currency"].notna() & ~invoices["currency"].isin(ALLOWED_CURRENCIES)]
    return [_exc("DQ-07", "invoice", r.invoice_id, r.vendor_id, r.amount, f"currency '{r.currency}'")
            for _, r in bad.iterrows()]


# --------------------------------------------------------------- reconciliation ----

def rc_payments_to_invoices(invoices: pd.DataFrame, payments: pd.DataFrame,
                            all_invoice_ids: set[str]) -> list[dict]:
    """RC-01, RC-02, RC-03, RC-04, RC-06, RC-07: subledger invoices vs payments."""
    found = []
    inv_by_id = invoices.set_index("invoice_id")

    for _, p in payments.iterrows():
        if pd.isna(p.invoice_id) or p.invoice_id not in all_invoice_ids:
            found.append(_exc("RC-01", "payment", p.payment_id, p.vendor_id, p.amount,
                              f"references invoice '{p.invoice_id if isinstance(p.invoice_id, str) else ''}', "
                              "which does not exist"))

    linked = payments[payments["invoice_id"].isin(inv_by_id.index)]
    for invoice_id, group in linked.groupby("invoice_id"):
        inv = inv_by_id.loc[invoice_id]
        if len(group) > 1:
            found.append(_exc("RC-04", "invoice", invoice_id, inv.vendor_id, group["amount"].sum(),
                              f"{len(group)} payments: {', '.join(group['payment_id'])}"))
        for _, p in group.iterrows():
            if p.vendor_id != inv.vendor_id:
                found.append(_exc("RC-06", "payment", p.payment_id, p.vendor_id, p.amount,
                                  f"paid to {p.vendor_id} but invoice {invoice_id} is from {inv.vendor_id}"))
        if len(group) == 1:
            p = group.iloc[0]
            if differs(p.amount, inv.amount):
                found.append(_exc("RC-02", "payment", p.payment_id, p.vendor_id, p.amount,
                                  f"paid {p.amount:.2f} against invoice {invoice_id} for {inv.amount:.2f} "
                                  f"(difference {p.amount - inv.amount:+.2f})"))
        if inv.status == "OPEN":
            found.append(_exc("RC-07", "invoice", invoice_id, inv.vendor_id, inv.amount,
                              f"payment {group.iloc[0].payment_id} exists; status not updated to PAID"))

    paid_ids = set(linked["invoice_id"])
    for _, inv in invoices[(invoices["status"] == "PAID") & ~invoices["invoice_id"].isin(paid_ids)].iterrows():
        found.append(_exc("RC-03", "invoice", inv.invoice_id, inv.vendor_id, inv.amount, "no payment record"))
    return found


def rc_subledger_to_gl(invoices: pd.DataFrame, payments: pd.DataFrame, gl: pd.DataFrame,
                       all_invoice_ids: set[str] | None = None) -> list[dict]:
    """RC-05: every invoice needs a GL credit and every payment a GL debit for the same amount.

    all_invoice_ids: every invoice in the subledger, including ones excluded for data-quality errors,
    so their GL entries are not reported as unknown a second time.
    """
    found = []
    gl_by_ref = gl.groupby("source_ref").agg(debit=("debit", "sum"), credit=("credit", "sum"))
    live = invoices[invoices["status"] != "CANCELLED"]

    for _, inv in live.iterrows():
        if inv.invoice_id not in gl_by_ref.index:
            found.append(_exc("RC-05", "invoice", inv.invoice_id, inv.vendor_id, inv.amount, "not posted to GL"))
        elif differs(gl_by_ref.loc[inv.invoice_id, "credit"], inv.amount):
            found.append(_exc("RC-05", "invoice", inv.invoice_id, inv.vendor_id, inv.amount,
                              f"GL credit {gl_by_ref.loc[inv.invoice_id, 'credit']:.2f} ≠ invoice {inv.amount:.2f}"))
    for _, p in payments.iterrows():
        if p.payment_id not in gl_by_ref.index:
            found.append(_exc("RC-05", "payment", p.payment_id, p.vendor_id, p.amount, "not posted to GL"))
        elif differs(gl_by_ref.loc[p.payment_id, "debit"], p.amount):
            found.append(_exc("RC-05", "payment", p.payment_id, p.vendor_id, p.amount,
                              f"GL debit {gl_by_ref.loc[p.payment_id, 'debit']:.2f} ≠ payment {p.amount:.2f}"))

    known_refs = (all_invoice_ids or set(invoices["invoice_id"])) | set(payments["payment_id"])
    for ref, row in gl_by_ref[~gl_by_ref.index.isin(known_refs)].iterrows():
        found.append(_exc("RC-05", "gl", ref, "", row.credit - row.debit,
                          f"GL entry references '{ref}', which is not in the AP subledger"))
    return found
