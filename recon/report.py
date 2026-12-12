"""Write results as CSV, JSON, an Excel workbook and a Markdown summary."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from recon.engine import ReconResult
from recon.rules import RULE_CATALOGUE


def write_all(result: ReconResult, out_dir: str | Path) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {
        "exceptions": out / "exceptions.csv",
        "aging_summary": out / "aging_summary.csv",
        "aging_by_vendor": out / "aging_by_vendor.csv",
        "summary": out / "summary.json",
        "workbook": out / "ap_reconciliation.xlsx",
        "markdown": out / "reconciliation_report.md",
    }
    result.exceptions.to_csv(paths["exceptions"], index=False)
    result.aging_summary.to_csv(paths["aging_summary"], index=False)
    result.aging_by_vendor.to_csv(paths["aging_by_vendor"], index=False)
    paths["summary"].write_text(json.dumps(
        {"as_of": result.as_of.isoformat(), "counts": result.counts, "balances": result.balances}, indent=2))

    with pd.ExcelWriter(paths["workbook"], engine="openpyxl") as xl:
        pd.DataFrame([
            ["As of", result.as_of.isoformat()],
            ["Subledger open balance", result.balances["subledger_open_balance"]],
            ["GL control balance", result.balances["gl_control_balance"]],
            ["Difference (GL - subledger)", result.balances["difference"]],
            ["Explained by reconciling items", result.balances["explained_difference"]],
            ["Unexplained difference", result.balances["unexplained_difference"]],
            ["Exceptions (errors / warnings)", f"{result.counts['errors']} / {result.counts['warnings']}"],
        ], columns=["Measure", "Value"]).to_excel(xl, sheet_name="Summary", index=False)
        result.exceptions.to_excel(xl, sheet_name="Exceptions", index=False)
        pd.DataFrame(result.balances["reconciling_items"]).to_excel(xl, sheet_name="Reconciling items", index=False)
        result.aging_summary.to_excel(xl, sheet_name="Aging summary", index=False)
        result.aging_by_vendor.to_excel(xl, sheet_name="Aging by vendor", index=False)
        detail = result.aging_detail.copy()
        for col in ("invoice_date", "due_date"):
            detail[col] = detail[col].dt.date
        detail.to_excel(xl, sheet_name="Open invoices", index=False)
        pd.DataFrame([(k, v[0], v[1]) for k, v in RULE_CATALOGUE.items()],
                     columns=["Rule", "Severity", "Description"]).to_excel(xl, sheet_name="Rule catalogue", index=False)
        for ws in xl.book.worksheets:
            for column in ws.columns:
                width = max(len(str(c.value or "")) for c in column)
                ws.column_dimensions[column[0].column_letter].width = min(max(10, width + 2), 70)

    paths["markdown"].write_text(to_markdown(result))
    return paths


def to_markdown(result: ReconResult) -> str:
    b, c = result.balances, result.counts
    lines = [
        f"# AP Reconciliation Report (as of {result.as_of.isoformat()})",
        "",
        "## Control account",
        "| Measure | Amount |",
        "|---|---:|",
        f"| AP subledger open balance | {b['subledger_open_balance']:,.2f} |",
        f"| GL AP control balance | {b['gl_control_balance']:,.2f} |",
        f"| **Difference (GL - subledger)** | **{b['difference']:,.2f}** |",
        "",
        "### Reconciling items",
        "| Reference | GL net | Subledger net | Difference |",
        "|---|---:|---:|---:|",
        *[f"| {i['reference']} | {i['gl_net']:,.2f} | {i['subledger_net']:,.2f} | {i['difference']:,.2f} |"
          for i in b["reconciling_items"]],
        f"| **Explained** | | | **{b['explained_difference']:,.2f}** |",
        f"| **Unexplained** | | | **{b['unexplained_difference']:,.2f}** |",
        "",
        f"Records checked: {c['invoices']} invoices, {c['payments']} payments, {c['gl_entries']} GL entries.",
        f"Exceptions: **{c['errors']} errors**, **{c['warnings']} warnings**.",
        "",
        "## Exceptions by rule",
        "| Rule | Severity | Description | Count |",
        "|---|---|---|---:|",
    ]
    for rule_id, count in c["by_rule"].items():
        sev, desc = RULE_CATALOGUE[rule_id]
        lines.append(f"| {rule_id} | {sev} | {desc} | {count} |")
    lines += ["", "## Aging of open invoices", "| Bucket | Invoices | Amount | % |", "|---|---:|---:|---:|"]
    for _, r in result.aging_summary.iterrows():
        lines.append(f"| {r.bucket} | {int(r.invoice_count)} | {r.amount:,.2f} | {r.percent} |")
    lines += ["", "## Exception detail", "| Rule | Record | Vendor | Amount | Detail |", "|---|---|---|---:|---|"]
    for _, e in result.exceptions.iterrows():
        amount = "" if pd.isna(e.amount) else f"{e.amount:,.2f}"
        lines.append(f"| {e.rule_id} | {e.record_id} | {e.vendor_id} | {amount} | {e.message} |")
    return "\n".join(lines) + "\n"
