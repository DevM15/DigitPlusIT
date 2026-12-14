"""Incident detection (R4), site-level merging (R5), and maintenance classification (R6)."""

import csv
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pipeline.config import (
    SLEEPING_MIN_CONSECUTIVE_SLOTS,
    SLEEPING_MIN_DAY1_BYTES,
    SLEEPING_TRAFFIC_RATIO,
    SLOTS_PER_DAY,
    SLOT_DURATION_MINUTES,
    TOTAL_SLOTS,
)
from pipeline.reader import extract_site_id
from pipeline.utils.timestamps import parse_utc_ts

IST = timezone(timedelta(hours=5, minutes=30))
INTERVAL_STEP = timedelta(minutes=5)


def detect_down_streaks(
    cell_readings: Dict[str, List[Dict[str, Any]]],
    min_down: int = 2,
) -> List[Dict[str, Any]]:
    """R4: Detect qualifying down streaks (>= min_down consecutive 5-min intervals with avail_sec == 0)."""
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
                    if streak_count >= min_down and streak_start is not None and streak_last is not None:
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
                if streak_count >= min_down and streak_start is not None and streak_last is not None:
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

        if streak_count >= min_down and streak_start is not None and streak_last is not None:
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
    min_down: int = 2,
) -> Tuple[int, List[Dict[str, Any]]]:
    """Run R4-R6 and write incidents.json. Returns (streak_count, classified_incidents)."""
    streaks = detect_down_streaks(cell_readings, min_down=min_down)
    merged = merge_site_incidents(streaks)
    windows = load_maintenance_windows(maintenance_csv)
    classified = classify_incidents(merged, windows)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, mode="w", encoding="utf-8") as f:
        json.dump(classified, f, indent=2)

    return len(streaks), classified


