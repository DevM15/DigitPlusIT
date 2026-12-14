DGP1.eyJ2IjoxLCJyIjoiMjMzMDQ3IiwibiI6IkRldiBNaXN0cnkiLCJzIjoxNzk3MjI3MjEyNDE5LCJhIjp7ImExIjoiMjczMDQ2IiwiYTIiOiI2NjI5My4xOCIsImEzIjoiMTUiLCJhNCI6IjQyLjA3IiwiYTUiOiJNSDUyMzAtMSwgTUg1Mzg4LTMsIE1INTk0MC0yLCBNSDYwMDktMywgTUg4NTAzLTMsIE1IOTk4My0xIiwiYTYiOiI2NjI5NS4xOCIsImE3IjoiMTIifSwidCI6eyJhMSI6WzI4OTQ4NDQsMjk1NzM3Nl0sImEyIjpbMzUzMzMyNSwzNTMzMzI1XSwiYTMiOlszNTQyOTQ0LDM1NDI5NDRdLCJhNCI6WzM1OTc2MTksMzU5NzYxOV0sImE1IjpbMzg3OTU2NiwzODc5NTY2XSwiYTYiOls2NjAwODE4LDY2MDA4MThdLCJhNyI6WzY2MDM3MzcsNjYwMzc5MV19LCJjciI6NTIwNzAxOCwiZyI6NjYwOTgyOX0.1vcx8n3

# Cell Network Monitoring & Analytics

A streaming analytics pipeline and static monitoring console for a
mobile network containing 480 cells. The pipeline processes 5-minute KPI
readings across 48 hours, detects network incidents, identifies
sleeping-cell candidates, and exports JSON files consumed by a Next.js
dashboard.

> **Data privacy:** The supplied CSV files are local input data. Do not
> commit them to Git or publish them.

## 1. What this project does

-   Streams `kpi_5min.csv` row by row rather than loading the complete
    file into memory.
-   Uses multiple worker processes to process sites in parallel.
-   Handles duplicate and late-arriving readings.
-   Calculates downlink traffic from running byte counters.
-   Detects cell-down streaks and merges overlapping outages at site
    level.
-   Classifies incidents as planned only when the complete incident
    falls inside an approved maintenance window.
-   Identifies possible sleeping cells by comparing day 2 traffic with
    the corresponding day 1 intervals.
-   Exports summary, incident, heatmap, and sleeping-cell data for a
    static Next.js console.

## 2. Architecture

``` text
data/
  kpi_5min.csv
  cells.csv
  maintenance.csv
       |
       v
Streaming CSV reader
       |
       | Route rows by site_id
       v
Bounded worker queues
       |
       v
Worker processes
  - duplicate resolution
  - late-row ordering
  - traffic calculation
  - down-state detection
  - PRB aggregation
       |
       v
Detection / merger
  - site-level incidents
  - planned vs unplanned
  - sleeping-cell candidates
       |
       v
console/public/data/*.json
       |
       v
Next.js static monitoring console
```

### Why rows are routed by site

All cells belonging to the same site must be processed by the same
worker so their data can be merged consistently for site-level incident
detection. The reference design assigns a worker using:

``` python
worker_id = zlib.crc32(site_id.encode()) % workers
```

The reader should send bounded batches (approximately 1,000 rows)
through bounded multiprocessing queues. This limits memory growth while
allowing parallel processing.

## 3. Project structure

Expected layout:

``` text
repo/
├── .gitignore
├── README.md
├── data/                       # Local input CSVs; never commit
│   ├── kpi_5min.csv
│   ├── cells.csv
│   └── maintenance.csv
├── pipeline/
│   ├── run.py                  # Streaming reader, queues, workers, timing
│   ├── worker.py               # Per-cell processing rules
│   └── detect.py               # Incidents, maintenance, sleeping cells
└── console/
    ├── app/
    │   └── page.js             # Single-page monitoring console
    ├── public/
    │   └── data/
    │       ├── summary.json
    │       ├── incidents.json
    │       ├── heatmap.json
    │       └── sleeping.json
    ├── next.config.js
    └── package.json
```

