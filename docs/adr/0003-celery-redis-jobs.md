# ADR-0003: Run scans as Celery jobs, with job state stored in PostgreSQL

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

A scan downloads a repository and runs several external tools. It can take
minutes. HTTP requests must return immediately, the UI must show progress, and
failures, retries and interrupted workers must be handled.

## Options considered

1. **FastAPI `BackgroundTasks`** — runs in the API process.
2. **Lightweight queues** (RQ, Dramatiq, arq).
3. **Celery with Redis as the broker.**
4. **PostgreSQL-backed queue** (e.g. `SELECT ... FOR UPDATE SKIP LOCKED`).

## Decision

Use Celery with Redis as the message broker. The **source of truth for job
state is the `scan_jobs` table in PostgreSQL**, not Celery's result backend.
Queue messages carry only the scan job ID.

## Rationale

- `BackgroundTasks` would process untrusted repositories inside the API
  process and lose jobs on restart.
- Celery provides retries with limits, time limits, `acks_late` for
  redelivery after a worker crash, and is widely recognized.
- Keeping state in PostgreSQL means the UI, the audit trail and duplicate-scan
  prevention all read one consistent source. Redis can be flushed without
  losing history.
- Passing only an ID means a worker never trusts message contents; it loads
  and authorizes the job from the database.

## Consequences

- **Positive:** responsive API; crash recovery; worker isolation from the API.
- **Negative:** two extra moving parts (Redis, worker). Celery does not
  officially support Windows, so the worker always runs in Docker.
- **Follow-up:** a periodic task marks jobs stuck in `running` beyond the hard
  time limit as `failed`.

## Configuration commitments

- `task_acks_late = True`, `worker_prefetch_multiplier = 1`
- Per-task `soft_time_limit` and `time_limit`
- Bounded retries only for transient errors (network), never for validation
  errors or oversized repositories.
- Tasks are idempotent: re-running a job ID replaces that job's results.
