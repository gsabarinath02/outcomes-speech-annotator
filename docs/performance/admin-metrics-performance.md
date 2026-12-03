# Production metrics performance

Measured 3 December 2026 on annotator-tool-amc (IRIS 16: 39,092 tasks and 110,973 scored source pairs). The service measurements use real PostgreSQL, read-only repeatable-read transactions, and no synthetic production writes. They exclude browser/WAN latency.

| Measurement | Time |
| --- | ---: |
| Original complete metrics calculation | 63.412 s |
| First optimization | 11.434 s |
| Final optimized calculation | 6.337 s |
| Final repeated calculation, without response caching | 7.274 s |

The first comparison returned identical metric sections on one database snapshot. The final projection/normalization comparison also returned identical sections on a repeatable-read snapshot; that comparison used the already-verified native exact distance in the reference path to avoid another long CPU-bound run. Generated-at timestamps, idle minutes and elapsed session minutes are excluded from comparisons because wall-clock time advances. Exact distance is checked against an independent full-matrix oracle; normalization is checked against the original implementation over Unicode samples.

## Changes

- Exact word/character Levenshtein distance uses RapidFuzz without cutoffs or approximate matching. Normalization preserves NFKC, case folding, punctuation and whitespace semantics. See the [official distance documentation](https://rapidfuzz.github.io/RapidFuzz/Usage/distance/Levenshtein.html).
- One read-only task projection replaces duplicate ORM task loads. Transcript variants use one scoped column query instead of many select-in batches. Empty PII/masking arrays avoid JSON decoding while populated historical values remain included.
- Audit and status reads fetch only actor, task, status and timestamps. Indexed task subqueries replace a bind parameter for every task. Security totals aggregate in PostgreSQL rather than loading every security event and its payload.
- A bounded process-local snapshot cache holds at most 32 organization/filter combinations for 15 seconds. Same-key requests share one computation. Authentication, account activation, session replacement, role and organization access are checked before every cache lookup. Errors are not cached. Set `METRICS_SNAPSHOT_TTL_SECONDS=0` to disable; allowed range is 0–60 seconds. Each worker has its own cache. The response's existing `generated_at` and UI Updated timestamp identify the snapshot age. Cached user activity/metadata can also be up to this age.
- At most two admin metrics requests enter the database dependency path together. Additional reports wait asynchronously, leaving the remaining normal database admission slots available for annotation requests. Admission expiry returns retryable 503. Cancellation releases both semaphores.
- Obsolete browser metrics requests are aborted on filter/organization changes and unmount. A 30-second deadline ends stalled requests, including stalled session refresh. The page offers an explicit retry and distinguishes loading/unavailable task counts from an empty result. No automatic annotation-write retries were added.

## Database and deployment

The production queue/navigation migration `20260905_0026` and its indexes were already present. These changes require **no new database migration** and do not alter annotation records, permissions, assignments or metric definitions. No VM/PostgreSQL restart is required. Backend code and dependency staging, spare-port verification, frontend production build, cutover and post-deploy timings are documented below once verified.

## Validation

The regression suite checks query count and absence of historical JSON payloads, unchanged error-rate/productivity semantics, cache scope/expiry/coalescing/failure, authorization after cached results, admission capacity/cancellation, frontend timeout/retry/abort behavior, and existing dataset navigation. Local production frontend build passed. Production capacity still depends on dataset size, hardware, other workloads and worker count; a single measured organization is not an unlimited capacity guarantee.
