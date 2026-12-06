"""Preview or execute the supplied legacy CSV import after verifying its source platform."""

import argparse
import json
from pathlib import Path

from db import Database
from importer import execute_import, preview
from legacy_csv import read_legacy_csv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, help="Path to the source CSV")
    parser.add_argument("--source-platform", required=True, help="Platform code confirmed by A; never inferred from CSV")
    parser.add_argument("--execute", action="store_true", help="Commit after preview")
    parser.add_argument("--confirm-hash", help="Exact preview_hash returned by --preview")
    parser.add_argument("--init-demo-schema", action="store_true", help="Create local SQLite schema; forbidden for PostgreSQL")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    records, file_hash = read_legacy_csv(csv_path, args.source_platform)
    report = preview(records)
    report["file_name"] = csv_path.name
    report["file_hash"] = file_hash
    if not args.execute:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print("Preview only: no database rows were written.")
        return
    if not args.confirm_hash:
        parser.error("--execute requires --confirm-hash from the preview output")
    if args.confirm_hash != report["preview_hash"]:
        parser.error("--confirm-hash differs from the preview; rerun preview after any file change")
    db = Database()
    if args.init_demo_schema:
        db.init_demo_schema()
    output = execute_import(
        db, records, file_name=csv_path.name, file_hash=file_hash,
        preview_hash=args.confirm_hash,
    )
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
