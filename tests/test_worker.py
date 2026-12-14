"""Tests for multiprocessing worker logic (R1, R2, R3, R7)."""

import unittest

from pipeline.worker import WorkerState


def make_row(seq, ts, cell_id, dl_bytes, prb="", avail="300"):
    return {
        "ingest_seq": str(seq),
        "ts": ts,
        "cell_id": cell_id,
        "dl_bytes_total": str(dl_bytes),
        "prb_util": str(prb),
        "avail_sec": str(avail),
    }


class TestWorkerState(unittest.TestCase):
    def test_r1_duplicate_readings_highest_ingest_seq(self):
        ws = WorkerState({"MH1-1": "ALPHA"})
        ws.process_batch([
            make_row(10, "2026-12-07T00:00:00Z", "MH1-1", 1000, "10.0"),
            make_row(25, "2026-12-07T00:00:00Z", "MH1-1", 2000, "20.0"),
            make_row(15, "2026-12-07T00:00:00Z", "MH1-1", 1500, "15.0"),
        ])
        ws.flush()
        res = ws.to_result()
        self.assertEqual(res["clean_readings"], 1)
        self.assertEqual(res["duplicates_removed"], 2)
        self.assertEqual(res["prb_sum"], 20.0)

    def test_r2_late_arriving_within_two_hours_and_beyond_watermark(self):
        ws = WorkerState({"MH1-1": "ALPHA"})
        # Batch 1: 00:00 and 02:00 (00:00 is NOT < 02:00 - 2h = 00:00, so both stay buffered)
        ws.process_batch([
            make_row(1, "2026-12-07T00:00:00Z", "MH1-1", 1000, "10.0"),
            make_row(2, "2026-12-07T02:00:00Z", "MH1-1", 2000, "20.0"),
        ])
        self.assertEqual(ws.clean_readings, 0)

        # Batch 2: late reading for 00:00 with higher seq, plus 02:05 which pushes watermark to 00:05
        # Now 00:00 < 00:05, so 00:00 is finalized with the late reading!
        ws.process_batch([
            make_row(5, "2026-12-07T00:00:00Z", "MH1-1", 1200, "12.0"),
            make_row(3, "2026-12-07T02:05:00Z", "MH1-1", 2500, "25.0"),
        ])
        self.assertEqual(ws.clean_readings, 1)
        self.assertEqual(ws.cell_readings["MH1-1"][0]["ts"], "2026-12-07T00:00:00Z")
        self.assertEqual(ws.prb_sum, 12.0)

        # End-of-stream flush processes remaining 02:00 and 02:05
        ws.flush()
        self.assertEqual(ws.clean_readings, 3)
        self.assertEqual([r["ts"] for r in ws.cell_readings["MH1-1"]], [
            "2026-12-07T00:00:00Z",
            "2026-12-07T02:00:00Z",
            "2026-12-07T02:05:00Z",
        ])

    def test_r3_traffic_first_reading_normal_diff_and_counter_restart(self):
        ws = WorkerState({"MH1-1": "ALPHA"})
        ws.process_batch([
            make_row(1, "2026-12-07T00:00:00Z", "MH1-1", 1000),
            make_row(2, "2026-12-07T00:05:00Z", "MH1-1", 2500),
            make_row(3, "2026-12-07T00:10:00Z", "MH1-1", 400),  # Counter restart
        ])
        ws.flush()
        volumes = [r["volume"] for r in ws.cell_readings["MH1-1"]]
        self.assertEqual(volumes, [0, 1500, 400])
        self.assertEqual(ws.total_traffic_bytes, 1900)

    def test_r7_charlie_prb_conversion_and_empty_exclusion(self):
        ws = WorkerState({"MH1-1": "CHARLIE", "MH1-2": "BRAVO"})
        ws.process_batch([
            make_row(1, "2026-12-07T00:00:00Z", "MH1-1", 100, "0.45"),
            make_row(2, "2026-12-07T00:05:00Z", "MH1-1", 200, ""),
            make_row(3, "2026-12-07T00:00:00Z", "MH1-2", 100, "55.0"),
        ])
        ws.flush()
        self.assertEqual(ws.prb_count, 2)
        self.assertAlmostEqual(ws.prb_sum, 100.0)

    def test_r1_equal_ingest_seq_tie_breaking(self):
        ws = WorkerState({"MH1-1": "ALPHA"})
        ws.process_batch([
            make_row(10, "2026-12-07T00:00:00Z", "MH1-1", 1000, "10.0"),
            make_row(10, "2026-12-07T00:00:00Z", "MH1-1", 2000, "20.0"),
        ])
        ws.flush()
        self.assertEqual(ws.clean_readings, 1)
        self.assertEqual(ws.duplicates_removed, 1)
        self.assertEqual(ws.prb_sum, 10.0)

    def test_r7_invalid_numeric_prb_excluded(self):
        ws = WorkerState({"MH1-1": "ALPHA"})
        ws.process_batch([
            make_row(1, "2026-12-07T00:00:00Z", "MH1-1", 100, "not_a_number"),
            make_row(2, "2026-12-07T00:05:00Z", "MH1-1", 200, "30.0"),
        ])
        ws.flush()
        self.assertEqual(ws.prb_count, 1)
        self.assertEqual(ws.prb_sum, 30.0)

    def test_missing_intervals_not_treated_as_down(self):
        ws = WorkerState({"MH1-1": "ALPHA"})
        ws.process_batch([
            make_row(1, "2026-12-07T00:00:00Z", "MH1-1", 100, "10.0", "300"),
            make_row(2, "2026-12-07T00:10:00Z", "MH1-1", 200, "10.0", "300"),
        ])
        ws.flush()
        # Only 2 readings exist; missing 00:05 is not fabricated as avail_sec=0
        self.assertEqual(len(ws.cell_readings["MH1-1"]), 2)


if __name__ == "__main__":
    unittest.main()
