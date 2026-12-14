"""Multiprocessing workers for per-site KPI aggregation and state tracking."""

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from pipeline.config import LATE_WINDOW_HOURS
from pipeline.utils.timestamps import parse_utc_ts


class WorkerState:
    """Per-worker stateful processor implementing R1 (dedup), R2 (late rows), R3 (traffic), and R7 (PRB)."""

    def __init__(self, vendor_map: Dict[str, str]):
        self.vendor_map = vendor_map
        self.buffer: Dict[datetime, Dict[str, Dict[str, Any]]] = defaultdict(dict)
        self.newest_ts: Optional[datetime] = None

        self.prev_dl_bytes: Dict[str, int] = {}
        self.cell_readings: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

        self.clean_readings: int = 0
        self.duplicates_removed: int = 0
        self.total_traffic_bytes: int = 0
        self.prb_sum: float = 0.0
        self.prb_count: int = 0

    def process_batch(self, batch: List[Dict[str, str]]) -> None:
        """Buffer incoming rows, resolve duplicates, and finalize intervals older than the 2-hour watermark."""
        for row in batch:
            ts_raw = row["ts"].strip()
            ts_dt = parse_utc_ts(ts_raw)
            cell_id = row["cell_id"].strip()
            ingest_seq = int(row["ingest_seq"].strip())
            dl_bytes = int(row["dl_bytes_total"].strip())

            prb_raw = (row.get("prb_util") or "").strip()
            prb_val: Optional[float] = None
            if prb_raw != "":
                try:
                    prb_val = float(prb_raw)
                except ValueError:
                    prb_val = None

            avail_raw = (row.get("avail_sec") or "").strip()
            avail_sec: Optional[float] = None
            if avail_raw != "":
                try:
                    avail_sec = float(avail_raw)
                except ValueError:
                    avail_sec = None

            if self.newest_ts is None or ts_dt > self.newest_ts:
                self.newest_ts = ts_dt

            record = {
                "ts_dt": ts_dt,
                "ts": ts_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "cell_id": cell_id,
                "ingest_seq": ingest_seq,
                "dl_bytes_total": dl_bytes,
                "prb_util": prb_val,
                "avail_sec": avail_sec,
            }

            # R1: Duplicate handling per (ts, cell_id).
            # Tie-breaking policy: if ingest_seq is equal, retain the first-seen reading.
            existing = self.buffer[ts_dt].get(cell_id)
            if existing is not None:
                self.duplicates_removed += 1
                if ingest_seq > existing["ingest_seq"]:
                    self.buffer[ts_dt][cell_id] = record
            else:
                self.buffer[ts_dt][cell_id] = record

        # R2: Finalize intervals strictly older than newest_ts - 2 hours
        if self.newest_ts is not None:
            watermark = self.newest_ts - timedelta(hours=LATE_WINDOW_HOURS)
            eligible = sorted(ts for ts in self.buffer if ts < watermark)
            for ts_dt in eligible:
                self._finalize_interval(ts_dt)

    def flush(self) -> None:
        """Flush all remaining buffered intervals in chronological order at end of input."""
        for ts_dt in sorted(list(self.buffer.keys())):
            self._finalize_interval(ts_dt)

    def _finalize_interval(self, ts_dt: datetime) -> None:
        """Finalize all cell readings for a single timestamp interval."""
        cells_at_ts = self.buffer.pop(ts_dt, {})
        for cell_id in sorted(cells_at_ts.keys()):
            rec = cells_at_ts[cell_id]
            self.clean_readings += 1

            # R3: Downlink traffic volume
            curr_counter = rec["dl_bytes_total"]
            prev_counter = self.prev_dl_bytes.get(cell_id)
            if prev_counter is None:
                volume = 0
            elif curr_counter < prev_counter:
                volume = curr_counter
            else:
                volume = curr_counter - prev_counter
            self.prev_dl_bytes[cell_id] = curr_counter
            self.total_traffic_bytes += volume

            # R7: Vendor-specific PRB utilisation
            prb_val = rec["prb_util"]
            if prb_val is not None:
                vendor = self.vendor_map.get(cell_id, "")
                if vendor == "CHARLIE":
                    prb_val = prb_val * 100.0
                self.prb_sum += prb_val
                self.prb_count += 1

            # Preserve per-cell time series
            self.cell_readings[cell_id].append(
                {
                    "ts": rec["ts"],
                    "volume": volume,
                    "avail_sec": rec["avail_sec"],
                }
            )

    def to_result(self) -> Dict[str, Any]:
        """Return aggregated worker results."""
        return {
            "clean_readings": self.clean_readings,
            "duplicates_removed": self.duplicates_removed,
            "total_traffic_bytes": self.total_traffic_bytes,
            "prb_sum": self.prb_sum,
            "prb_count": self.prb_count,
            "cell_readings": dict(self.cell_readings),
        }


def worker_main(task_queue, result_queue, vendor_map: Dict[str, str]) -> None:
    """Entry point for each multiprocessing worker."""
    state = WorkerState(vendor_map)
    while True:
        batch = task_queue.get()
        if batch is None:
            break
        state.process_batch(batch)
    state.flush()
    result_queue.put(state.to_result())