The actual repository may contain additional modules or tests. Update
this section if the implementation differs.

## 4. Requirements

-   Python 3 with standard-library-only pipeline and detection code.
-   Node.js and npm to run the Next.js console.
-   The three input CSV files placed in the local `data/` directory.

No database, API server, or login screen is required by the assignment
architecture.

## 5. Run the pipeline

Run these commands from the repository root.

### One worker

``` bash
python pipeline/run.py --data data --workers 1
```

### Four workers

``` bash
python pipeline/run.py --data data --workers 4
```

The pipeline should report its processing time and throughput. Run both
commands against the same input data and record the actual measurements
in the Results section below.

## 6. Run the console

``` bash
cd console
npm install
npm run dev
```

Open the local URL printed by Next.js in the terminal.

For a static production build, configure Next.js with static export
(`output: 'export'`) and run:

``` bash
npm run build
```

The generated static site is written to the Next.js export output
directory.

## 7. Processing rules

The pipeline follows the assignment rules below.

### R1 --- Duplicates

There must be one accepted reading per cell per 5-minute interval. If
multiple readings exist, keep the row with the highest `ingest_seq`.

### R2 --- Late rows

A row may arrive up to two hours after its interval. A worker must
retain a time buffer and only finalize intervals older than the newest
timestamp seen minus two hours. Flush the remaining buffered intervals
at end of input.

### R3 --- Traffic

`dl_bytes_total` is a running downlink byte counter.

For each cell, in timestamp order:

-   First reading: volume is zero.
-   Counter is greater than or equal to the previous counter: volume is
    the difference.
-   Counter is lower than the previous counter: treat it as a counter
    restart; volume is the current counter value.

Convert bytes to decimal gigabytes using:

``` text
1 GB = 1,000,000,000 bytes
```

### R4 --- Down state

A cell is down only when `avail_sec == 0`. A missing row is not itself a
down reading.

### R5 --- Incidents

A cell outage streak requires at least two consecutive down intervals.
Consecutive intervals are five minutes apart. A missing interval breaks
the streak.

At site level, merge cell outage intervals that overlap. Represent each
cell streak as:

``` text
[start, last_down_timestamp + 5 minutes)
```

Overlapping incidents at the same site count as one incident.

### R6 --- Planned maintenance

Maintenance timestamps are supplied in India time (IST, UTC+05:30),
while KPI timestamps are UTC. Convert maintenance windows to UTC before
comparing them with incidents.

An incident is planned only if the entire incident interval is contained
inside one approved maintenance window for that site. An approved window
does not prove that work actually happened.

### R7 --- PRB utilisation

PRB utilisation is a percentage from 0 to 100. Exclude empty values from
the average. Verify vendor-specific representations against the actual
dataset before applying any conversion.

## 8. Sleeping-cell detection

The assignment asks for sleeping-cell candidates on day 2 (intervals
288--575) by comparing each interval with the corresponding interval on
day 1.

The starting detection criteria are:

-   The cell is available.
-   Day 1 has meaningful traffic for the corresponding interval.
-   Day 2 traffic is below 5% of day 1 traffic.
-   The condition continues for at least six consecutive intervals.

Do not flag intervals that are missing, down, or decommissioned. Also
exclude the first reading after a gap because its counter delta can
cover multiple intervals.

The 5% and six-interval thresholds are starting values and may be tuned.
Document any changes and their justification. A sleeping-cell flag is a
suspect requiring evidence, not proof of a fault.

## 9. Expected JSON outputs

