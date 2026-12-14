# Change Request Verification Report

- **Verification Date:** 2026-12-14T13:05:00+05:30
- **Commands Executed:**
  - `.venv\Scripts\python.exe -m pipeline.change --recompute --min-down 3`
  - `.venv\Scripts\python.exe -m pipeline.verify --late data/kpi_late.csv --min-down 3`

## Verification Summary

| Check | Status | Details |
|---|---|---|
| JSON validity & `results/after/` match | **PASS** | All 4 files (`summary.json`, `incidents.json`, `heatmap.json`, `sleeping.json`) match identically |
| Traffic recalculation (R3) | **PASS** | `66295.18 GB` from `data/state.db` (`0.00 GB` difference) |
| PRB utilization (R7) | **PASS** | `42.07 %` (CHARLIE × 100, empty excluded, `0.00 %` difference) |
| Incident detection (R4–R6, `--min-down 3`) | **PASS** | `18` total incidents (`6` planned, `12` unplanned) |
| Sleeping-cell detection | **PASS** | `6` suspect cells, `7` qualifying sequences (`duration >= 30m`, `ratio < 0.05`) |
| Heatmap dimensions & states | **PASS** | `480` cells × `576` slots, valid states `0..4` |
| Late-data application (`kpi_late.csv`) | **PASS** | `83` rows: `66` added, `17` replaced, `0` ignored; idempotent on 2nd run (`0/0/83`) |
| Baseline checkpoint (`--min-down 2`) | **PASS** | Pre-late baseline `66293.18 GB` and `15` unplanned incidents verified prior to Step 3 |
| Live browser console inspection | **NOT VERIFIED** | Chrome remote debugging (`DevToolsActivePort`) not available; `next build` & `eslint` passed |

## Issues Found & Fixes Applied

None. All pipeline and JSON verification checks passed without modification.
