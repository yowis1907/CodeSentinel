# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Phase 2 repository ingestion: strict GitHub URL parsing, GitHub client with
  redirect allowlist and streamed size caps, safe tarball extraction (links and
  special files skipped, traversal rejected, file and size caps), repository
  inventory (languages, configuration files, project types).
- `repositories` and `scan_jobs` tables with a partial unique index preventing
  duplicate active scans.
- Scan API: `POST /scans`, `GET /scans`, `GET /scans/{id}` with ownership checks.
- Celery worker and beat with Valkey broker; stale-job reaper; workspace
  cleanup after every job.
- Fail-closed rate limiting for login, registration and scan creation
  (ADR-0010).
- Phase 1 backend foundation: FastAPI application with JSON logging and
  security headers, PostgreSQL via SQLAlchemy 2 and Alembic, initial migration
  (`users`, `sessions`).
- Account registration, login, logout and current-user endpoints with Argon2id
  password hashing, server-side sessions stored as token hashes, idle and
  absolute expiry, and CSRF protection.
- Liveness and readiness health endpoints.
- Unit and integration tests (Testcontainers PostgreSQL), including
  authentication, CSRF and migration round-trip tests.
- Dockerfile (non-root, digest-pinned base) and Docker Compose stack with a
  migration service.
- GitHub Actions CI (lint, format, types, tests, image build), CodeQL and
  Dependabot configuration; actions pinned to commit SHAs.
- ADR-0009 (synchronous SQLAlchemy), API specification, testing strategy.
- Phase 0 engineering foundation: requirements, architecture, database design,
  threat model, security architecture, known limitations.
- Architecture Decision Records 0001–0008.
- Repository configuration: `.gitignore`, `.gitattributes`, `.editorconfig`,
  MIT license, security policy and contribution guide.
