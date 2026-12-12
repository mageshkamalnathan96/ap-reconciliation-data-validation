"""End-to-end tests on generated data with planted defects, plus aging and CLI checks."""
import json
from datetime import date

import pandas as pd
import pytest

from data.generate_data import generate
from recon import cli, engine, loader


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    folder = tmp_path_factory.mktemp("input")
    generate(folder)
    return folder


@pytest.fixture(scope="module")
def result(dataset):
    return engine.run(loader.load(dataset), date(2026, 11, 30))


def test_every_planted_defect_is_found_and_nothing_else(dataset, result):
    planted = {(d["rule_id"], d["record_id"]) for d in json.loads((dataset / "planted_defects.json").read_text())}
    found = {(r.rule_id, r.record_id) for r in result.exceptions.itertuples()}
    assert planted - found == set(), "missed defects (recall < 100%)"
    assert found - planted == set(), "false positives (precision < 100%)"


def test_gl_difference_is_fully_explained(result):
    assert result.balances["unexplained_difference"] == 0.0
    assert result.balances["explained_difference"] == result.balances["difference"]


def test_error_records_are_excluded_from_aging(result):
    errors = set(result.exceptions.loc[result.exceptions.severity == "ERROR", "record_id"])
    assert errors.isdisjoint(set(result.aging_detail["invoice_id"]))


def test_aging_summary_adds_up(result):
    assert result.aging_summary["amount"].sum() == pytest.approx(result.aging_detail["amount"].sum(), abs=0.01)
    assert result.aging_summary["percent"].sum() == pytest.approx(100.0, abs=0.2)
    assert list(result.aging_summary["bucket"]) == engine.AGING_BUCKETS


@pytest.mark.parametrize("days,bucket", [
    (-5, "Current"), (0, "Current"), (1, "1-30"), (30, "1-30"), (31, "31-60"),
    (60, "31-60"), (61, "61-90"), (90, "61-90"), (91, "90+"), (400, "90+"),
])
def test_aging_bucket_boundaries(days, bucket):
    assert engine.aging_bucket(days) == bucket


def test_missing_column_stops_the_run(dataset, tmp_path):
    for f in dataset.glob("*.csv"):
        (tmp_path / f.name).write_text(f.read_text())
    df = pd.read_csv(tmp_path / "payments.csv").drop(columns=["amount"])
    df.to_csv(tmp_path / "payments.csv", index=False)
    with pytest.raises(loader.SchemaError):
        loader.load(tmp_path)


def test_cli_writes_reports_and_fails_on_error(dataset, tmp_path):
    out = tmp_path / "reports"
    code = cli.main(["--input", str(dataset), "--as-of", "2026-11-30", "--out", str(out), "--fail-on-error"])
    assert code == 1  # planted data contains ERROR-level records
    for name in ["exceptions.csv", "aging_summary.csv", "aging_by_vendor.csv", "summary.json",
                 "ap_reconciliation.xlsx", "reconciliation_report.md"]:
        assert (out / name).exists(), name
    sheets = pd.ExcelFile(out / "ap_reconciliation.xlsx").sheet_names
    assert {"Summary", "Exceptions", "Reconciling items", "Aging summary", "Rule catalogue"} <= set(sheets)


def test_cli_exit_code_2_for_missing_input(tmp_path):
    assert cli.main(["--input", str(tmp_path / "nothing"), "--out", str(tmp_path)]) == 2
