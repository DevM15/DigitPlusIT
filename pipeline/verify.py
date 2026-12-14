#!/usr/bin/env python3
"""Independent verification script for the DigitPlusIT pipeline output."""

import csv
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "console" / "public" / "data"

SLOT_SECONDS = 300
TOTAL_SLOTS = 576  # 2 days * 24h * 12 slots/h
DATASET_START = datetime(2026, 12, 7, 0, 0, 0, tzinfo=timezone.utc)


def parse_utc(ts_str: str) -> datetime:
    return datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def fmt_utc(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ist_to_utc(ist_str: str) -> datetime:
    dt = datetime.strptime(ist_str.strip(), "%Y-%m-%d %H:%M")
    return (dt - timedelta(hours=5, minutes=30)).replace(tzinfo=timezone.utc)


def load_cells():
    cells = {}
    with open(DATA_DIR / "cells.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cells[row["cell_id"]] = row
    return cells


def load_maintenance():
    windows = defaultdict(list)
    with open(DATA_DIR / "maintenance.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            windows[row["site_id"]].append(
                (
                    row["ticket"],
                    parse_ist_to_utc(row["start_ist"]),
                    parse_ist_to_utc(row["end_ist"]),
                )
            )
    return windows


def load_deduped_kpi():
    best = {}  # (cell_id, ts_str) -> (ingest_seq, row_dict)
    with open(DATA_DIR / "kpi_5min.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (row["cell_id"], row["ts"])
            seq = int(row["ingest_seq"])
            if key not in best or seq > best[key][0]:
                best[key] = (seq, row)
    return {k: v[1] for k, v in best.items()}


def compute_traffic_and_prb(deduped, cells):
    by_cell = defaultdict(list)
    for (cell_id, ts_str), row in deduped.items():
        by_cell[cell_id].append((parse_utc(ts_str), row))

    total_bytes = 0
    prb_sum = 0.0
    prb_count = 0
    cell_slot_vol = {}  # (cell_id, dt) -> volume_bytes

    for cell_id, items in by_cell.items():
        items.sort(key=lambda x: x[0])
        vendor = cells[cell_id]["vendor"]
        prev_bytes = None
        for dt, row in items:
            cur_bytes = int(row["dl_bytes_total"])
            if prev_bytes is None:
                vol = 0
            elif cur_bytes < prev_bytes:
                vol = cur_bytes
            else:
                vol = cur_bytes - prev_bytes
            prev_bytes = cur_bytes
            total_bytes += vol
            cell_slot_vol[(cell_id, dt)] = vol

            prb_str = row["prb_util"].strip()
            if prb_str != "":
                val = float(prb_str)
                if vendor == "CHARLIE":
                    val *= 100.0
                prb_sum += val
                prb_count += 1

    total_gb = round(total_bytes / 1e9, 2)
    mean_prb = round(prb_sum / prb_count, 2) if prb_count else 0.0
    return total_gb, mean_prb, cell_slot_vol


def compute_incidents(deduped, cells, maint_windows):
    # Group by cell_id, check consecutive 5-min slots where avail_sec == 0
    by_cell = defaultdict(dict)
    for (cell_id, ts_str), row in deduped.items():
        by_cell[cell_id][parse_utc(ts_str)] = int(row["avail_sec"])

    cell_runs = []  # (site_id, cell_id, start_dt, end_dt)
    for cell_id, ts_map in by_cell.items():
        site_id = cells[cell_id]["site_id"]
        sorted_dts = sorted(ts_map.keys())
        run_start = None
        run_prev = None
        run_len = 0
        for dt in sorted_dts:
            is_down = ts_map[dt] == 0
            if is_down:
                if run_start is not None and (dt - run_prev).total_seconds() == SLOT_SECONDS:
                    run_prev = dt
                    run_len += 1
                else:
                    if run_len >= 2:
                        cell_runs.append((site_id, cell_id, run_start, run_prev + timedelta(seconds=SLOT_SECONDS)))
                    run_start = dt
                    run_prev = dt
                    run_len = 1
            else:
                if run_len >= 2:
                    cell_runs.append((site_id, cell_id, run_start, run_prev + timedelta(seconds=SLOT_SECONDS)))
                run_start = None
                run_prev = None
                run_len = 0
        if run_len >= 2:
            cell_runs.append((site_id, cell_id, run_start, run_prev + timedelta(seconds=SLOT_SECONDS)))

    # Merge overlapping runs on the same site
    by_site = defaultdict(list)
    for site_id, cell_id, s, e in cell_runs:
        by_site[site_id].append((s, e, cell_id))

    incidents = []
    for site_id, runs in by_site.items():
        runs.sort(key=lambda x: (x[0], x[1]))
        cur_s, cur_e, cur_cells = runs[0][0], runs[0][1], {runs[0][2]}
        for s, e, cid in runs[1:]:
            if s < cur_e:  # overlapping
                if e > cur_e:
                    cur_e = e
                cur_cells.add(cid)
            else:
                incidents.append((site_id, cur_s, cur_e, sorted(cur_cells)))
                cur_s, cur_e, cur_cells = s, e, {cid}
        incidents.append((site_id, cur_s, cur_e, sorted(cur_cells)))

    # Classify planned vs unplanned
    result = []
    for site_id, s, e, cids in incidents:
        planned = False
        ticket = None
        for tkt, ws, we in maint_windows.get(site_id, []):
            if s >= ws and e <= we:
                planned = True
                ticket = tkt
                break
        result.append(
            {
                "site_id": site_id,
                "start": fmt_utc(s),
                "end": fmt_utc(e),
                "planned": planned,
                "ticket": ticket,
                "cells": cids,
            }
        )
    result.sort(key=lambda x: (x["start"], x["site_id"]))
    return result


def main():
    cells = load_cells()
    maint = load_maintenance()
    deduped = load_deduped_kpi()

    with open(OUT_DIR / "summary.json", encoding="utf-8") as f:
        summary_json = json.load(f)
    with open(OUT_DIR / "incidents.json", encoding="utf-8") as f:
        incidents_json = json.load(f)
    with open(OUT_DIR / "sleeping.json", encoding="utf-8") as f:
        sleeping_json = json.load(f)
    with open(OUT_DIR / "heatmap.json", encoding="utf-8") as f:
        heatmap_json = json.load(f)

    # 1. Clean readings
    clean_readings = len(deduped)
    s_clean = summary_json["clean_readings"]
    print(f"1. clean readings: {'PASS' if clean_readings == s_clean else 'FAIL'} (computed={clean_readings}, json={s_clean})")

    # 2 & 3. Total GB and Mean PRB
    total_gb, mean_prb, cell_slot_vol = compute_traffic_and_prb(deduped, cells)
    s_gb = summary_json["total_traffic_gb"]
    s_prb = summary_json["mean_prb"]
    print(f"2. total GB: {'PASS' if total_gb == s_gb else 'FAIL'} (computed={total_gb:.2f}, json={s_gb:.2f})")
    print(f"3. mean PRB: {'PASS' if mean_prb == s_prb else 'FAIL'} (computed={mean_prb:.2f}, json={s_prb:.2f})")

    # 4. Incidents
    comp_inc = compute_incidents(deduped, cells, maint)
    comp_tot = len(comp_inc)
    comp_plan = sum(1 for x in comp_inc if x["planned"])
    comp_unplan = comp_tot - comp_plan

    s_tot = summary_json["total_incidents"]
    s_plan = summary_json["planned_incidents"]
    s_unplan = summary_json["unplanned_incidents"]
    counts_ok = (comp_tot == s_tot and comp_plan == s_plan and comp_unplan == s_unplan)

    comp_tuples = [(x["site_id"], x["start"], x["end"]) for x in comp_inc]
    json_tuples = sorted([(x["site_id"], x["start"], x["end"]) for x in incidents_json], key=lambda x: (x[1], x[0]))
    list_ok = comp_tuples == json_tuples

    print(
        f"4. incidents: {'PASS' if (counts_ok and list_ok) else 'FAIL'} "
        f"(computed={comp_tot} [planned={comp_plan}, unplanned={comp_unplan}], "
        f"json={s_tot} [planned={s_plan}, unplanned={s_unplan}])"
    )
    if not list_ok:
        print("   Computed incidents not in JSON:", set(comp_tuples) - set(json_tuples))
        print("   JSON incidents not in computed:", set(json_tuples) - set(comp_tuples))
    for x in comp_inc:
        tag = f"PLANNED ({x['ticket']})" if x["planned"] else "UNPLANNED"
        print(f"   - {x['site_id']} | {x['start']} -> {x['end']} | {tag}")

    # 5. Sleeping suspects
    print("5. sleeping suspects:")
    for susp in sleeping_json:
        cid = susp["cell_id"]
        s_dt = parse_utc(susp["start"])
        e_dt = parse_utc(susp["end"])
        decomm = cells[cid]["status"].lower() == "decommissioned" or cells[cid]["decommissioned_at"].strip() != ""

        # Check all slots in [s_dt, e_dt)
        slots = []
        cur = s_dt
        while cur < e_dt:
            slots.append(cur)
            cur += timedelta(seconds=SLOT_SECONDS)

        rows_exist = all((cid, fmt_utc(dt)) in deduped for dt in slots)
        avail_ok = rows_exist and all(int(deduped[(cid, fmt_utc(dt))]["avail_sec"]) > 0 for dt in slots)

        d1_vol = sum(cell_slot_vol.get((cid, dt - timedelta(days=1)), 0) for dt in slots)
        d2_vol = sum(cell_slot_vol.get((cid, dt), 0) for dt in slots)
        ratio = (d2_vol / d1_vol) if d1_vol > 0 else float("inf")
        vol_ok = d1_vol > 0 and ratio < 0.05

        all_ok = rows_exist and avail_ok and vol_ok and (not decomm)
        print(
            f"   - {cid} ({susp['start']} -> {susp['end']}): {'PASS' if all_ok else 'FAIL'} | "
            f"rows_exist={rows_exist}, avail>0={avail_ok}, d1={d1_vol}, d2={d2_vol} ({ratio*100:.2f}%), decomm={decomm}"
        )

    # 6. Heatmap
    hm_cells_ok = len(heatmap_json) == 480 and set(heatmap_json.keys()) == set(cells.keys())
    hm_len_ok = all(len(v) == TOTAL_SLOTS for v in heatmap_json.values())

    # Build decommissioned_at map and sleeping slot set
    decomm_dt_map = {}
    for cid, crow in cells.items():
        d_str = crow["decommissioned_at"].strip()
        decomm_dt_map[cid] = parse_utc(d_str) if d_str else None

    sleeping_slots = defaultdict(set)
    for susp in sleeping_json:
        cid = susp["cell_id"]
        cur = parse_utc(susp["start"])
        end = parse_utc(susp["end"])
        while cur < end:
            sleeping_slots[cid].add(cur)
            cur += timedelta(seconds=SLOT_SECONDS)

    raw_mismatch_counts = defaultdict(int)
    ext_mismatches = 0
    for cid, seq_str in heatmap_json.items():
        if len(seq_str) != TOTAL_SLOTS:
            continue
        decomm_dt = decomm_dt_map.get(cid)
        sleep_set = sleeping_slots.get(cid, set())
        for i, ch in enumerate(seq_str):
            slot_dt = DATASET_START + timedelta(seconds=i * SLOT_SECONDS)
            ts_str = fmt_utc(slot_dt)
            row = deduped.get((cid, ts_str))
            if row is None:
                raw_expected = "2"
            elif int(row["avail_sec"]) == 0:
                raw_expected = "1"
            else:
                raw_expected = "0"
            if ch != raw_expected:
                raw_mismatch_counts[(raw_expected, ch)] += 1

            if decomm_dt is not None and slot_dt >= decomm_dt:
                ext_expected = "3"
            elif slot_dt in sleep_set:
                ext_expected = "4"
            else:
                ext_expected = raw_expected
            if ch != ext_expected:
                ext_mismatches += 1

    hm_raw_ok = hm_cells_ok and hm_len_ok and sum(raw_mismatch_counts.values()) == 0
    hm_ext_ok = hm_cells_ok and hm_len_ok and ext_mismatches == 0
    print(
        f"6. heatmap (0/1/2 only): {'PASS' if hm_raw_ok else 'FAIL'} "
        f"(cells={len(heatmap_json)}/480, len_ok={hm_len_ok}, state_mismatches={sum(raw_mismatch_counts.values())})"
    )
    for (exp_s, act_s), cnt in sorted(raw_mismatch_counts.items()):
        print(f"   - (expected={exp_s}, actual={act_s}): {cnt}")
    print(
        f"   heatmap (with 3=decomm, 4=sleeping): {'PASS' if hm_ext_ok else 'FAIL'} "
        f"(state_mismatches={ext_mismatches})"
    )

    # Raw rows for each suspect from 3 slots before to 3 slots after
    print("\n--- RAW ROWS FOR SLEEPING SUSPECTS (-3 to +3 slots) ---")
    for susp in sleeping_json:
        cid = susp["cell_id"]
        s_dt = parse_utc(susp["start"]) - timedelta(seconds=3 * SLOT_SECONDS)
        e_dt = parse_utc(susp["end"]) + timedelta(seconds=3 * SLOT_SECONDS)
        print(f"\n[{cid}] {susp['start']} -> {susp['end']}")
        cur = s_dt
        while cur < e_dt:
            ts_str = fmt_utc(cur)
            row = deduped.get((cid, ts_str))
            if row is None:
                print(f"  {ts_str} | MISSING")
            else:
                print(
                    f"  {ts_str} | seq={row['ingest_seq']} dl={row['dl_bytes_total']} "
                    f"prb={row['prb_util']} rrc={row['rrc_conn']} drop={row['drop_calls']} "
                    f"att={row['call_attempts']} avail={row['avail_sec']}"
                )
            cur += timedelta(seconds=SLOT_SECONDS)


if __name__ == "__main__":
    main()