def load_cell_decommission_map(cells_csv: Path) -> Dict[str, Optional[datetime]]:
    """Load cell_id -> decommissioned_at (UTC) from cells.csv."""
    decomm_map: Dict[str, Optional[datetime]] = {}
    if not cells_csv.exists():
        return decomm_map
    with open(cells_csv, mode="r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cid = row["cell_id"].strip()
            raw = (row.get("decommissioned_at") or "").strip()
            decomm_map[cid] = parse_utc_ts(raw) if raw else None
    return decomm_map


def detect_sleeping_cells(
    cell_readings: Dict[str, List[Dict[str, Any]]],
    decomm_map: Dict[str, Optional[datetime]],
    traffic_ratio_threshold: float = SLEEPING_TRAFFIC_RATIO,
    min_consecutive_slots: int = SLEEPING_MIN_CONSECUTIVE_SLOTS,
    min_day1_bytes: int = SLEEPING_MIN_DAY1_BYTES,
) -> Tuple[List[Dict[str, Any]], Dict[str, List[int]]]:
    """Detect sleeping-cell sequences on Day 2 vs Day 1 and return (sequences, sleeping_slots_by_cell)."""
    # Determine base UTC midnight from earliest reading
    min_ts: Optional[datetime] = None
    for readings in cell_readings.values():
        if readings:
            ts0 = parse_utc_ts(readings[0]["ts"])
            if min_ts is None or ts0 < min_ts:
                min_ts = ts0
    if min_ts is None:
        return [], {}

    base_ts = min_ts.replace(hour=0, minute=0, second=0, microsecond=0)
    sequences: List[Dict[str, Any]] = []
    sleeping_slots_by_cell: Dict[str, List[int]] = {}

    for cell_id in sorted(cell_readings.keys()):
        site_id = extract_site_id(cell_id)
        decomm_ts = decomm_map.get(cell_id)
        by_slot: Dict[int, Dict[str, Any]] = {}
        for r in cell_readings[cell_id]:
            ts_dt = parse_utc_ts(r["ts"])
            slot = int((ts_dt - base_ts).total_seconds() // (SLOT_DURATION_MINUTES * 60))
            if 0 <= slot < TOTAL_SLOTS:
                by_slot[slot] = r

        qualifying_run: List[int] = []

        def _flush_run():
            if len(qualifying_run) >= min_consecutive_slots:
                start_slot = qualifying_run[0]
                end_slot = qualifying_run[-1]
                start_dt = base_ts + timedelta(minutes=start_slot * SLOT_DURATION_MINUTES)
                end_dt = base_ts + timedelta(minutes=(end_slot + 1) * SLOT_DURATION_MINUTES)
                d1_series = [by_slot[s - SLOTS_PER_DAY]["volume"] for s in qualifying_run]
                d2_series = [by_slot[s]["volume"] for s in qualifying_run]
                d1_sum = sum(d1_series)
                d2_sum = sum(d2_series)
                sequences.append(
                    {
                        "cell_id": cell_id,
                        "site_id": site_id,
                        "start": start_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "end": end_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "duration_minutes": len(qualifying_run) * SLOT_DURATION_MINUTES,
                        "day1_volume": d1_sum,
                        "day2_volume": d2_sum,
                        "day1_series": d1_series,
                        "day2_series": d2_series,
                        "traffic_ratio": round(d2_sum / d1_sum, 6) if d1_sum > 0 else 0.0,
                    }
                )
                sleeping_slots_by_cell.setdefault(cell_id, []).extend(qualifying_run)

        for slot in range(SLOTS_PER_DAY, TOTAL_SLOTS):
            slot_dt = base_ts + timedelta(minutes=slot * SLOT_DURATION_MINUTES)
            if decomm_ts is not None and slot_dt >= decomm_ts:
                _flush_run()
                qualifying_run = []
                continue

            r2 = by_slot.get(slot)
            r1 = by_slot.get(slot - SLOTS_PER_DAY)
            # Exclude missing Day 2, missing Day 1, Day 2 outage, or first reading after a gap
            if (
                r2 is None
                or r1 is None
                or (slot - 1) not in by_slot
                or r2.get("avail_sec") is None
                or r2.get("avail_sec") == 0
                or r1.get("avail_sec") == 0
                or r1["volume"] < min_day1_bytes
            ):
                _flush_run()
                qualifying_run = []
                continue

            ratio = r2["volume"] / r1["volume"]
            if ratio < traffic_ratio_threshold:
                qualifying_run.append(slot)
            else:
                _flush_run()
                qualifying_run = []

        _flush_run()

    return sequences, sleeping_slots_by_cell


def build_heatmap(
    cell_readings: Dict[str, List[Dict[str, Any]]],
    decomm_map: Dict[str, Optional[datetime]],
    sleeping_slots_by_cell: Dict[str, List[int]],
) -> Dict[str, str]:
    """Build 576-slot state string per cell: 0=OK, 1=Down, 2=Missing, 3=Decommissioned, 4=Sleeping."""
    min_ts: Optional[datetime] = None
    for readings in cell_readings.values():
        if readings:
            ts0 = parse_utc_ts(readings[0]["ts"])
            if min_ts is None or ts0 < min_ts:
                min_ts = ts0
    if min_ts is None:
        return {}

    base_ts = min_ts.replace(hour=0, minute=0, second=0, microsecond=0)
    heatmap: Dict[str, str] = {}

    for cell_id in sorted(set(cell_readings.keys()) | set(decomm_map.keys())):
        decomm_ts = decomm_map.get(cell_id)
        by_slot: Dict[int, Dict[str, Any]] = {}
        for r in cell_readings.get(cell_id, []):
            ts_dt = parse_utc_ts(r["ts"])
            slot = int((ts_dt - base_ts).total_seconds() // (SLOT_DURATION_MINUTES * 60))
            if 0 <= slot < TOTAL_SLOTS:
                by_slot[slot] = r

        sleeping_set = set(sleeping_slots_by_cell.get(cell_id, []))
        chars: List[str] = []
        for slot in range(TOTAL_SLOTS):
            slot_dt = base_ts + timedelta(minutes=slot * SLOT_DURATION_MINUTES)
            if decomm_ts is not None and slot_dt >= decomm_ts:
                chars.append("3")
            else:
                r = by_slot.get(slot)
                if r is None:
                    chars.append("2")
                elif r.get("avail_sec") == 0:
                    chars.append("1")
                elif slot in sleeping_set:
                    chars.append("4")
                else:
                    chars.append("0")
        heatmap[cell_id] = "".join(chars)

    return heatmap


def detect_and_export_sleeping(
    cell_readings: Dict[str, List[Dict[str, Any]]],
    cells_csv: Path,
    sleeping_output_path: Path,
    heatmap_output_path: Path,
) -> List[Dict[str, Any]]:
    """Run sleeping-cell detection and export sleeping.json and heatmap.json."""
    decomm_map = load_cell_decommission_map(cells_csv)
    sequences, sleeping_slots_by_cell = detect_sleeping_cells(cell_readings, decomm_map)
    heatmap = build_heatmap(cell_readings, decomm_map, sleeping_slots_by_cell)

    sleeping_output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(sleeping_output_path, mode="w", encoding="utf-8") as f:
        json.dump(sequences, f, indent=2)

    heatmap_output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(heatmap_output_path, mode="w", encoding="utf-8") as f:
        json.dump(heatmap, f, indent=2)

    return sequences
