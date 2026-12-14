"""Main CLI entry point and orchestrator for the Cell Network Monitoring & Analytics pipeline."""

import argparse
import csv
import json
import multiprocessing
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

from pipeline.config import BYTES_PER_GB, DEFAULT_WORKERS, QUEUE_MAXSIZE
from pipeline.detect import detect_and_export_incidents, detect_and_export_sleeping
from pipeline.reader import stream_kpi_csv
from pipeline.worker import worker_main


def positive_int(value: str) -> int:
    """Validate that a CLI argument is a positive integer."""
    try:
        ivalue = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid integer value: {value}") from exc
    if ivalue < 1:
        raise argparse.ArgumentTypeError(f"Worker count must be >= 1, got {ivalue}")
    return ivalue


def parse_args(argv=None):
    """Parse command-line arguments for the pipeline."""
    parser = argparse.ArgumentParser(
        description="Cell Network Monitoring & Analytics streaming pipeline."
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=Path("data"),
        help="Path to the directory containing input CSV files (default: data).",
    )
    parser.add_argument(
        "--workers",
        type=positive_int,
        default=DEFAULT_WORKERS,
        help="Number of parallel worker processes (default: 1).",
    )
    return parser.parse_args(argv)


def load_vendor_map(cells_csv: Path) -> Dict[str, str]:
    """Load cell_id -> vendor mapping from cells.csv."""
    vendor_map: Dict[str, str] = {}
    with open(cells_csv, mode="r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            vendor_map[row["cell_id"].strip()] = row["vendor"].strip()
    return vendor_map


def run_pipeline(data_dir: Path, workers: int) -> Dict[str, object]:
    """Execute the streaming reader and multiprocessing workers, returning merged results."""
    start_time = time.perf_counter()

    vendor_map = load_vendor_map(data_dir / "cells.csv")
    kpi_csv = data_dir / "kpi_5min.csv"

    queues = [multiprocessing.Queue(maxsize=QUEUE_MAXSIZE) for _ in range(workers)]
    result_queue = multiprocessing.Queue()

    processes = [
        multiprocessing.Process(
            target=worker_main,
            args=(queues[i], result_queue, vendor_map),
        )
        for i in range(workers)
    ]

    for p in processes:
        p.start()

    rows_read = 0
    invalid_rows = 0
    try:
        rows_read, invalid_rows = stream_kpi_csv(kpi_csv, queues, workers)

        clean_readings = 0
        duplicates_removed = 0
        total_traffic_bytes = 0
        prb_sum = 0.0
        prb_count = 0
        cell_readings = {}

        for _ in range(workers):
            res = result_queue.get()
            clean_readings += res["clean_readings"]
            duplicates_removed += res["duplicates_removed"]
            total_traffic_bytes += res["total_traffic_bytes"]
            prb_sum += res["prb_sum"]
            prb_count += res["prb_count"]
            cell_readings.update(res["cell_readings"])

        for p in processes:
            p.join()
            if p.exitcode != 0:
                raise RuntimeError(f"Worker process {p.pid} exited with code {p.exitcode}")
    finally:
        for p in processes:
            if p.is_alive():
                p.terminate()
                p.join()
        for q in queues:
            q.close()
            q.join_thread()
        result_queue.close()
        result_queue.join_thread()

    elapsed = time.perf_counter() - start_time
    total_gb = total_traffic_bytes / BYTES_PER_GB
    mean_prb = prb_sum / prb_count if prb_count else 0.0
    rows_per_sec = rows_read / elapsed if elapsed > 0 else 0.0

    streak_count, incidents = detect_and_export_incidents(
        cell_readings=cell_readings,
        maintenance_csv=data_dir / "maintenance.csv",
        output_path=Path("console/public/data/incidents.json"),
    )

    sleeping_sequences = detect_and_export_sleeping(
        cell_readings=cell_readings,
        cells_csv=data_dir / "cells.csv",
        sleeping_output_path=Path("console/public/data/sleeping.json"),
        heatmap_output_path=Path("console/public/data/heatmap.json"),
    )

    planned_count = sum(1 for inc in incidents if inc["planned"])
    unplanned_count = len(incidents) - planned_count
    sleeping_suspect_cells = len({s["cell_id"] for s in sleeping_sequences})
    all_ts = [r["ts"] for rs in cell_readings.values() for r in rs]
    dataset_start = min(all_ts) if all_ts else None
    dataset_end = max(all_ts) if all_ts else None

    summary_payload = {
        "rows_read": rows_read,
        "clean_readings": clean_readings,
        "duplicates_removed": duplicates_removed,
        "invalid_rows": invalid_rows,
        "total_traffic_gb": round(total_gb, 2),
        "mean_prb": round(mean_prb, 2),
        "total_incidents": len(incidents),
        "planned_incidents": planned_count,
        "unplanned_incidents": unplanned_count,
        "sleeping_suspects": sleeping_suspect_cells,
        "dataset_start": dataset_start,
        "dataset_end": dataset_end,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    summary_path = Path("console/public/data/summary.json")
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with open(summary_path, mode="w", encoding="utf-8") as f:
        json.dump(summary_payload, f, indent=2)

    return {
        "workers": workers,
        "rows_read": rows_read,
        "clean_readings": clean_readings,
        "duplicates_removed": duplicates_removed,
        "invalid_rows": invalid_rows,
        "total_traffic_bytes": total_traffic_bytes,
        "total_gb": total_gb,
        "prb_sum": prb_sum,
        "prb_count": prb_count,
        "mean_prb": mean_prb,
        "elapsed": elapsed,
        "rows_per_sec": rows_per_sec,
        "cell_readings": cell_readings,
        "streak_count": streak_count,
        "incidents": incidents,
        "sleeping_sequences": sleeping_sequences,
    }


def print_summary(summary: Dict[str, object]) -> None:
    """Print the formatted pipeline execution summary."""
    print("========================================")
    print("       CELL NETWORK PIPELINE")
    print("========================================")
    print()
    print(f"Workers              : {summary['workers']}")
    print(f"Rows Read            : {summary['rows_read']}")
    print(f"Clean Readings       : {summary['clean_readings']}")
    print(f"Duplicates Removed  : {summary['duplicates_removed']}")
    print(f"Invalid Rows         : {summary['invalid_rows']}")
    print()
    print(f"Total Traffic        : {summary['total_gb']:.2f} GB")
    print(f"Mean PRB Utilization : {summary['mean_prb']:.2f} %")
    print()
    print(f"Elapsed Time         : {summary['elapsed']:.2f} seconds")
    print(f"Processing Speed     : {summary['rows_per_sec']:.2f} rows/sec")
    print()
    print("Pipeline Status      : SUCCESS")
    print("========================================")


def main(argv=None) -> int:
    """CLI entry point."""
    args = parse_args(argv)
    summary = run_pipeline(args.data, args.workers)
    print_summary(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
