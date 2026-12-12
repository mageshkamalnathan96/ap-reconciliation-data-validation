"""Unit tests: each rule with the smallest data that proves it works (and that it does not over-report)."""
import pandas as pd
import pytest

from recon import rules
from tests.conftest import make_invoices, make_payments, rule_ids


class TestDataQuality:
    def test_clean_invoice_has_no_issues(self, vendors):
        inv = make_invoices([{"invoice_id": "A1"}])
        found = (rules.dq_required_fields(inv) + rules.dq_positive_amount(inv)
                 + rules.dq_due_after_invoice_date(inv) + rules.dq_vendor_exists(inv, vendors)
                 + rules.dq_currency(inv) + rules.dq_inactive_vendor(inv, vendors))
        assert found == []

    @pytest.mark.parametrize("column", ["vendor_id", "invoice_number", "invoice_date", "amount", "currency"])
    def test_missing_required_field(self, column):
        inv = make_invoices([{"invoice_id": "A1", column: None}])
        found = rules.dq_required_fields(inv)
        assert rule_ids(found) == ["DQ-01"]
        assert column in found[0]["message"]

    @pytest.mark.parametrize("amount,flagged", [(0.0, True), (-0.01, True), (0.01, False), (500.0, False)])
    def test_amount_must_be_positive(self, amount, flagged):
        inv = make_invoices([{"invoice_id": "A1", "amount": amount}])
        assert bool(rules.dq_positive_amount(inv)) is flagged

    @pytest.mark.parametrize("due,flagged", [("2026-10-31", True), ("2026-11-01", False), ("2026-11-02", False)])
    def test_due_date_not_before_invoice_date(self, due, flagged):
        inv = make_invoices([{"invoice_id": "A1", "invoice_date": "2026-11-01", "due_date": due}])
        assert bool(rules.dq_due_after_invoice_date(inv)) is flagged

    def test_unknown_vendor(self, vendors):
        inv = make_invoices([{"invoice_id": "A1", "vendor_id": "V404"}])
        assert rule_ids(rules.dq_vendor_exists(inv, vendors)) == ["DQ-04"]

    def test_inactive_vendor_only_flagged_when_open(self, vendors):
        inv = make_invoices([{"invoice_id": "A1", "vendor_id": "V9", "status": "OPEN"},
                             {"invoice_id": "A2", "vendor_id": "V9", "status": "PAID"}])
        found = rules.dq_inactive_vendor(inv, vendors)
        assert [e["record_id"] for e in found] == ["A1"]

    @pytest.mark.parametrize("currency,flagged", [("CAD", False), ("USD", False), ("EUR", True), ("cad", True)])
    def test_currency(self, currency, flagged):
        inv = make_invoices([{"invoice_id": "A1", "currency": currency}])
        assert bool(rules.dq_currency(inv)) is flagged


class TestDuplicates:
    @pytest.mark.parametrize("a,b", [("INV-007781", "INV7781"), ("inv 7781", "INV-7781"), ("0042", "42")])
    def test_number_normalisation(self, a, b):
        assert rules.normalize_invoice_number(a) == rules.normalize_invoice_number(b)

    def test_later_copy_is_flagged_not_the_original(self):
        inv = make_invoices([
            {"invoice_id": "A1", "invoice_number": "INV-7781", "invoice_date": "2026-11-01"},
            {"invoice_id": "A2", "invoice_number": "inv 7781", "invoice_date": "2026-11-04"},
        ])
        found = rules.dq_duplicate_invoices(inv)
        assert [(e["rule_id"], e["record_id"]) for e in found] == [("DQ-06", "A2")]
        assert "A1" in found[0]["message"]

    def test_same_number_different_vendor_is_fine(self):
        inv = make_invoices([{"invoice_id": "A1", "vendor_id": "V1"}, {"invoice_id": "A2", "vendor_id": "V2"}])
        assert rules.dq_duplicate_invoices(inv) == []

    def test_cancelled_invoice_is_ignored(self):
        inv = make_invoices([{"invoice_id": "A1", "status": "CANCELLED"}, {"invoice_id": "A2"}])
        assert rules.dq_duplicate_invoices(inv) == []


