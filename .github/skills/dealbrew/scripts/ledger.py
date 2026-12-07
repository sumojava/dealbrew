#!/usr/bin/env python3
"""Record the outcome of a portal registration attempt in the local ledger.

The extractor skips any deal whose "<source>:<source_id>" key is already in the
ledger, so a deal is never registered twice from the same source record.

Usage:
  python3 ledger.py --ledger out/ledger.json --key csv:D-1001 --status submitted \
      --portal-ref "Unifyr deal ID or confirmation text"
"""

import argparse
import json
import os
from datetime import datetime, timezone

STATUSES = ["submitted", "draft", "failed", "skipped_by_user", "duplicate_in_portal"]


def record(path, key, status, portal_ref="", note=""):
    ledger = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            ledger = json.load(fh)
    ledger[key] = {
        "status": status,
        "portal_ref": portal_ref,
        "note": note,
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(ledger, fh, indent=2)
        fh.write("\n")
    return ledger[key]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ledger", required=True)
    parser.add_argument("--key", required=True, help="<source>:<source_id>")
    parser.add_argument("--status", required=True, choices=STATUSES)
    parser.add_argument("--portal-ref", default="")
    parser.add_argument("--note", default="")
    args = parser.parse_args(argv)
    print(json.dumps(record(args.ledger, args.key, args.status, args.portal_ref, args.note)))


if __name__ == "__main__":
    main()
