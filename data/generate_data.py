"""Generate fictional AP extracts with known ("planted") defects.

The planted defects are written to planted_defects.json. The test suite checks that the toolkit finds
every planted defect and nothing else (100% recall, 100% precision). This is how the rules are proven
to work before they are trusted on real data.

    python -m data.generate_data            # writes data/input/*.csv
"""
from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent / "input"

VENDORS = [
    ("V2001", "Northern Steel Supply Inc.", "ACTIVE", 30),
    ("V2002", "Lakeshore Office Products Ltd.", "ACTIVE", 30),
    ("V2003", "Great Lakes IT Services Corp.", "ACTIVE", 45),
    ("V2004", "Prairie Packaging Co.", "ACTIVE", 30),
    ("V2005", "Atlantic Logistics Group", "ACTIVE", 15),
    ("V2006", "Rideau Cleaning Services", "ACTIVE", 30),
    ("V2007", "Maple Leaf Fuel Distributors", "ACTIVE", 15),
    ("V2008", "Bay Street Legal LLP", "ACTIVE", 60),
    ("V2009", "Credit Valley Electrical", "ACTIVE", 30),
    ("V2010", "Humber Industrial Tools", "ACTIVE", 45),
    ("V2011", "Old Mill Catering (closed)", "INACTIVE", 30),
    ("V2012", "Peel Region Security Ltd.", "ACTIVE", 30),
]
TERMS = {v[0]: v[3] for v in VENDORS}
ACTIVE = [v[0] for v in VENDORS if v[2] == "ACTIVE"]


