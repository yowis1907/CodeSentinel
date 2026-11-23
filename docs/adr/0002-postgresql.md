# ADR-0002: Use PostgreSQL as the primary database

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

CodeSentinel stores users, sessions, scan jobs, findings, dependency
inventories, SBOMs and an audit trail. Requirements that shape the choice:

- Strong transactional guarantees: a scan's results are written atomically.
- Concurrency control: the same user must not run two scans of the same commit
  at the same time.
- Semi-structured data: tool versions, coverage details, scanner-specific
  metadata and SBOM documents vary by tool.
- Integration tests must run against the same engine used in production.

## Options considered

1. **SQLite** — zero setup, single file.
2. **MySQL** — mature relational database.
3. **PostgreSQL** — mature relational database with rich types and indexing.

## Decision

Use PostgreSQL (major version 17) for all environments, including integration
tests via Testcontainers.

## Rationale

- **Partial unique indexes** (`UNIQUE ... WHERE status IN ('queued','running')`)
  enforce "one active scan per user, repository and commit" in the database
  itself, which is race-free. MySQL has no partial indexes.
- **`jsonb`** stores variable scanner metadata and CycloneDX documents with
  validation and indexing, without one table per tool.
- **SQLite** serializes writers and behaves differently from a server database
  under concurrent API and worker access. Testing against SQLite would hide
  real concurrency bugs.
- PostgreSQL is first-class in SQLAlchemy, Alembic and Testcontainers.

## Consequences

- **Positive:** integrity rules live in the schema; one engine everywhere.
- **Negative:** local development requires Docker; tests are slower than
  in-memory databases.
- **Follow-up:** `jsonb` columns must never become a dumping ground. Fields that
  are filtered or joined on get real columns.