The pipeline writes the following files to `console/public/data/`.

  -----------------------------------------------------------------------
  File                                Expected contents
  ----------------------------------- -----------------------------------
  `summary.json`                      Total traffic in GB, rows read,
                                      duplicate count, average PRB, and
                                      relevant counts

  `incidents.json`                    Site, affected cells, start, end,
                                      planned/unplanned status, and
                                      maintenance ticket

  `heatmap.json`                      One 576-character state string per
                                      cell

  `sleeping.json`                     Cell, suspect start/end, and day
                                      1/day 2 traffic series
  -----------------------------------------------------------------------

Heatmap state codes:

    Code Meaning
  ------ -----------------------
     `0` OK
     `1` Down
     `2` Missing
     `3` Decommissioned
     `4` Sleeping-cell suspect

The console should display summary cards, an incident table with
planned/unplanned filtering, a 480-cell by 576-interval heatmap with a
legend and hover details, and sleeping-cell evidence comparing day 1 and
day 2.

## 10. Data dictionary verification

**Do not assume the supplied data dictionary is correct.** The
assignment states that one dictionary claim is wrong and that the actual
data wins when it disagrees with the page.

Verify the claims using the CSV files before deciding whether a
conversion or special case is needed:

  -----------------------------------------------------------------------
  Claim to verify                     Evidence to collect
  ----------------------------------- -----------------------------------
  BRAVO PRB values use a different    Compare minimum, maximum, and
  scale                               average PRB values by vendor

  `ingest_seq` increases down the     Compare each row's sequence with
  file                                the previous row

  KPI `ts` is UTC and maintenance     Convert maintenance windows to UTC
  time is IST                         and check incident/window alignment

  `avail_sec` ranges from 0 to 300    Calculate minimum and maximum by
                                      vendor

  Decommissioned cells stop sending   Compare readings after
  rows                                `decommissioned_at` with cell
                                      metadata
  -----------------------------------------------------------------------

Record the incorrect claim, the observed evidence, and the conclusion
here. Do not state which claim is wrong until the dataset has been
checked.

**Finding:**
The data dictionary claim that **BRAVO sends PRB utilisation as a ratio between 0 and 1, while ALPHA and CHARLIE send percentages between 0 and 100** is **incorrect**. In the actual dataset, **CHARLIE** sends `prb_util` as a ratio in `[0, 1]`, while **ALPHA** and **BRAVO** both send percentages in `[0, 100]`.

**Evidence:**
Streaming analysis of all 278,426 rows in `kpi_5min.csv` grouped by vendor:
- **ALPHA:** min `0.0`, max `99.5`, avg `41.9633`, median `49.19`, `135,030` values > 1, `0` values > 100 (percentage `[0, 100]`).
- **BRAVO:** min `0.0`, max `99.5`, avg `42.1419`, median `49.12`, `77,903` values > 1, `0` values > 100 (percentage `[0, 100]`).
- **CHARLIE:** min `0.0`, max `0.995`, avg `0.4217`, median `0.492`, `0` values > 1, `0` values > 100 (ratio `[0, 1]`).

All other four dictionary claims (`ingest_seq` increasing, UTC/IST timestamps, `avail_sec` in `[0, 300]`, and decommissioned cells stopping after `decommissioned_at`) were verified against the dataset.

**Implementation impact:**
When normalizing `prb_util` to a `[0, 100]` percentage in the pipeline, multiply **CHARLIE** readings by `100` (not BRAVO). Do not apply a `100x` conversion to ALPHA or BRAVO.

### Persistent State Database

`data/state.db` is a persistent SQLite database storing the winning KPI reading per `(cell_id, ts)` from `data/kpi_5min.csv`.

- **Primary key:** `(cell_id, ts)`
- **Conflict resolution:** Highest numeric `ingest_seq` wins (`WHERE excluded.ingest_seq > readings.ingest_seq`).
- **Build command:**
  ```bash
  python pipeline/change.py --build-state
  ```