def generate(out_dir: Path = OUT, seed: int = 7, n_invoices: int = 200) -> dict:
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    invoices, payments, gl = [], [], []

    def add_invoice(inv_id, vendor, number, inv_date, amount, status, currency="CAD", due=None):
        due = due or (inv_date + timedelta(days=TERMS.get(vendor, 30)))
        invoices.append({"invoice_id": inv_id, "vendor_id": vendor, "invoice_number": number,
                         "invoice_date": inv_date.isoformat(), "due_date": due.isoformat(),
                         "amount": amount, "currency": currency, "status": status,
                         "po_number": f"PO-{rng.randint(60000, 69999)}"})
        return invoices[-1]

    # ---------------- clean base data ----------------
    for i in range(1, n_invoices + 1):
        vendor = rng.choice(ACTIVE)
        inv_date = date(2026, 8, 1) + timedelta(days=rng.randint(0, 116))
        amount = round(rng.uniform(150, 24000), 2)
        status = rng.choices(["PAID", "OPEN", "CANCELLED"], weights=[60, 38, 2])[0]
        inv = add_invoice(f"AP-{i:04d}", vendor, f"{rng.choice(['INV-', 'SI-', 'B'])}{10000 + i}",
                          inv_date, amount, status)
        if status != "CANCELLED":
            gl.append({"source_ref": inv["invoice_id"], "posting_date": inv["invoice_date"],
                       "debit": 0.0, "credit": amount})
        if status == "PAID":
            pay_date = min(inv_date + timedelta(days=rng.randint(5, TERMS[vendor] + 10)), date(2026, 11, 30))
            pid = f"P-{len(payments) + 1:04d}"
            payments.append({"payment_id": pid, "vendor_id": vendor, "invoice_id": inv["invoice_id"],
                             "payment_date": pay_date.isoformat(), "amount": amount,
                             "method": rng.choice(["EFT", "EFT", "EFT", "Cheque", "Wire"])})
            gl.append({"source_ref": pid, "posting_date": pay_date.isoformat(), "debit": amount, "credit": 0.0})
    # Historical paid invoices for the now-inactive vendor (valid, should not be flagged)
    for k in range(2):
        d = date(2026, 8, 5 + k)
        inv = add_invoice(f"AP-H{k + 1:03d}", "V2011", f"OMC-{500 + k}", d, 820.00 + k * 100, "PAID")
        gl.append({"source_ref": inv["invoice_id"], "posting_date": inv["invoice_date"], "debit": 0, "credit": inv["amount"]})
        pid = f"P-H{k + 1:03d}"
        payments.append({"payment_id": pid, "vendor_id": "V2011", "invoice_id": inv["invoice_id"],
                         "payment_date": (d + timedelta(days=20)).isoformat(), "amount": inv["amount"], "method": "EFT"})
        gl.append({"source_ref": pid, "posting_date": (d + timedelta(days=20)).isoformat(), "debit": inv["amount"], "credit": 0})

    planted: list[dict] = []

    def plant(rule, record, note):
        planted.append({"rule_id": rule, "record_id": record, "note": note})

    def gl_add(ref, debit=0.0, credit=0.0, when="2026-11-20"):
        gl.append({"source_ref": ref, "posting_date": when, "debit": debit, "credit": credit})

    # ---------------- planted data-quality defects ----------------
    d = date(2026, 11, 10)
    inv = add_invoice("AP-0901", "V2002", None, d, 640.00, "OPEN"); gl_add(inv["invoice_id"], credit=640.00)
    plant("DQ-01", "AP-0901", "invoice number missing")
    inv = add_invoice("AP-0902", "V2003", "SI-90902", d, None, "OPEN"); gl_add(inv["invoice_id"], credit=0.0)
    plant("DQ-01", "AP-0902", "amount missing")
    inv = add_invoice("AP-0903", "V2004", "INV-90903", d, -450.00, "OPEN"); gl_add(inv["invoice_id"], debit=450.00)
    plant("DQ-02", "AP-0903", "negative amount on a standard invoice")
    inv = add_invoice("AP-0904", "V2005", "INV-90904", d, 1200.00, "OPEN", due=d - timedelta(days=10))
    gl_add(inv["invoice_id"], credit=1200.00)
    plant("DQ-03", "AP-0904", "due date before invoice date")
    inv = add_invoice("AP-0905", "V2999", "X-90905", d, 300.00, "OPEN"); gl_add(inv["invoice_id"], credit=300.00)
    plant("DQ-04", "AP-0905", "vendor not in master")
    inv = add_invoice("AP-0906", "V2006", "INV-90906", d, 980.00, "OPEN", currency="EUR")
    gl_add(inv["invoice_id"], credit=980.00)
    plant("DQ-07", "AP-0906", "currency not allowed")
    inv = add_invoice("AP-0907", "V2011", "OMC-777", d, 2150.00, "OPEN"); gl_add(inv["invoice_id"], credit=2150.00)
    plant("DQ-05", "AP-0907", "open invoice for inactive vendor")

    open_base = [r for r in invoices if r["status"] == "OPEN" and r["invoice_id"].startswith("AP-0")
                 and r["invoice_id"] < "AP-0900"]
    paid_base = [r for r in invoices if r["status"] == "PAID" and r["invoice_id"] < "AP-0900"
                 and r["invoice_id"].startswith("AP-0")]
    dup_targets = rng.sample(open_base, 1) + rng.sample(paid_base, 1)
    for k, original in enumerate(dup_targets):
        new_id = f"AP-09{8 + k:02d}"
        # Same number written differently, entered again a few days later
        number = original["invoice_number"].replace("-", " ").lower()
        later = date.fromisoformat(original["invoice_date"]) + timedelta(days=3)
        add_invoice(new_id, original["vendor_id"], number, later, original["amount"], "OPEN")
        gl_add(new_id, credit=original["amount"], when=later.isoformat())
        plant("DQ-06", new_id, f"re-keyed copy of {original['invoice_id']}")

    # ---------------- planted reconciliation defects ----------------
    picks = rng.sample(paid_base, 9)
    pay_by_inv = {p["invoice_id"]: p for p in payments}

    payments.append({"payment_id": "P-9001", "vendor_id": "V2007", "invoice_id": "AP-9999",
                     "payment_date": "2026-11-18", "amount": 5400.00, "method": "Wire"})
    gl_add("P-9001", debit=5400.00)
    plant("RC-01", "P-9001", "payment references an invoice that does not exist")
    payments.append({"payment_id": "P-9002", "vendor_id": "V2009", "invoice_id": None,
                     "payment_date": "2026-11-19", "amount": 760.00, "method": "Cheque"})
    gl_add("P-9002", debit=760.00)
    plant("RC-01", "P-9002", "payment without invoice reference")

    for inv, delta in ((picks[0], -100.00), (picks[1], 0.50)):
        p = pay_by_inv[inv["invoice_id"]]
        p["amount"] = round(p["amount"] + delta, 2)
        for g in gl:
            if g["source_ref"] == p["payment_id"]:
                g["debit"] = p["amount"]
        plant("RC-02", p["payment_id"], f"paid {delta:+.2f} versus invoice")

    for inv in (picks[2], picks[3]):
        p = pay_by_inv[inv["invoice_id"]]
        payments.remove(p)
        gl[:] = [g for g in gl if g["source_ref"] != p["payment_id"]]
        plant("RC-03", inv["invoice_id"], "status PAID but payment missing")

    inv = picks[4]
    payments.append({"payment_id": "P-9003", "vendor_id": inv["vendor_id"], "invoice_id": inv["invoice_id"],
                     "payment_date": "2026-11-21", "amount": inv["amount"], "method": "EFT"})
    gl_add("P-9003", debit=inv["amount"])
    plant("RC-04", inv["invoice_id"], "paid twice")

    inv = picks[5]
    p = pay_by_inv[inv["invoice_id"]]
    p["vendor_id"] = "V2012" if inv["vendor_id"] != "V2012" else "V2001"
    plant("RC-06", p["payment_id"], "paid to a different vendor")

    inv = picks[6]
    inv["status"] = "OPEN"
    plant("RC-07", inv["invoice_id"], "paid but still OPEN")

    inv = picks[7]
    gl[:] = [g for g in gl if g["source_ref"] != inv["invoice_id"]]
    plant("RC-05", inv["invoice_id"], "invoice not posted to GL")
    inv = picks[8]
    for g in gl:
        if g["source_ref"] == inv["invoice_id"]:
            g["credit"] = round(g["credit"] + 250.00, 2)
    plant("RC-05", inv["invoice_id"], "GL credit differs from invoice by 250.00")
    some_payment = next(p for p in payments if p["payment_id"].startswith("P-0")
                        and p["invoice_id"] not in {x["invoice_id"] for x in picks})
    gl[:] = [g for g in gl if g["source_ref"] != some_payment["payment_id"]]
    plant("RC-05", some_payment["payment_id"], "payment not posted to GL")
    gl_add("AP-8888", credit=1500.00)
    plant("RC-05", "AP-8888", "GL entry without subledger document")

    # ---------------- write ----------------
    for i, g in enumerate(gl, start=1):
        g["je_id"] = f"JE-{i:05d}"
    pd.DataFrame(VENDORS, columns=["vendor_id", "vendor_name", "status", "payment_terms_days"]) \
        .to_csv(out_dir / "vendor_master.csv", index=False)
    pd.DataFrame(invoices).to_csv(out_dir / "ap_invoices.csv", index=False)
    pd.DataFrame(payments).to_csv(out_dir / "payments.csv", index=False)
    pd.DataFrame(gl)[["je_id", "posting_date", "source_ref", "debit", "credit"]] \
        .to_csv(out_dir / "gl_ap_control.csv", index=False)
    (out_dir / "planted_defects.json").write_text(json.dumps(planted, indent=2))
    return {"invoices": len(invoices), "payments": len(payments), "gl": len(gl), "planted": len(planted)}


if __name__ == "__main__":
    print(generate())