class TestPaymentReconciliation:
    def run(self, inv_rows, pay_rows):
        inv = make_invoices(inv_rows)
        return rules.rc_payments_to_invoices(inv, make_payments(pay_rows), set(inv["invoice_id"]))

    def test_matched_payment_is_clean(self):
        assert self.run([{"invoice_id": "A1", "status": "PAID"}],
                        [("P1", "V1", "A1", "2026-11-10", 100.0, "EFT")]) == []

    def test_orphan_payment(self):
        found = self.run([{"invoice_id": "A1", "status": "OPEN"}],
                         [("P1", "V1", "A404", "2026-11-10", 50.0, "EFT")])
        assert rule_ids(found) == ["RC-01"]

    def test_payment_without_reference(self):
        found = self.run([{"invoice_id": "A1", "status": "OPEN"}],
                         [("P1", "V1", None, "2026-11-10", 50.0, "EFT")])
        assert rule_ids(found) == ["RC-01"]

    @pytest.mark.parametrize("paid,flagged", [(100.00, False), (100.01, False), (100.02, True), (99.00, True)])
    def test_amount_difference_tolerance(self, paid, flagged):
        found = self.run([{"invoice_id": "A1", "status": "PAID"}],
                         [("P1", "V1", "A1", "2026-11-10", paid, "EFT")])
        assert ("RC-02" in rule_ids(found)) is flagged

    def test_paid_invoice_without_payment(self):
        assert rule_ids(self.run([{"invoice_id": "A1", "status": "PAID"}], [])) == ["RC-03"]

    def test_invoice_paid_twice(self):
        found = self.run([{"invoice_id": "A1", "status": "PAID"}],
                         [("P1", "V1", "A1", "2026-11-10", 100.0, "EFT"),
                          ("P2", "V1", "A1", "2026-11-12", 100.0, "EFT")])
        assert rule_ids(found) == ["RC-04"]

    def test_payment_to_wrong_vendor(self):
        found = self.run([{"invoice_id": "A1", "status": "PAID"}],
                         [("P1", "V2", "A1", "2026-11-10", 100.0, "EFT")])
        assert rule_ids(found) == ["RC-06"]

    def test_open_invoice_with_payment(self):
        found = self.run([{"invoice_id": "A1", "status": "OPEN"}],
                         [("P1", "V1", "A1", "2026-11-10", 100.0, "EFT")])
        assert rule_ids(found) == ["RC-07"]


class TestGlReconciliation:
    def gl(self, rows):
        return pd.DataFrame(rows, columns=["source_ref", "debit", "credit"])

    def setup_method(self):
        self.inv = make_invoices([{"invoice_id": "A1", "status": "PAID", "amount": 100.0}])
        self.pay = make_payments([("P1", "V1", "A1", "2026-11-10", 100.0, "EFT")])

    def test_balanced_postings(self):
        gl = self.gl([("A1", 0, 100.0), ("P1", 100.0, 0)])
        assert rules.rc_subledger_to_gl(self.inv, self.pay, gl) == []

    def test_invoice_not_posted(self):
        found = rules.rc_subledger_to_gl(self.inv, self.pay, self.gl([("P1", 100.0, 0)]))
        assert [(e["rule_id"], e["record_id"]) for e in found] == [("RC-05", "A1")]

    def test_payment_amount_differs_in_gl(self):
        found = rules.rc_subledger_to_gl(self.inv, self.pay, self.gl([("A1", 0, 100.0), ("P1", 90.0, 0)]))
        assert [(e["rule_id"], e["record_id"]) for e in found] == [("RC-05", "P1")]

    def test_gl_entry_with_unknown_reference(self):
        gl = self.gl([("A1", 0, 100.0), ("P1", 100.0, 0), ("ZZ-1", 0, 5.0)])
        found = rules.rc_subledger_to_gl(self.inv, self.pay, gl)
        assert [(e["rule_id"], e["record_id"]) for e in found] == [("RC-05", "ZZ-1")]

    def test_gl_entry_for_excluded_invoice_is_not_unknown(self):
        gl = self.gl([("A1", 0, 100.0), ("P1", 100.0, 0), ("A2", 0, 5.0)])
        assert rules.rc_subledger_to_gl(self.inv, self.pay, gl, {"A1", "A2"}) == []
