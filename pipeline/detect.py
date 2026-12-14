"""Incident detection (R4), site-level merging (R5), and maintenance classification (R6)."""

import csv
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pipeline.reader import extract_site_id
from pipeline.utils.timestamps import parse_utc_ts

IST = timezone(timedelta(hours=5, minutes=30))
INTERVAL_STEP = timedelta(minutes=5)


def detect_down_streaks(
    cell_readings: Dict[str, List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """R4: Detect qualifying down streaks (>= 2 consecutive 5-min intervals with avail_sec == 0)."""
    streaks: List[Dict[str, Any]] = []

    for cell_id in sorted(cell_readings.keys()):
        site_id = extract_site_id(cell_id)
        streak_start: Optional[datetime] = None
        streak_last: Optional[datetime] = None
        streak_count = 0

        for reading in cell_readings[cell_id]:
            ts_dt = parse_utc_ts(reading["ts"])
            is_down = reading.get("avail_sec") == 0

            if is_down:
                if streak_count > 0 and ts_dt == streak_last + INTERVAL_STEP:
                    streak_last = ts_dt
                    streak_count += 1
                else:
                    if streak_count >= 2 and streak_start is not None and streak_last is not None:
                        streaks.append(
                            {
                                "site_id": site_id,
                                "cell_id": cell_id,
                                "start": streak_start,
                                "end": streak_last + INTERVAL_STEP,
                            }
                        )
                    streak_start = ts_dt
                    streak_last = ts_dt
                    streak_count = 1
            else:
                if streak_count >= 2 and streak_start is not None and streak_last is not None:
                    streaks.append(
                        {
                            "site_id": site_id,
                            "cell_id": cell_id,
                            "start": streak_start,
                            "end": streak_last + INTERVAL_STEP,
                        }
                    )
                streak_start = None
                streak_last = None
                streak_count = 0

        if streak_count >= 2 and streak_start is not None and streak_last is not None:
            streaks.append(
                {
                    "site_id": site_id,
                    "cell_id": cell_id,
                    "start": streak_start,
                    "end": streak_last + INTERVAL_STEP,
                }
            )

    return streaks


def merge_site_incidents(streaks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """R5: Group qualifying down streaks by site_id and merge overlapping intervals."""
    by_site: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for s in streaks:
        by_site[s["site_id"]].append(s)

    incidents: List[Dict[str, Any]] = []
    for site_id in sorted(by_site.keys()):
        site_streaks = sorted(
            by_site[site_id],
            key=lambda x: (x["start"], x["end"], x["cell_id"]),
        )
        curr_start = site_streaks[0]["start"]
        curr_end = site_streaks[0]["end"]
        curr_cells = {site_streaks[0]["cell_id"]}

        for s in site_streaks[1:]:
            # Merge only when intervals strictly overlap (not merely adjacent)
            if s["start"] < curr_end:
                if s["end"] > curr_end:
                    curr_end = s["end"]
                curr_cells.add(s["cell_id"])
            else:
                incidents.append(
                    {
                        "site_id": site_id,
                        "cells": sorted(curr_cells),
                        "start": curr_start,
                        "end": curr_end,
                    }
                )
                curr_start = s["start"]
                curr_end = s["end"]
                curr_cells = {s["cell_id"]}

        incidents.append(
            {
                "site_id": site_id,
                "cells": sorted(curr_cells),
                "start": curr_start,
                "end": curr_end,
            }
        )

    incidents.sort(key=lambda inc: (inc["start"], inc["site_id"]))
    return incidents


def load_maintenance_windows(maintenance_csv: Path) -> List[Dict[str, Any]]:
    """Load maintenance windows from CSV and convert IST timestamps to UTC."""
    windows: List[Dict[str, Any]] = []
    if not maintenance_csv.exists():
        return windows

    with open(maintenance_csv, mode="r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            start_naive = datetime.fromisoformat(row["start_ist"].strip())
            end_naive = datetime.fromisoformat(row["end_ist"].strip())
            start_utc = start_naive.replace(tzinfo=IST).astimezone(timezone.utc)
            end_utc = end_naive.replace(tzinfo=IST).astimezone(timezone.utc)
            ticket = (row.get("ticket") or "").strip() or None
            windows.append(
                {
                    "site_id": row["site_id"].strip(),
                    "ticket": ticket,
                    "start_utc": start_utc,
                    "end_utc": end_utc,
                }
            )
    return windows


def classify_incidents(
    incidents: List[Dict[str, Any]],
    windows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """R6: Classify each incident as planned only if fully contained in a same-site maintenance window."""
    windows_by_site: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for w in windows:
        windows_by_site[w["site_id"]].append(w)

    classified: List[Dict[str, Any]] = []
    for inc in incidents:
        matched_ticket: Optional[str] = None
        is_planned = False
        for w in windows_by_site.get(inc["site_id"], []):
            if w["start_utc"] <= inc["start"] and inc["end"] <= w["end_utc"]:
                is_planned = True
                matched_ticket = w["ticket"]
                break

        classified.append(
            {
                "site_id": inc["site_id"],
                "cells": inc["cells"],
                "start": inc["start"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "end": inc["end"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "planned": is_planned,
                "ticket": matched_ticket,
            }
        )
    return classified


def detect_and_export_incidents(
    cell_readings: Dict[str, List[Dict[str, Any]]],
    maintenance_csv: Path,
    output_path: Path,
) -> Tuple[int, List[Dict[str, Any]]]:
    """Run R4-R6 and write incidents.json. Returns (streak_count, classified_incidents)."""
    streaks = detect_down_streaks(cell_readings)
    merged = merge_site_incidents(streaks)
    windows = load_maintenance_windows(maintenance_csv)
    classified = classify_incidents(merged, windows)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, mode="w", encoding="utf-8") as f:
        json.dump(classified, f, indent=2)

    return len(streaks), classified
