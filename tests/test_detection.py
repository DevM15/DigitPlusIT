"""Tests for incident detection (R4), site-level merging (R5), and maintenance classification (R6)."""

import csv
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from pipeline.detect import (
    classify_incidents,
    detect_down_streaks,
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


if __name__ == "__main__":
    unittest.main()
