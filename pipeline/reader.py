"""Streaming CSV reader and bounded batch dispatcher."""

import csv
import zlib
from pathlib import Path
from typing import Dict, List, Tuple

from pipeline.config import BATCH_SIZE
from pipeline.utils.timestamps import parse_utc_ts


def extract_site_id(cell_id: str) -> str:
    """Extract site_id from cell_id formatted as 'SITE_ID-sector_number'."""
    return cell_id.rsplit("-", 1)[0]


def assign_worker(site_id: str, workers: int) -> int:
    """Deterministically assign a site_id to a worker index."""
    return zlib.crc32(site_id.encode("utf-8")) % workers


def _is_valid_row(row: Dict[str, str]) -> bool:
    """Validate required fields and types for a KPI CSV row."""
    try:
        cell_id = (row.get("cell_id") or "").strip()
        ts_raw = (row.get("ts") or "").strip()
        seq_raw = (row.get("ingest_seq") or "").strip()
        dl_raw = (row.get("dl_bytes_total") or "").strip()
        if not cell_id or "-" not in cell_id or not ts_raw or not seq_raw or not dl_raw:
            return False
        parse_utc_ts(ts_raw)
        int(seq_raw)
        int(dl_raw)
        return True
    except (ValueError, TypeError):
        return False


def stream_kpi_csv(
    csv_path: Path,
    queues: List,
    workers: int,
    batch_size: int = BATCH_SIZE,
) -> Tuple[int, int]:
    """Stream kpi_5min.csv row by row and dispatch batches to bounded worker queues.

    Returns (rows_read, invalid_rows).
    """
    batches: List[List[Dict[str, str]]] = [[] for _ in range(workers)]
    rows_read = 0
    invalid_rows = 0

    try:
        with open(csv_path, mode="r", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rows_read += 1
                if not _is_valid_row(row):
                    invalid_rows += 1
                    continue

                site_id = extract_site_id(row["cell_id"].strip())
                worker_id = assign_worker(site_id, workers)
                batches[worker_id].append(row)

                if len(batches[worker_id]) >= batch_size:
                    queues[worker_id].put(batches[worker_id])
                    batches[worker_id] = []

        for worker_id, batch in enumerate(batches):
            if batch:
                queues[worker_id].put(batch)
    finally:
        for q in queues:
            q.put(None)

    return rows_read, invalid_rows
