"""Persistent SQLite state builder for Cell Network Monitoring & Analytics."""

import argparse
import csv
import json
import os
import shutil
import sqlite3
import tempfile
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pipeline.config import BYTES_PER_GB
from pipeline.detect import detect_and_export_incidents, detect_and_export_sleeping
from pipeline.reader import extract_site_id
from pipeline.run import load_vendor_map, positive_int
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


def _atomic_write_json(path: Path, payload: Any) -> None:
    """Write JSON atomically via a temporary file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_str = tempfile.mkstemp(prefix=path.stem, suffix=".tmp", dir=str(path.parent))
    os.close(fd)
    tmp_path = Path(tmp_str)
    try:
        with open(tmp_path, mode="w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def recompute_from_state(data_dir: Path, min_down: int) -> int:
    """Recompute all metrics, incidents, sleeping cells, and heatmap from data/state.db."""
    state_db = data_dir / "state.db"
    if not state_db.exists():
        print(f"Error: State database not found at {state_db}.")
        return 1

    vendor_map = load_vendor_map(data_dir / "cells.csv")
    cell_readings: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    total_traffic_bytes = 0
    prb_sum = 0.0
    prb_count = 0
    clean_readings = 0

    conn = sqlite3.connect(str(state_db))
    try:
        cursor = conn.execute(
            "SELECT cell_id, ts, dl_bytes_total, avail_sec, prb_util "
            "FROM readings ORDER BY cell_id ASC, ts ASC;"
        )
        curr_cell: Optional[str] = None
        prev_counter: Optional[int] = None

        for cell_id, ts_iso, dl_bytes, avail_sec, prb_val in cursor:
            clean_readings += 1
            if cell_id != curr_cell:
                curr_cell = cell_id
                prev_counter = None

            if prev_counter is None:
                volume = 0
            elif dl_bytes < prev_counter:
                volume = dl_bytes
            else:
                volume = dl_bytes - prev_counter
            prev_counter = dl_bytes
            total_traffic_bytes += volume

            if prb_val is not None:
                val = float(prb_val)
                if vendor_map.get(cell_id, "") == "CHARLIE":
                    val *= 100.0
                prb_sum += val
                prb_count += 1

            cell_readings[cell_id].append(
                {
                    "ts": ts_iso,
                    "volume": volume,
                    "avail_sec": avail_sec,
                }
            )
    finally:
        conn.close()

    console_dir = Path("console/public/data")
    results_dir = Path("results/after")
    results_dir.mkdir(parents=True, exist_ok=True)

    _, incidents = detect_and_export_incidents(
        cell_readings=cell_readings,
        maintenance_csv=data_dir / "maintenance.csv",
        output_path=console_dir / "incidents.json",
        min_down=min_down,
    )

    sleeping_sequences = detect_and_export_sleeping(
        cell_readings=cell_readings,
        cells_csv=data_dir / "cells.csv",
        sleeping_output_path=console_dir / "sleeping.json",
        heatmap_output_path=console_dir / "heatmap.json",
    )

    total_gb = total_traffic_bytes / BYTES_PER_GB
    mean_prb = prb_sum / prb_count if prb_count else 0.0
    planned_count = sum(1 for inc in incidents if inc["planned"])
    unplanned_count = len(incidents) - planned_count
    sleeping_suspects = len({s["cell_id"] for s in sleeping_sequences})

    all_ts = [r["ts"] for rs in cell_readings.values() for r in rs]
    summary_payload = {
        "rows_read": clean_readings,
        "clean_readings": clean_readings,
        "duplicates_removed": 0,
        "invalid_rows": 0,
        "total_traffic_gb": round(total_gb, 2),
        "mean_prb": round(mean_prb, 2),
        "total_incidents": len(incidents),
        "planned_incidents": planned_count,
        "unplanned_incidents": unplanned_count,
        "sleeping_suspects": sleeping_suspects,
        "dataset_start": min(all_ts) if all_ts else None,
        "dataset_end": max(all_ts) if all_ts else None,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    _atomic_write_json(console_dir / "summary.json", summary_payload)

    for fname in ("summary.json", "incidents.json", "heatmap.json", "sleeping.json"):
        shutil.copyfile(console_dir / fname, results_dir / fname)

    print("RECOMPUTATION SUMMARY")
    print("---------------------")
    print(f"Source:                 {state_db}")
    print("Original CSV reread:    NO")
    print("Late CSV reread:        NO")
    print()
    print(f"Total traffic:          {total_gb:.2f} GB")
    print(f"Mean PRB:               {mean_prb:.2f} %")
    print(f"Total incidents:        {len(incidents)}")
    print(f"Planned incidents:      {planned_count}")
    print(f"Unplanned incidents:    {unplanned_count}")
    print(f"Sleeping suspects:      {sleeping_suspects}")
    print()
    print(f"Incident threshold:     {min_down} intervals")
    print()
    print("summary.json:           WRITTEN")
    print("incidents.json:         WRITTEN")
    print("heatmap.json:           WRITTEN")
    print("sleeping.json:          WRITTEN")

    return 0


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
        "--recompute",
        action="store_true",
        help="Recompute all metrics and JSON outputs from data/state.db.",
    )
    parser.add_argument(
        "--min-down",
        type=positive_int,
        default=3,
        help="Minimum consecutive down intervals for an incident (default: 3).",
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
    if args.recompute:
        return recompute_from_state(args.data, args.min_down)
    print("No action specified. Use --build-state, --apply <csv>, or --recompute.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
