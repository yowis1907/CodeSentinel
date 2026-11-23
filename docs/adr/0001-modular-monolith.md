# ADR-0001: Build CodeSentinel as a modular monolith

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

CodeSentinel has several functional areas: authentication, repository
ingestion, analyzers, scoring, reporting and a web UI. Long-running scans must
not block API requests.

The project is built by one developer who is learning the stack. Operational
simplicity matters: every extra deployable service adds configuration,
networking, failure modes and tests.

## Options considered

1. **Microservices** — one service per area (ingestion, analysis, reporting),
   communicating over HTTP or a message bus.
2. **Single unstructured application** — one codebase with no enforced
   internal boundaries.
3. **Modular monolith** — one backend codebase and deployable, split into
   modules with clear boundaries, plus a separate worker process that runs the
   same code for background jobs.

## Decision

Use a modular monolith. The FastAPI application and the Celery worker share
one Python codebase. Long-running scans run in the worker process, not in API
requests.

## Rationale

- Microservices solve team-scaling and independent-deployment problems this
  project does not have, and add distributed-systems complexity
  (network failures, data consistency, service discovery).
- An unstructured application would make security boundaries hard to see and
  test. For example, ownership checks belong in one data-access layer.
- A modular monolith keeps one codebase and one database while still enforcing
  boundaries through package structure: `api` → `services` → `repositories`,
  with `analyzers` isolated behind a common interface.
- The worker process provides the isolation that matters most: untrusted
  repository content is processed outside the API process.

## Consequences

- **Positive:** one codebase to test, one migration history, simple local
  setup with Docker Compose, transactions instead of distributed consistency.
- **Negative:** API and worker scale together as one codebase; a bug in a
  shared module can affect both processes.
- **Follow-up:** if analyzer isolation needs to be stronger, analyzers can
  later run in a separate sandboxed container without changing the module
  boundaries. That would be a new ADR.
