# Local API load baseline

## Run

Use the offline Compose stack from [Testing Strategy](TESTING_STRATEGY.md).
Install k6 separately. From the repository root run the PostgreSQL sampler
and k6 in two shells at the same time.

```powershell
./perf/sample-pool.ps1
```

```powershell
$env:BASE_URL = 'http://127.0.0.1:8080'
k6 run --quiet perf/local-stack.js
```

The sampler outputs timestamp, active connections and total connections.
It reads `pg_stat_activity` for the API's `codesentinel-api` application
name. Run against a disposable fixture stack. k6 creates a synthetic
account and scan before the measured scenarios. Nothing runs in CI.

## Measured baseline

2026-11-25. Windows host, Docker Desktop Linux containers, Compose 5.6.1,
k6 2.4.0. The API had a 1 CPU and 512 MiB cap. PostgreSQL had a 1 CPU and
512 MiB cap. Nginx served the fixture stack at `127.0.0.1:18081`. Ten
read VUs ran for 20 seconds while one login arrived every five seconds.
Local backend tests and image scanning also used the host during this run.

| Endpoint | p95 |
|---|---:|
| Login | 644.58 ms |
| Scan list | 233.58 ms |
| Findings pages | 487.53 ms |
| JSON report | 292.45 ms |

Endpoint error rate was **0/359 (0%)**. Of 45 PostgreSQL samples, peak
API connections were **10 of 15** (5 pooled plus 10 overflow), with
**1 active query** at a sample point. Overflow was used. The pool limit
was not observed, and neither thread-pool wait time nor short spikes
between samples were measured. Findings p95 was close to the 500 ms
fixture threshold.

This run gives no basis to change ADR-0009. A longer isolated run with
larger result sets and direct thread and connection checkout timing can
inform a future review.
