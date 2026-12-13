# Geographic matching · Prompt 5B

## Shortlist and decision

For each pickup, `drivers.geographic.ordered_nearby` intersects the service
polygon's envelope with a spherical cap's bounding box. At latitude φ and
angular radius δ = radius in km / 6371, latitude extends by δ and longitude
by asin(sin δ / cos φ). Round outward, split wrapping longitudes and allow
all longitudes at the poles. Service polygons use the pilot's [latitude,
longitude] convention. They are local Ghana polygons.

SQL checks the latest availability, both timestamps, accuracy, partner
kind, active account, role and effective decisions on the driver, selected
vehicle and exact pairing. It excludes previous recipients and open
commitments. The sort key is the haversine term, monotone in great-circle
distance, then driver ID. Python streams batches of DRIVER_MATCH_BATCH
(default 64). It verifies the exact radius in kilometres, then uses the
existing road, service polygon, approval, load, range and approach checks.
Geometric objects live on individual zone revisions loaded for one operation.
There is no shared cache of decisions. Evidence queries use the remaining
pairing IDs. Pending inbox reviews are fetched together.

Retain only the nearest and fastest K (one or up to five) and up to 20
detailed exclusions per attempt. Once one qualifying driver lacks a
reliable time, only distance counts. Stop at a complete nearest batch.
If every eligible driver has an ETA, continue through the radius because a
later candidate might be faster. No arbitrary row cap determines the winner.
All-rejected searches can also visit every local batch. Straight-line distance
is neither driving distance nor a promised arrival time.

Dispatch admin searches by driver ID, username or vehicle and shows up to
50 pairings at once. SQL-filtered drivers do not generate individual audit
rows. Use the pairing selector and availability screen to investigate
specific drivers. Existing per-offer decisions remain durable. Matching
is advisory. Acceptance repeats eligibility inside the booking and driver
locks and checks the deadline before the assignment insert.

## Reproduce on PostgreSQL 18

