"""Tests for streaming CSV reader and multi-worker determinism."""

import csv
import queue
import tempfile
import unittest
from pathlib import Path

from pipeline.reader import assign_worker, extract_site_id, stream_kpi_csv
from pipeline.run import run_pipeline


class TestReader(unittest.TestCase):
    def test_extract_site_id(self):
        self.assertEqual(extract_site_id("MH4471-2"), "MH4471")
        self.assertEqual(extract_site_id("SITE-A-1"), "SITE-A")

    def test_assign_worker_deterministic(self):
        w1 = assign_worker("MH4471", 4)
        w2 = assign_worker("MH4471", 4)
        self.assertEqual(w1, w2)
        self.assertTrue(0 <= w1 < 4)

    def test_stream_kpi_csv_batches_and_sentinels(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "kpi_5min.csv"
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["ingest_seq", "ts", "cell_id", "dl_bytes_total", "prb_util", "rrc_conn", "drop_calls", "call_attempts", "avail_sec"])
                for i in range(5):
                    writer.writerow([i + 1, "2026-12-07T00:00:00Z", f"MH100{i}-1", 1000, 10.0, 5, 0, 10, 300])

            queues = [queue.Queue(maxsize=10) for _ in range(2)]
            rows_read, invalid_rows = stream_kpi_csv(csv_path, queues, workers=2, batch_size=2)
            self.assertEqual(rows_read, 5)
            self.assertEqual(invalid_rows, 0)

            for q in queues:
                items = []
                while True:
                    item = q.get_nowait()
                    if item is None:
                        break
                    items.extend(item)
                # Every queue ends with None sentinel
                self.assertTrue(q.empty())

    def test_identical_results_1_and_4_workers(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir)
            with open(data_dir / "cells.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["cell_id", "site_id", "cluster", "vendor", "band_mhz", "status", "decommissioned_at"])
                w.writerow(["MH1001-1", "MH1001", "C1", "ALPHA", "1800", "ACTIVE", ""])
                w.writerow(["MH1001-2", "MH1001", "C1", "ALPHA", "1800", "ACTIVE", ""])
                w.writerow(["MH1002-1", "MH1002", "C1", "CHARLIE", "1800", "ACTIVE", ""])
                w.writerow(["MH1003-1", "MH1003", "C1", "BRAVO", "1800", "ACTIVE", ""])

            with open(data_dir / "kpi_5min.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["ingest_seq", "ts", "cell_id", "dl_bytes_total", "prb_util", "rrc_conn", "drop_calls", "call_attempts", "avail_sec"])
                w.writerow([1, "2026-12-07T00:00:00Z", "MH1001-1", 1000, 20.0, 5, 0, 10, 300])
                w.writerow([2, "2026-12-07T00:05:00Z", "MH1001-1", 2500, 30.0, 5, 0, 10, 300])
                w.writerow([3, "2026-12-07T00:00:00Z", "MH1001-2", 500, 10.0, 2, 0, 5, 300])
                w.writerow([4, "2026-12-07T00:00:00Z", "MH1002-1", 1000, 0.5, 4, 0, 8, 300])
                w.writerow([5, "2026-12-07T00:05:00Z", "MH1002-1", 3000, 0.25, 4, 0, 8, 300])
                w.writerow([6, "2026-12-07T00:00:00Z", "MH1003-1", 100, 40.0, 1, 0, 2, 300])

            res1 = run_pipeline(data_dir, workers=1)
            res4 = run_pipeline(data_dir, workers=4)

            for key in ("rows_read", "clean_readings", "duplicates_removed", "total_traffic_bytes", "prb_sum", "prb_count", "cell_readings"):
                self.assertEqual(res1[key], res4[key])


if __name__ == "__main__":
    unittest.main()
