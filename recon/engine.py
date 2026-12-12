"""Runs all rules, builds the aging report and the GL control-account reconciliation."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from recon import rules

AGING_BUCKETS = ["Current", "1-30", "31-60", "61-90", "90+"]


def aging_bucket(days_past_due: int) -> str:
    if days_past_due <= 0:
        return "Current"
    if days_past_due <= 30:
        return "1-30"
    if days_past_due <= 60:
        return "31-60"
    if days_past_due <= 90:
        return "61-90"
    return "90+"


@dataclass
class ReconResult:
    as_of: date
    exceptions: pd.DataFrame
    aging_detail: pd.DataFrame
    aging_summary: pd.DataFrame
    aging_by_vendor: pd.DataFrame
    balances: dict
    counts: dict = field(default_factory=dict)


def run(data: dict[str, pd.DataFrame], as_of: date) -> ReconResult:
    invoices, payments, gl, vendors = data["invoices"], data["payments"], data["gl"], data["vendors"]

    found: list[dict] = []
    found += rules.dq_required_fields(invoices)
    found += rules.dq_positive_amount(invoices)
    found += rules.dq_due_after_invoice_date(invoices)
    found += rules.dq_vendor_exists(invoices, vendors)
    found += rules.dq_currency(invoices)
    found += rules.dq_inactive_vendor(invoices, vendors)
    found += rules.dq_duplicate_invoices(invoices)

    # Records with ERROR-level problems are reported but kept out of reconciliation and aging
    error_ids = {e["record_id"] for e in found if e["severity"] == "ERROR"}
    valid = invoices[~invoices["invoice_id"].isin(error_ids)]

    found += rules.rc_payments_to_invoices(valid, payments, set(invoices["invoice_id"]))
    found += rules.rc_subledger_to_gl(valid, payments, gl, set(invoices["invoice_id"]))

    exceptions = pd.DataFrame(found, columns=["rule_id", "severity", "entity", "record_id",
                                              "vendor_id", "amount", "message"])
    exceptions["description"] = exceptions["rule_id"].map(lambda r: rules.RULE_CATALOGUE[r][1])
    exceptions = exceptions.sort_values(["severity", "rule_id", "record_id"]).reset_index(drop=True)

    # ----- aging of open, valid invoices -----
    open_inv = valid[valid["status"] == "OPEN"].copy()
    as_of_ts = pd.Timestamp(as_of)
    open_inv["days_past_due"] = (as_of_ts - open_inv["due_date"]).dt.days
    open_inv["bucket"] = open_inv["days_past_due"].map(aging_bucket)
    aging_detail = open_inv[["invoice_id", "vendor_id", "invoice_number", "invoice_date", "due_date",
                             "amount", "days_past_due", "bucket"]].sort_values("days_past_due", ascending=False)

    summary = (aging_detail.groupby("bucket")["amount"].agg(["count", "sum"])
               .reindex(AGING_BUCKETS, fill_value=0).reset_index())
    summary.columns = ["bucket", "invoice_count", "amount"]
    summary["amount"] = summary["amount"].round(2)
    total = summary["amount"].sum()
    summary["percent"] = (summary["amount"] / total * 100).round(1) if total else 0.0

    by_vendor = (aging_detail.pivot_table(index="vendor_id", columns="bucket", values="amount",
                                          aggfunc="sum", fill_value=0)
                 .reindex(columns=AGING_BUCKETS, fill_value=0))
    by_vendor["Total"] = by_vendor.sum(axis=1)
    by_vendor = by_vendor.round(2).sort_values("Total", ascending=False).reset_index()

    # ----- control account reconciliation -----
    live = invoices[(invoices["status"] != "CANCELLED") & invoices["amount"].notna()]
    subledger_balance = round(live["amount"].sum() - payments["amount"].sum(), 2)
    gl_balance = round(gl["credit"].sum() - gl["debit"].sum(), 2)
    # Reconciling items: every document whose GL net amount differs from its subledger amount
    sub_net = pd.concat([
        live.set_index("invoice_id")["amount"],
        -payments.groupby("payment_id")["amount"].sum(),
    ]).groupby(level=0).sum()
    gl_net = (gl["credit"] - gl["debit"]).groupby(gl["source_ref"]).sum()
    diff = gl_net.reindex(gl_net.index.union(sub_net.index), fill_value=0) \
        - sub_net.reindex(gl_net.index.union(sub_net.index), fill_value=0)
    diff = diff.round(2)
    diff = diff[diff.abs() > rules.AMOUNT_TOLERANCE]
    reconciling_items = [
        {"reference": ref, "gl_net": round(float(gl_net.get(ref, 0.0)), 2),
         "subledger_net": round(float(sub_net.get(ref, 0.0)), 2), "difference": float(d)}
        for ref, d in diff.items()
    ]
    explained = round(float(diff.sum()), 2)

    balances = {
        "reconciling_items": reconciling_items,
        "explained_difference": explained,
        "unexplained_difference": round(gl_balance - subledger_balance - explained, 2),
        "subledger_open_balance": subledger_balance,
        "gl_control_balance": gl_balance,
        "difference": round(gl_balance - subledger_balance, 2),
        "open_invoice_total_aged": round(float(total), 2),
    }

    counts = {
        "invoices": int(len(invoices)),
        "payments": int(len(payments)),
        "gl_entries": int(len(gl)),
        "exceptions": int(len(exceptions)),
        "errors": int((exceptions["severity"] == "ERROR").sum()),
        "warnings": int((exceptions["severity"] == "WARNING").sum()),
        "by_rule": exceptions["rule_id"].value_counts().sort_index().to_dict(),
    }
    return ReconResult(as_of, exceptions, aging_detail, summary, by_vendor, balances, counts)