Use a disposable local PostgreSQL instance. Never point the test runner at
production. Use an empty local database named sender_bench and a test role
with CREATEDB. Set DATABASE_URL for 127.0.0.1, and use the local backend
virtual environment and test settings. For non-TLS loopback containers use
the guarded local override in [nearby offers](nearby-offers.md#local-pilot).
The driver benchmark has no production command. The module is outside
routine discovery and its fixture loader requires explicit opt-in,
PostgreSQL, the loopback address and database name test_sender_bench.
Django creates and destroys that test database. Keep backend settings and
hardware identical for both runs.

From the repository root with git history available run

```sh
export DEBUG=true RUN_MATCH_BENCH=local MATCH_RUNS=5
export DJANGO_SETTINGS_MODULE=senderplus_core.test_settings
# For non-TLS local testing set DJANGO_SETTINGS_MODULE to the guarded override instead.
baseline=$(mktemp -d)
git worktree add --detach "$baseline" c9768e1
cp backend/drivers/benchmark.py "$baseline/backend/drivers/"
(cd "$baseline/backend" && python manage.py test drivers.benchmark)
(cd backend && python manage.py test drivers.benchmark)
```

The script uses seed 502, incremental populations, fictional test zones,
one dense Accra pickup and one sparse Ashanti pickup. It mixes active
matches with other regions, expired GPS, poor accuracy, suspended decisions,
existing jobs, ignored offers, e-rickshaws without approach clearance and
short-range vehicles. It freezes the eligibility clock after refreshing
positions for each size and runs ANALYZE. It times Match construction and
shared selection, excluding setup, writes, external calls and plan capture.
It prints winner IDs, SQL statement counts, Python candidate counters,
process peak RSS on Linux and EXPLAIN (ANALYZE, BUFFERS) for both largest
queries. An ORM cursor fetch is not counted as a separate SQL execution.

## Local results

PostgreSQL 18 in a local Docker container. Each row shows **merged 5A →
5B** on equivalent fixtures. Times are milliseconds. One warmup followed
by five timed searches per case. Nearest-rank p95 is the maximum here.
The same ordered recipients won all six comparisons.

| Drivers | Pickup | Total of five | Median | p95 | SQL per search |
|---:|---|---:|---:|---:|---:|
| 100 | Dense | 662.15 → 250.77 | 127.51 → 50.85 | 165.99 → 57.42 | 4 → 4 |
| 100 | Sparse | 719.13 → 231.56 | 126.88 → 44.77 | 198.42 → 51.95 | 4 → 4 |
| 1,000 | Dense | 4486.85 → 497.01 | 906.04 → 78.86 | 1140.14 → 172.72 | 4 → 4 |
| 1,000 | Sparse | 3385.47 → 256.88 | 671.69 → 51.34 | 710.37 → 55.35 | 4 → 4 |
| 10,000 | Dense | 110433.21 → 902.58 | 19475.25 → 180.98 | 32329.09 → 183.59 | 4 → 4 |
| 10,000 | Sparse | 109831.92 → 607.54 | 20166.70 → 123.30 | 28924.08 → 135.75 | 4 → 4 |

| Drivers | Pickup | Rows consumed by Python | Detailed assessments | Reaching ranking | Peak process KiB |
|---:|---|---:|---:|---:|---:|
| 100 | Dense | 95 → 17 | 81 → 17 | 15 → 15 | 104052 → 101028 |
| 100 | Sparse | 95 → 1 | 81 → 1 | 1 → 1 | 104052 → 101028 |
| 1,000 | Dense | 956 → 64 | 823 → 64 | 133 → 51 | 104180 → 102180 |
| 1,000 | Sparse | 956 → 15 | 823 → 14 | 13 → 13 | 104180 → 102180 |
| 10,000 | Dense | 9565 → 64 | 8236 → 64 | 1386 → 51 | 131976 → 128152 |
| 10,000 | Sparse | 9565 → 64 | 8236 → 64 | 117 → 57 | 131976 → 128280 |

The ranked count measures eligible rows considered before early stopping.
Peak RSS includes fixture creation and previous runs. It cannot isolate
matching allocations. These short sequential tests on a shared development
host include scheduler and cache effects. They do not measure Render
capacity, concurrent throughput, a routing provider or end-to-end dispatch.

## Execution plans and limits

Separate full-query plans at 10,000 drivers gave the following observations.

| Plan observation | Dense | Sparse |
|---|---:|---:|
| Baseline availability rows after previous offers | 9565 | 9565 |
| Baseline execution ms | 31298.183 | 34175.295 |
| Optimized rows sorted in PostgreSQL | 1590 | 147 |
| Optimized execution ms | 74.400 | 13.808 |

The baseline scanned availability sequentially and used 9,090 loops on
driver, account and role sequential scans in its approval subplan. The new
query correlates effective decisions to each position directly. Both plans
used a bitmap index scan on the new (latitude, longitude) B-tree
`availability_lat_lon`. Dense matches still involved some sequential
hash inputs, including roles and pairings. The server sorts the local
shortlist even when Python consumes only 64 rows. EXPLAIN runs the full
query separately, so its timing may differ from the measured search.

Existing indexes cover capture time, driver identity, decision subjects,
active assignment uniqueness and pairing FKs, recipient inbox, per-round
recipient uniqueness, deadlines and round next_check. Avoid another index
on each write-heavy timestamp without plan evidence. Monitor actual scan
rows, sort spills, worker lag, booking lock waits, stale GPS ratios, review
rates and median/p95 for both successful and exhausted searches. Keep
monitoring aggregates free of coordinates. Revisit indexes with realistic
history depth and local density.

If supported and separately approved later, add a nullable PostGIS
geography(Point,4326), backfill using longitude first, dual write, validate
parity and build a GiST spatial index. Substitute ST_DWithin in metres and
evaluate nearest-neighbour ordering with the geography distance operator.
Check sphere versus spheroid differences, ties and service envelopes against
the reference tests before switching. Spatial indexes would particularly
help dense radius searches. They do not replace road verification, workload
or assignment locks. No extension is required or enabled here.

A future approved road adapter should prepare timestamped verified
geometry and times outside booking locks, then expose locally readable
evidence to ranking and claim. Enforce freshness, provider failure handling,
privacy review and a time budget before enabling it. No external routing
is active in this build.
