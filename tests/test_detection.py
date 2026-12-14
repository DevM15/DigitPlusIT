"""Tests for incident detection (R4), site-level merging (R5), and maintenance classification (R6)."""

import csv
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pipeline.detect import (
    build_heatmap,
    classify_incidents,
    detect_down_streaks,
    detect_sleeping_cells,
    load_maintenance_windows,
    merge_site_incidents,
)


def _reading(ts, avail_sec):
    return {"ts": ts, "volume": 0, "avail_sec": avail_sec}


class TestDetection(unittest.TestCase):
    def test_r4_two_consecutive_down_intervals(self):
        cell_readings = {
            "MH1-1": [
                _reading("2026-12-07T10:00:00Z", 0),
                _reading("2026-12-07T10:05:00Z", 0),
                _reading("2026-12-07T10:10:00Z", 300),
            ]
        }
        streaks = detect_down_streaks(cell_readings)
        self.assertEqual(len(streaks), 1)
        self.assertEqual(streaks[0]["start"], datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc))
        self.assertEqual(streaks[0]["end"], datetime(2026, 12, 7, 10, 10, tzinfo=timezone.utc))

    def test_r4_single_down_interval_ignored(self):
        cell_readings = {
            "MH1-1": [
                _reading("2026-12-07T10:00:00Z", 300),
                _reading("2026-12-07T10:05:00Z", 0),
                _reading("2026-12-07T10:10:00Z", 300),
            ]
        }
        self.assertEqual(detect_down_streaks(cell_readings), [])

    def test_r4_missing_interval_breaks_streak(self):
        cell_readings = {
            "MH1-1": [
                _reading("2026-12-07T10:00:00Z", 0),
                # 10:05 missing
                _reading("2026-12-07T10:10:00Z", 0),
            ]
        }
        self.assertEqual(detect_down_streaks(cell_readings), [])

    def test_r5_overlapping_and_non_overlapping_same_site(self):
        streaks = [
            {
                "site_id": "MH1",
                "cell_id": "MH1-1",
                "start": datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc),
                "end": datetime(2026, 12, 7, 10, 15, tzinfo=timezone.utc),
            },
            {
                "site_id": "MH1",
                "cell_id": "MH1-2",
                "start": datetime(2026, 12, 7, 10, 10, tzinfo=timezone.utc),
                "end": datetime(2026, 12, 7, 10, 25, tzinfo=timezone.utc),
            },
            {
                "site_id": "MH1",
                "cell_id": "MH1-3",
                "start": datetime(2026, 12, 7, 11, 0, tzinfo=timezone.utc),
                "end": datetime(2026, 12, 7, 11, 15, tzinfo=timezone.utc),
            },
        ]
        incidents = merge_site_incidents(streaks)
        self.assertEqual(len(incidents), 2)
        self.assertEqual(incidents[0]["cells"], ["MH1-1", "MH1-2"])
        self.assertEqual(incidents[0]["start"], datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc))
        self.assertEqual(incidents[0]["end"], datetime(2026, 12, 7, 10, 25, tzinfo=timezone.utc))
        self.assertEqual(incidents[1]["cells"], ["MH1-3"])

    def test_r5_different_sites_remain_separate(self):
        streaks = [
            {
                "site_id": "MH1",
                "cell_id": "MH1-1",
                "start": datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc),
                "end": datetime(2026, 12, 7, 10, 15, tzinfo=timezone.utc),
            },
            {
                "site_id": "MH2",
                "cell_id": "MH2-1",
                "start": datetime(2026, 12, 7, 10, 5, tzinfo=timezone.utc),
                "end": datetime(2026, 12, 7, 10, 20, tzinfo=timezone.utc),
            },
        ]
        incidents = merge_site_incidents(streaks)
        self.assertEqual(len(incidents), 2)

    def test_r6_ist_to_utc_and_classification(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            m_csv = Path(tmpdir) / "maintenance.csv"
            with open(m_csv, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["ticket", "site_id", "activity", "start_ist", "end_ist"])
                # 02:30 IST -> 21:00 UTC (prev day); 04:30 IST -> 23:00 UTC (prev day)
                w.writerow(["CHG-100", "MH1", "Upgrade", "2026-12-08 02:30", "2026-12-08 04:30"])

            windows = load_maintenance_windows(m_csv)
            self.assertEqual(windows[0]["start_utc"], datetime(2026, 12, 7, 21, 0, tzinfo=timezone.utc))
            self.assertEqual(windows[0]["end_utc"], datetime(2026, 12, 7, 23, 0, tzinfo=timezone.utc))

            incidents = [
                # Fully contained
                {
                    "site_id": "MH1",
                    "cells": ["MH1-1"],
                    "start": datetime(2026, 12, 7, 21, 10, tzinfo=timezone.utc),
                    "end": datetime(2026, 12, 7, 22, 0, tzinfo=timezone.utc),
                },
                # Partial overlap
                {
                    "site_id": "MH1",
                    "cells": ["MH1-2"],
                    "start": datetime(2026, 12, 7, 22, 50, tzinfo=timezone.utc),
                    "end": datetime(2026, 12, 7, 23, 10, tzinfo=timezone.utc),
                },
                # Outside all windows
                {
                    "site_id": "MH1",
                    "cells": ["MH1-3"],
                    "start": datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc),
                    "end": datetime(2026, 12, 7, 12, 15, tzinfo=timezone.utc),
                },
                # Different site
                {
                    "site_id": "MH2",
                    "cells": ["MH2-1"],
                    "start": datetime(2026, 12, 7, 21, 10, tzinfo=timezone.utc),
                    "end": datetime(2026, 12, 7, 22, 0, tzinfo=timezone.utc),
                },
            ]
            classified = classify_incidents(incidents, windows)
            self.assertTrue(classified[0]["planned"])
            self.assertEqual(classified[0]["ticket"], "CHG-100")
            self.assertFalse(classified[1]["planned"])
            self.assertIsNone(classified[1]["ticket"])
            self.assertFalse(classified[2]["planned"])
            self.assertFalse(classified[3]["planned"])

    def test_sleeping_cell_6_slots_vs_5_slots_and_exact_5_percent(self):
        base = datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc)
        readings = []
        # Populate Day 1 (slots 0..20) and Day 2 (slots 288..308)
        for i in range(20):
            ts1 = (base + timedelta(minutes=i * 5)).strftime("%Y-%m-%dT%H:%M:%SZ")
            readings.append({"ts": ts1, "volume": 10_000_000, "avail_sec": 300})
        for i in range(20):
            ts2 = (base + timedelta(minutes=(288 + i) * 5)).strftime("%Y-%m-%dT%H:%M:%SZ")
            # Slots 2..7 (6 slots): 200_000 (2% < 5%) -> sleeping!
            # Slot 10..14 (5 slots): 200_000 (5 slots < 6) -> NOT sleeping
            # Slot 16: 500_000 (exact 5%) -> NOT sleeping
            if 2 <= i <= 7 or 10 <= i <= 14:
                vol = 200_000
            elif i == 16:
                vol = 500_000
            else:
                vol = 10_000_000
            readings.append({"ts": ts2, "volume": vol, "avail_sec": 300})

        seqs, slots_by_cell = detect_sleeping_cells({"MH1-1": readings}, {"MH1-1": None})
        self.assertEqual(len(seqs), 1)
        self.assertEqual(seqs[0]["duration_minutes"], 30)
        self.assertEqual(seqs[0]["start"], "2026-12-08T00:10:00Z")
        self.assertEqual(seqs[0]["end"], "2026-12-08T00:40:00Z")

        heatmap = build_heatmap({"MH1-1": readings}, {"MH1-1": None}, slots_by_cell)
        self.assertEqual(len(heatmap["MH1-1"]), 576)
        self.assertEqual(heatmap["MH1-1"][290:296], "444444")

    def test_sleeping_exclusions_outage_gap_decomm_baseline(self):
        base = datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc)
        readings = []
        for i in range(15):
            ts1 = (base + timedelta(minutes=i * 5)).strftime("%Y-%m-%dT%H:%M:%SZ")
            readings.append({"ts": ts1, "volume": 10_000_000, "avail_sec": 300})
        for i in range(15):
            if i == 5:
                continue  # Missing Day 2 slot 5 breaks sequence & excludes slot 6
            ts2 = (base + timedelta(minutes=(288 + i) * 5)).strftime("%Y-%m-%dT%H:%M:%SZ")
            avail = 0 if i == 10 else 300
            readings.append({"ts": ts2, "volume": 100_000, "avail_sec": avail})

        seqs, _ = detect_sleeping_cells({"MH1-1": readings}, {"MH1-1": None})
        self.assertEqual(seqs, [])

        # Decommissioned cell excluded
        decomm_ts = base + timedelta(hours=24)
        seqs_decomm, _ = detect_sleeping_cells({"MH1-1": readings}, {"MH1-1": decomm_ts})
        self.assertEqual(seqs_decomm, [])


if __name__ == "__main__":
    unittest.main()
