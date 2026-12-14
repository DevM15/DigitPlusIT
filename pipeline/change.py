"""Persistent SQLite state builder for Cell Network Monitoring & Analytics."""

import argparse
import csv
import os
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Any, List, Optional, Tuple

from pipeline.reader import extract_site_id
from pipeline.utils.timestamps import parse_utc_ts

EXPECTED_ROW_COUNT = 273046
BATCH_SIZE = 5000

SCHEMA_SQL = """
CREATE TABLE readings (
    cell_id TEXT NOT NULL,
    site_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    ingest_seq INTEGER NOT NULL,
    dl_bytes_total INTEGER NOT NULL,
    avail_sec REAL,
    prb_util REAL,
    PRIMARY KEY (cell_id, ts)
);
CREATE INDEX idx_readings_site_ts ON readings (site_id, ts);
"""

UPSERT_SQL = """
INSERT INTO readings (
    cell_id, site_id, ts, ingest_seq, dl_bytes_total, avail_sec, prb_util
)
VALUES (?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(cell_id, ts)
DO UPDATE SET
    site_id = excluded.site_id,
    ingest_seq = excluded.ingest_seq,
    dl_bytes_total = excluded.dl_bytes_total,
    avail_sec = excluded.avail_sec,
    prb_util = excluded.prb_util
WHERE excluded.ingest_seq > readings.ingest_seq;
"""


def _parse_row(row: dict) -> Optional[Tuple[str, str, str, int, int, Optional[float], Optional[float]]]:
    """Parse and validate a KPI CSV row for SQLite insertion."""
    try:
        cell_id = (row.get("cell_id") or "").strip()
        ts_raw = (row.get("ts") or "").strip()
        seq_raw = (row.get("ingest_seq") or "").strip()
        dl_raw = (row.get("dl_bytes_total") or "").strip()
        if not cell_id or "-" not in cell_id or not ts_raw or not seq_raw or not dl_raw:
            return None

        site_id = extract_site_id(cell_id)
        ts_iso = parse_utc_ts(ts_raw).strftime("%Y-%m-%dT%H:%M:%SZ")
        ingest_seq = int(seq_raw)
        dl_bytes_total = int(dl_raw)

        avail_raw = (row.get("avail_sec") or "").strip()
        avail_sec = float(avail_raw) if avail_raw != "" else None

        prb_raw = (row.get("prb_util") or "").strip()
        prb_util = float(prb_raw) if prb_raw != "" else None

        return (cell_id, site_id, ts_iso, ingest_seq, dl_bytes_total, avail_sec, prb_util)
    except (ValueError, TypeError):
        return None


def validate_database(conn: sqlite3.Connection) -> Tuple[bool, List[str]]:
    """Run SQL integrity checks on the readings table."""
    issues: List[str] = []

    total_rows = conn.execute("SELECT COUNT(*) FROM readings;").fetchone()[0]
    if total_rows != EXPECTED_ROW_COUNT:
        issues.append(f"Expected {EXPECTED_ROW_COUNT} rows, found {total_rows}")

    dup_keys = conn.execute(
        "SELECT COUNT(*) FROM (SELECT 1 FROM readings GROUP BY cell_id, ts HAVING COUNT(*) > 1);"
    ).fetchone()[0]
    if dup_keys > 0:
        issues.append(f"Found {dup_keys} duplicate (cell_id, ts) keys")

    missing_req = conn.execute(
        "SELECT COUNT(*) FROM readings WHERE cell_id = '' OR site_id = '' OR ts = '' OR ingest_seq IS NULL;"
    ).fetchone()[0]
    if missing_req > 0:
        issues.append(f"Found {missing_req} rows with missing required values")

    non_int_seq = conn.execute(
        "SELECT COUNT(*) FROM readings WHERE typeof(ingest_seq) != 'integer';"
    ).fetchone()[0]
    if non_int_seq > 0:
        issues.append(f"Found {non_int_seq} rows with non-integer ingest_seq")

    return len(issues) == 0, issues


