#!/usr/bin/env python3
"""Clean a CRM export CSV before extraction and report what changed.

Fixes the structure that breaks extraction and leaves the values to
extract_deals.py, which normalizes amounts, dates, and domains:
  - strips a byte-order mark, trims headers and cells, collapses repeated spaces
  - drops blank rows and exact duplicate rows
  - keeps the first row for a repeated record ID and reports the rest
  - gives rows with no record ID a stable ID from deal name and company ("h-" + hash)
  - lowercases email columns
  - reports rows missing a column you name as required

Usage:
  python3 clean_csv.py --in export.csv --out out/clean.csv --id-column "Opportunity ID" \
      [--require "Opportunity Name" --require "Account Name"] [--key-columns "Opportunity Name,Account Name"]
"""

import argparse
import csv
import hashlib
import json
import os
import sys


def _tidy(value):
    return " ".join(str(value or "").replace("\ufeff", "").split())


def clean(rows, header, id_column, required=(), key_columns=()):
    header = [_tidy(h) for h in header]
    if id_column not in header:
        raise ValueError(f'ID column "{id_column}" not found. Columns: {", ".join(header)}')
    report = {"rows_in": len(rows), "blank_rows": 0, "exact_duplicates": 0, "duplicate_ids": [],
              "generated_ids": [], "missing_required": []}
    keys = list(key_columns) or [h for h in header if h != id_column][:2]
    email_cols = [h for h in header if "email" in h.lower()]
    seen_rows, seen_ids, out = set(), set(), []
    for n, raw in enumerate(rows, start=2):  # line 1 is the header
        row = {h: _tidy(raw[i]) if i < len(raw) else "" for i, h in enumerate(header)}
        if not any(row.values()):
            report["blank_rows"] += 1
            continue
        for col in email_cols:
            row[col] = row[col].lower()
        fingerprint = tuple(row.values())
        if fingerprint in seen_rows:
            report["exact_duplicates"] += 1
            continue
        seen_rows.add(fingerprint)
        if not row[id_column]:
            basis = "|".join(row.get(k, "").lower() for k in keys)
            row[id_column] = "h-" + hashlib.sha256(basis.encode()).hexdigest()[:10]
            report["generated_ids"].append({"line": n, "id": row[id_column]})
        if row[id_column] in seen_ids:
            report["duplicate_ids"].append({"line": n, "id": row[id_column]})
            continue
        seen_ids.add(row[id_column])
        missing = [c for c in required if not row.get(c)]
        if missing:
            report["missing_required"].append({"line": n, "id": row[id_column], "missing": missing})
        out.append(row)
    report["rows_out"] = len(out)
    return header, out, report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--in", dest="src", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--id-column", required=True, help="column holding the CRM record ID")
    parser.add_argument("--require", action="append", default=[], help="column that must not be empty")
    parser.add_argument("--key-columns", default="", help="comma-separated columns used to build missing IDs")
    args = parser.parse_args(argv)
    with open(args.src, newline="", encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        header = next(reader, [])
        rows = list(reader)
    try:
        header, out, report = clean(rows, header, _tidy(args.id_column), [_tidy(r) for r in args.require],
                                    [_tidy(k) for k in args.key_columns.split(",") if k.strip()])
    except ValueError as exc:
        sys.exit(str(exc))
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=header)
        writer.writeheader()
        writer.writerows(out)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
