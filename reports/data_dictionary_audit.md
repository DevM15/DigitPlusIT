# Data Dictionary Audit Report

## 1. Dataset Overview

| File | Rows / Records | Notes |
|---|---:|---|
| `kpi_5min.csv` | 278,426 | 5-minute KPI readings from `2026-12-07T00:00:00Z` to `2026-12-08T23:55:00Z` |
| `cells.csv` | 480 | Cell metadata across vendors `ALPHA`, `BRAVO`, and `CHARLIE` |
| `maintenance.csv` | 11 | Approved maintenance windows (`start_ist`, `end_ist`) |

All checks were performed by streaming `kpi_5min.csv` row-by-row with Python's standard library (`csv.DictReader`) without loading the full dataset into memory or modifying any source CSV files.

---

## 2. Check 1: PRB Utilisation Scale — **INCORRECT**

**Dictionary claim:**
> BRAVO sends PRB utilisation as a ratio between 0 and 1, while ALPHA and CHARLIE send percentages between 0 and 100.

**Observed statistics by vendor:**

| Vendor | Min | Max | Average | Median | Empty | Values > 1 | Values > 100 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ALPHA | 0.0 | 99.5 | 41.9633 | 49.19 | 666 | 135,030 | 0 |
| BRAVO | 0.0 | 99.5 | 42.1419 | 49.12 | 369 | 77,903 | 0 |
| CHARLIE | 0.0 | 0.995 | 0.4217 | 0.492 | 323 | 0 | 0 |

**Representative values:**
- **ALPHA:** `10.4`, `10.73`, `12.59`, `2.0`, `10.39`
- **BRAVO:** `11.49`, `11.87`, `10.67`, `10.14`, `1.48`
- **CHARLIE:** `0.1087`, `0.1049`, `0.116`, `0.1268`, `0.1109`

**Conclusion:**
The dictionary claim is **INCORRECT**. In the actual dataset, **CHARLIE** sends `prb_util` as a ratio in `[0, 1]` (max `0.995`, average `0.4217`, `0` values above `1`), while **ALPHA** and **BRAVO** both send percentages in `[0, 100]` (max `99.5`, averages `41.9633` and `42.1419`, with `135,030` and `77,903` values above `1`, respectively). No vendor has values below `0` or above `100`.

---

## 3. Check 2: `ingest_seq` Ordering — **VERIFIED**

**Dictionary claim:**
> `ingest_seq` increases down the file.

**Observed transitions (278,426 rows, 278,425 adjacent pairs):**
- Increasing transitions: `278,425`
- Decreasing transitions: `0`
- Equal transitions: `0`
- Invalid values: `0`

**Conclusion:**
**VERIFIED.** `ingest_seq` strictly increases down `kpi_5min.csv` in arrival order with zero violations.

---

## 4. Check 3: Timestamp Interpretation — **VERIFIED**

**Dictionary claim:**
> KPI `ts` represents UTC. Maintenance `start_ist` and `end_ist` represent India Standard Time (UTC+05:30).

**Observed formats:**
- `kpi_5min.csv` `ts`: ISO-8601 UTC timestamps with `Z` suffix (e.g., `2026-12-07T00:00:00Z`).
- `maintenance.csv` `start_ist`, `end_ist`: naive local timestamps (`YYYY-MM-DD HH:MM`).

**Alignment of outage periods (`avail_sec == 0`) with maintenance windows:**
Subtracting 5 hours 30 minutes from `start_ist` and `end_ist` to convert to UTC:

| Ticket | Site | Maintenance Window (UTC) | Total Site Outage Rows | Rows in Converted UTC Window | Rows in Unconverted Window |
|---|---|---|---:|---:|---:|
| CHG-57097 | MH2410 | `2026-12-07T21:00Z` – `23:00Z` | 29 | 29 | 0 |
| CHG-34398 | MH4136 | `2026-12-08T19:30Z` – `22:00Z` | 17 | 17 | 0 |
| CHG-89350 | MH9893 | `2026-12-07T21:00Z` – `23:30Z` | 44 | 44 | 0 |
| CHG-27002 | MH6410 | `2026-12-08T20:00Z` – `22:00Z` | 28 | 28 | 0 |
| CHG-33368 | MH9313 | `2026-12-07T19:30Z` – `22:30Z` | 22 | 22 | 0 |
| CHG-18487 | MH4157 | `2026-12-08T20:30Z` – `23:00Z` | 28 | 28 | 0 |

The remaining 5 maintenance windows (`CHG-44469`, `CHG-85454`, `CHG-76003`, `CHG-15509`, `CHG-89889`) had `0` outage rows at their respective sites.

**Conclusion:**
**VERIFIED.** Converting `start_ist` and `end_ist` from IST (UTC+05:30) to UTC aligns 100% of observed outage rows (168/168) at those 6 sites with the approved maintenance windows.

---

## 5. Check 4: `avail_sec` Range — **VERIFIED**

**Dictionary claim:**
> `avail_sec` ranges between 0 and 300 seconds.

**Observed statistics by vendor:**

| Vendor | Min | Max | Zero count | Below 0 | Above 300 | Empty |
|---|---:|---:|---:|---:|---:|---:|
| ALPHA | 0.0 | 300.0 | 85 | 0 | 0 | 0 |
| BRAVO | 0.0 | 300.0 | 125 | 0 | 0 | 0 |
| CHARLIE | 0.0 | 300.0 | 117 | 0 | 0 | 0 |

**Conclusion:**
**VERIFIED.** All 278,426 rows have valid `avail_sec` values within `[0, 300]`.

---

## 6. Check 5: Decommissioned Cells — **VERIFIED**

**Dictionary claim:**
> Decommissioned cells stop sending readings after `decommissioned_at`.

**Observed results:**
- Total decommissioned cells in `cells.csv`: `6`
- Cells with KPI readings after `decommissioned_at`: `0`
- Total KPI readings after `decommissioned_at`: `0`

**Conclusion:**
**VERIFIED.** No decommissioned cell sent any KPI readings after its `decommissioned_at` timestamp.

---

## 7. Summary of Verification

| # | Dictionary Claim | Status |
|---|---|---|
| 1 | BRAVO sends PRB utilisation as a ratio `[0, 1]`; ALPHA and CHARLIE send percentages `[0, 100]` | **INCORRECT** |
| 2 | `ingest_seq` increases down the file | **VERIFIED** |
| 3 | KPI `ts` is UTC; maintenance `start_ist`/`end_ist` are IST (UTC+05:30) | **VERIFIED** |
| 4 | `avail_sec` ranges between 0 and 300 seconds | **VERIFIED** |
| 5 | Decommissioned cells stop sending readings after `decommissioned_at` | **VERIFIED** |