def build_state(data_dir: Path) -> int:
    """Stream data/kpi_5min.csv into a temporary SQLite DB, validate, and replace data/state.db."""
    start_time = time.perf_counter()
    kpi_csv = data_dir / "kpi_5min.csv"
    state_db = data_dir / "state.db"

    fd, tmp_path_str = tempfile.mkstemp(prefix="state_", suffix=".db", dir=str(data_dir))
    os.close(fd)
    tmp_db = Path(tmp_path_str)

    rows_read = 0
    valid_rows = 0
    invalid_rows = 0
    unique_stored = 0
    total_changes = 0
    passed = False
    issues: List[str] = []

    try:
        conn = sqlite3.connect(str(tmp_db))
        try:
            conn.executescript(SCHEMA_SQL)
            batch: List[Tuple[Any, ...]] = []

            with open(kpi_csv, mode="r", newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    rows_read += 1
                    parsed = _parse_row(row)
                    if parsed is None:
                        invalid_rows += 1
                        continue
                    valid_rows += 1
                    batch.append(parsed)
                    if len(batch) >= BATCH_SIZE:
                        with conn:
                            conn.executemany(UPSERT_SQL, batch)
                        batch.clear()

                if batch:
                    with conn:
                        conn.executemany(UPSERT_SQL, batch)
                    batch.clear()

            total_changes = conn.total_changes
            unique_stored = conn.execute("SELECT COUNT(*) FROM readings;").fetchone()[0]
            passed, issues = validate_database(conn)
        finally:
            conn.close()

        if passed:
            os.replace(tmp_db, state_db)
        else:
            if tmp_db.exists():
                tmp_db.unlink()
    except Exception:
        if tmp_db.exists():
            tmp_db.unlink()
        raise

    elapsed = time.perf_counter() - start_time
    duplicates_encountered = valid_rows - unique_stored
    rows_replaced = total_changes - unique_stored
    rows_ignored = duplicates_encountered - rows_replaced
    db_size_mb = (state_db.stat().st_size / (1024 * 1024)) if state_db.exists() else 0.0

    print("STATE DATABASE BUILD")
    print("--------------------")
    print(f"Source file:             {kpi_csv}")
    print(f"Rows read:               {rows_read}")
    print(f"Unique readings stored:  {unique_stored}")
    print(f"Duplicates encountered:  {duplicates_encountered}")
    print(f"Rows replaced:           {rows_replaced}")
    print(f"Rows ignored:            {rows_ignored}")
    print(f"Invalid rows:            {invalid_rows}")
    print(f"Database size:           {db_size_mb:.2f} MB")
    print(f"Build duration:          {elapsed:.2f} s")
    print(f"Validation:              {'PASS' if passed else 'FAIL'}")
    for issue in issues:
        print(f"Validation issue:        {issue}")

    return 0 if passed else 1


def apply_late_data(data_dir: Path, late_csv: Path) -> int:
    """Stream late CSV and apply R1 conditional upserts to data/state.db in a single transaction."""
    state_db = data_dir / "state.db"
    if not state_db.exists():
        print(f"Error: State database not found at {state_db}. Run --build-state first.")
        return 1
    if not late_csv.exists():
        print(f"Error: Late input file not found at {late_csv}.")
        return 1

    rows_read = 0
    valid_rows = 0
    added = 0
    replaced = 0
    ignored = 0
    invalid = 0
    rows_before = 0
    rows_after = 0
    dup_pass = False
    r1_pass = False
    tx_status = "ROLLED BACK"

    conn = sqlite3.connect(str(state_db))
    try:
        rows_before = conn.execute("SELECT COUNT(*) FROM readings;").fetchone()[0]
        conn.execute("BEGIN;")

        with open(late_csv, mode="r", newline="", encoding="utf-8") as f:
            for row_num, row in enumerate(csv.DictReader(f), start=2):
                rows_read += 1
                parsed = _parse_row(row)
                if parsed is None:
                    invalid += 1
                    print(f"Invalid row at line {row_num}: {row}")
                    continue

                valid_rows += 1
                cell_id, site_id, ts_iso, ingest_seq, dl_bytes, avail_sec, prb_util = parsed
                existing = conn.execute(
                    "SELECT ingest_seq FROM readings WHERE cell_id = ? AND ts = ?;",
                    (cell_id, ts_iso),
                ).fetchone()

                if existing is None:
                    added += 1
                    conn.execute(
                        UPSERT_SQL,
                        (cell_id, site_id, ts_iso, ingest_seq, dl_bytes, avail_sec, prb_util),
                    )
                elif ingest_seq > existing[0]:
                    replaced += 1
                    conn.execute(
                        UPSERT_SQL,
                        (cell_id, site_id, ts_iso, ingest_seq, dl_bytes, avail_sec, prb_util),
                    )
                else:
                    ignored += 1

        dup_keys = conn.execute(
            "SELECT COUNT(*) FROM (SELECT 1 FROM readings GROUP BY cell_id, ts HAVING COUNT(*) > 1);"
        ).fetchone()[0]
        dup_pass = dup_keys == 0
        r1_pass = (added + replaced + ignored) == valid_rows
        rows_after = conn.execute("SELECT COUNT(*) FROM readings;").fetchone()[0]

        if dup_pass and r1_pass:
            conn.commit()
            tx_status = "COMMITTED"
        else:
            conn.rollback()
            tx_status = "ROLLED BACK"
    except Exception as exc:
        conn.rollback()
        tx_status = "ROLLED BACK"
        print(f"Error applying late data: {exc}")
        return 1
    finally:
        conn.close()

    print("LATE DATA APPLICATION")
    print("---------------------")
    print(f"State database:       {state_db}")
    print(f"Late input:            {late_csv}")
    print()
    print(f"Rows read:             {rows_read}")
    print(f"Valid rows:            {valid_rows}")
    print(f"Added:                 {added}")
    print(f"Replaced:              {replaced}")
    print(f"Ignored:               {ignored}")
    print(f"Invalid:               {invalid}")
    print()
    print(f"Rows before:           {rows_before}")
    print(f"Rows after:            {rows_after}")
    print()
    print(f"Duplicate key check:   {'PASS' if dup_pass else 'FAIL'}")
    print(f"R1 validation:         {'PASS' if r1_pass else 'FAIL'}")
    print(f"Transaction:           {tx_status}")

    return 0 if (dup_pass and r1_pass) else 1


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Persistent SQLite state manager.")
    parser.add_argument(
        "--build-state",
        action="store_true",
        help="Build data/state.db from data/kpi_5min.csv.",
    )
    parser.add_argument(
        "--apply",
        type=Path,
        default=None,
        help="Apply a late KPI CSV file to data/state.db.",
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=Path("data"),
        help="Path to data directory (default: data).",
    )
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.build_state:
        return build_state(args.data)
    if args.apply is not None:
        return apply_late_data(args.data, args.apply)
    print("No action specified. Use --build-state or --apply <csv>.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
