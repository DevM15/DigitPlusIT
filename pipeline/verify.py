"""Independent verification script for state.db and recomputed JSON outputs."""

import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List

from pipeline.run import positive_int


def verify(data_dir: Path, late_csv: Path, min_down: int) -> int:
    """Verify state.db, console/public/data/*.json, and results/after/*.json."""
    issues: List[str] = []
    state_db = data_dir / "state.db"
    console_dir = Path("console/public/data")
    results_dir = Path("results/after")

    if not state_db.exists():
        issues.append(f"Missing {state_db}")
    else:
        conn = sqlite3.connect(str(state_db))
        try:
            dups = conn.execute(
                "SELECT COUNT(*) FROM (SELECT 1 FROM readings GROUP BY cell_id, ts HAVING COUNT(*) > 1);"
            ).fetchone()[0]
            if dups != 0:
                issues.append(f"state.db has {dups} duplicate (cell_id, ts) keys")
        finally:
            conn.close()

    for fname in ("summary.json", "incidents.json", "heatmap.json", "sleeping.json"):
        c_path = console_dir / fname
        r_path = results_dir / fname
        if not c_path.exists():
            issues.append(f"Missing {c_path}")
            continue
        if not r_path.exists():
            issues.append(f"Missing {r_path}")
            continue
        c_data = json.loads(c_path.read_text(encoding="utf-8"))
        r_data = json.loads(r_path.read_text(encoding="utf-8"))
        if c_data != r_data:
            issues.append(f"Mismatch between {c_path} and {r_path}")

    heatmap_path = console_dir / "heatmap.json"
    if heatmap_path.exists():
        hm = json.loads(heatmap_path.read_text(encoding="utf-8"))
        if len(hm) != 480:
            issues.append(f"Expected 480 heatmap cells, got {len(hm)}")
        bad_len = [k for k, v in hm.items() if len(v) != 576]
        if bad_len:
            issues.append(f"{len(bad_len)} heatmap rows do not have 576 slots")

    incidents_path = console_dir / "incidents.json"
    if incidents_path.exists():
        incs = json.loads(incidents_path.read_text(encoding="utf-8"))
        for inc in incs:
            s = datetime.fromisoformat(inc["start"].replace("Z", "+00:00"))
            e = datetime.fromisoformat(inc["end"].replace("Z", "+00:00"))
            mins = (e - s).total_seconds() / 60.0
            if mins < min_down * 5:
                issues.append(f"Incident {inc['site_id']} {inc['start']} duration {mins}m < {min_down * 5}m")

    sleeping_path = console_dir / "sleeping.json"
    if sleeping_path.exists():
        slp = json.loads(sleeping_path.read_text(encoding="utf-8"))
        for s in slp:
            if s["duration_minutes"] < 30 or s["traffic_ratio"] >= 0.05:
                issues.append(f"Invalid sleeping suspect {s['cell_id']} {s['start']}")

    if issues:
        for iss in issues:
            print(f"FAIL: {iss}")
        print("Verification:           FAIL")
        return 1

    print("Verification:           PASS")
    return 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Verify recomputed pipeline state and outputs.")
    parser.add_argument("--late", type=Path, default=Path("data/kpi_late.csv"), help="Late CSV path.")
    parser.add_argument("--min-down", type=positive_int, default=3, help="Incident threshold.")
    parser.add_argument("--data", type=Path, default=Path("data"), help="Data directory.")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    return verify(args.data, args.late, args.min_down)


if __name__ == "__main__":
    raise SystemExit(main())
