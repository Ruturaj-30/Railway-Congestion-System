"""
run_etl.py
----------
Runs the ETL pipeline on the CSV files in data/raw and prints a summary.

Run from the project folder:
    python scripts/run_etl.py            (normal run)
    python scripts/run_etl.py --force    (reload even if the same files were loaded before)
"""
import os
import sys

# Let Python find the "backend" package (it is one folder up from scripts/)
PROJECT_FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_FOLDER)

from backend.services.etl import run_etl  # noqa: E402

if __name__ == "__main__":
    force = "--force" in sys.argv
    raw_folder = os.path.join(PROJECT_FOLDER, "data", "raw")

    print("Running ETL pipeline on", raw_folder, "...\n")
    result = run_etl(raw_folder, force=force)

    if result["status"] == "SKIPPED":
        print("SKIPPED:", result["message"])
        sys.exit(0)

    print(f"Status        : {result['status']}  (run #{result['run_id']})")
    print(f"Rows read     : {result['rows_read']}")
    print(f"Rows loaded   : {result['rows_loaded']}")
    print(f"Complete train visits: {result['complete_train_visits']}")

    print("\nRows loaded per table:")
    for table, count in result["tables"].items():
        print(f"  {table:<22} {count:>5}")

    print(f"\nData-quality issues found: {result['issues_found']}")
    for issue_type, count in sorted(result["issues_by_type"].items()):
        print(f"  {issue_type:<22} {count:>5}")
