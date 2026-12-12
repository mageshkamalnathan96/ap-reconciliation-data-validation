"""Command line entry point.

    python -m recon.cli --input data/input --as-of 2026-11-30 --out reports
    python -m recon.cli ... --fail-on-error      # exit code 1 if any ERROR exception (for CI)
"""
from __future__ import annotations

import argparse
import sys
from datetime import date

from recon import engine, loader, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AP subledger, payments and GL reconciliation")
    parser.add_argument("--input", default="data/input", help="folder with the four CSV extracts")
    parser.add_argument("--as-of", default=date.today().isoformat(), help="aging date (YYYY-MM-DD)")
    parser.add_argument("--out", default="reports", help="output folder")
    parser.add_argument("--fail-on-error", action="store_true", help="exit 1 if any ERROR exception is found")
    args = parser.parse_args(argv)

    try:
        data = loader.load(args.input)
    except (FileNotFoundError, loader.SchemaError) as exc:
        print(f"Input problem: {exc}", file=sys.stderr)
        return 2

    result = engine.run(data, date.fromisoformat(args.as_of))
    paths = report.write_all(result, args.out)

    b, c = result.balances, result.counts
    print(f"As of {args.as_of}: {c['invoices']} invoices, {c['payments']} payments, {c['gl_entries']} GL entries")
    print(f"Subledger {b['subledger_open_balance']:,.2f} | GL {b['gl_control_balance']:,.2f} "
          f"| difference {b['difference']:,.2f} (unexplained {b['unexplained_difference']:,.2f})")
    print(f"Exceptions: {c['errors']} errors, {c['warnings']} warnings -> {paths['exceptions']}")
    for rule_id, n in c["by_rule"].items():
        print(f"  {rule_id}: {n}")
    print(f"Workbook: {paths['workbook']}")
    return 1 if (args.fail_on_error and c["errors"]) else 0


if __name__ == "__main__":
    sys.exit(main())