- **Expected row count:** `273046`
- **Purpose:** The original feed (`data/kpi_5min.csv`) is read once to construct `data/state.db` so subsequent late-data updates can use the saved state without rereading the original feed.

## 11. Performance results

Run the pipeline with one and four workers on the same machine and
dataset. Record measured results; do not estimate or invent them.

  Metric                         1 worker    4 workers
  -------------------------- ------------ ------------
  Rows processed               `[actual]`   `[actual]`
  Elapsed time (seconds)       `[actual]`   `[actual]`
  Throughput (rows/second)     `[actual]`   `[actual]`

Calculate throughput as:

``` text
rows per second = rows processed / elapsed seconds
```

Four workers are not guaranteed to be faster. Include the real
measurements and briefly explain the result if multiprocessing overhead
or I/O limits affect performance.

## 12. Assumptions and limitations

Document assumptions made by the implementation, especially:

-   How timestamps are parsed and normalized.
-   How invalid or empty CSV fields are handled.
-   How ties in duplicate `ingest_seq` values are resolved, if they
    occur.
-   How meaningful day 1 traffic is defined for sleeping-cell detection.
-   How the first reading after a gap is identified and excluded.
-   How incident boundaries and maintenance-window boundaries are
    treated.
-   Any thresholds tuned from the starting sleeping-cell criteria.

Do not silently convert malformed or unexpected data. Report validation
issues where practical.

## 13. Git and data safety

Keep input datasets out of version control. A suitable `.gitignore`
includes:

``` gitignore
# Input data — do not commit
data/*.csv

# Node / Next.js
node_modules/
.next/
out/

# Python
__pycache__/
*.py[cod]
.venv/
venv/

# Local generated files / editor files
.DS_Store
```

Commit source code, tests, documentation, and the small generated JSON
files only if they are permitted by the submission rules. Never commit
the supplied private CSV datasets.

## 14. Validation checklist

-   [ ] Pipeline reads the CSV as a stream; it does not load the
    complete file into memory.
-   [ ] More than one worker can process the input.
-   [ ] All cells from a site are routed to the same worker.
-   [ ] Duplicate resolution follows the highest-`ingest_seq` rule.
-   [ ] Late rows are buffered and finalized in timestamp order.
-   [ ] Counter resets do not produce negative traffic.
-   [ ] Missing readings are not classified as down.
-   [ ] Only streaks of at least two consecutive down intervals become
    cell outage streaks.
-   [ ] Overlapping outages at the same site are merged.
-   [ ] Maintenance windows are converted from IST to UTC before
    classification.
-   [ ] Planned incidents are fully contained within an approved window.
-   [ ] Empty PRB values are excluded from averages.
-   [ ] Sleeping-cell candidates exclude missing, down, decommissioned,
    and first-after-gap readings.
-   [ ] JSON outputs contain the expected data and all 480 cells / 576
    intervals where applicable.
-   [ ] Console renders the summary, incident filter, heatmap, and
    sleeping-cell evidence.
-   [ ] One-worker and four-worker benchmarks are recorded from real
    runs.
-   [ ] A fresh clone can follow the README instructions.
-   [ ] No supplied CSV data is committed.

## 15. Submission receipt

Complete this section before submitting.

-   **Repository:** `[public Git repository URL]`
-   **Data dictionary error:** `[verified claim]`
-   **Proof:** `[short evidence summary]`
-   **Rows processed:** `[actual row count]`
-   **Throughput, 1 worker:** `[actual rows/second]`
-   **Throughput, 4 workers:** `[actual rows/second]`
-   **What was simplified or cut:** `[honest explanation]`
-   **Assumptions:** `[list important assumptions]`
-   **Fresh-clone verification:** `[pass/fail and command used]`

------------------------------------------------------------------------

**Important:** This README describes the required architecture and
rules. Replace every bracketed placeholder with results from your actual
implementation and dataset before submission. Do not claim a feature,
benchmark, or data-dictionary finding that has not been verified.
