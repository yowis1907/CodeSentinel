# ADR-0009: Use synchronous SQLAlchemy with psycopg 3

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

FastAPI supports both `async def` and plain `def` endpoints. SQLAlchemy 2 offers
synchronous and asyncio APIs. The Celery worker (Phase 2) is synchronous and
shares the data-access layer with the API.

## Options considered

1. **Async SQLAlchemy** (`asyncpg` or async psycopg) in the API, sync in the worker.
2. **Sync SQLAlchemy everywhere**, with FastAPI running `def` endpoints in its
   thread pool.

## Decision

Synchronous SQLAlchemy 2 with the psycopg 3 driver, everywhere. API endpoints
that touch the database are plain `def` functions.

## Rationale

- One repository layer serves both API and worker; no duplicated async/sync
  code paths.
- The API's workload is short CRUD queries; scanning, the expensive part, runs
  in the worker. The thread pool is sufficient for the expected load.
- Async database code adds pitfalls (lazy loading raises, session sharing
  across tasks) without a measurable benefit here.

## Consequences

- **Positive:** simpler code and tests; shared data access.
- **Negative:** each in-flight request holds a thread; very high concurrency
  would need more workers or a later migration to async.
- **Follow-up:** revisit if load tests in Phase 8 show thread-pool saturation.
