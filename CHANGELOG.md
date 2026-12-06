# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Require administrator approval for self-service registrations. Add the
  review console, account audit events and optional SMTP alerts (ADR-0020).

### Removed

- Retire AI review for new scans and remove the Anthropic SDK and configuration.
  Historical reviews remain available to scan owners (ADR-0021).

### Security

- Disable additional analyzer swap, verify OSV snapshot archive digests in
  the worker, and require an explicit Docker socket GID in production.
- Run each scan in a separate networkless analyzer container with per-job
  workspace and results mounts (ADR-0018).
- Run OSV-Scanner offline against a refreshed advisory snapshot and enrich
  licenses from validated package coordinates (ADR-0019).

## [1.0.0] - 2026-11-28

First release. It covers roadmap phases 0–9.

### Added (console API)

- `GET /api/v1/overview`: scan totals, per-repository risk trends and open
  findings in each repository's latest finished scan.
- Scan list search (`q`), status filter and sort.
- Findings status, exact file and rule filters, sort options, and
  `GET /scans/{id}/findings/groups` for group counts across all pages.
- Whole-scan dependency `summary` (total, vulnerable, unpinned, direct).

### Changed

- Wired the web console to account-wide overview totals, server-side scan and
  finding queries, finding groups and whole-scan dependency summaries.
- Updated chart labels, the risk gauge animation and scan badge typography.

- Polished console motion and reduced-motion support, added an accessible risk
  trend, and improved scan badges and finding paths.
- Redesigned the web console with a responsive navigation rail, command
  palette, overview, accessible theme controls, live scan stages and an
  interactive finding review workflow.
- Added client-side repository trends, severity distribution and analyzer
  coverage charts using existing API data.

### Added (Phase 9)

- Production Compose override (`docker-compose.prod.yml`). It uses released
  images and publishes only the web UI on localhost. It forces production
  mode and Secure cookies, and bounds container logs.
- Optional `CS_TRUSTED_PROXY_CIDRS` for the web container. Behind a TLS
  proxy, the API rate limits then see real client addresses.
- Single release version, reported by `GET /api/v1/health`.
- Tag-triggered release workflow. It runs CI, then pushes images to GHCR. It
  signs them with cosign (keyless) and attaches CycloneDX SBOM attestations
  and build provenance.
- Deployment guide, release checklist and updated security policy.

### Fixed

- Hardened API and nginx headers, request limits, validation responses, and
  container runtime settings.
- Reopen resolved findings when they recur. Restore them to risk scoring and
  SARIF and record the transition in history.
- Require evidence that an exact commit belongs to the named repository.
- Wait for healthy Compose services separately from Celery processes and check
  the migration exit code.
- Grant CodeQL read access to Actions run metadata.
- Update API and limitations documentation for Phase 7.
- Pin the patched upstream nginx-unprivileged slim image and remove the
  Alpine package overrides from the nginx build.
- Apply Debian's libzstd security update in the backend runtime image.

### Added

- Offline Playwright and axe checks, dependency and image audit coverage,
  and a manual k6 baseline.
- Isolate offline analyzers in a dedicated Compose service with restricted
  Valkey access, validated result handoff and cleanup (ADR-0017).
- Password change with revocation of all sessions, and separate per-user
  budgets for finding updates and downloads.
- Owner-only finding status history in the API and finding detail sheet.
- Finding status updates with required reasons and append-only history.
- SARIF 2.1.0 downloads and a GitHub Actions upload step with commit validation.
- Optional exact commit SHA when starting a scan, including for pull request reports.

### Added (Phase 6)

- Phase 6 web interface (ADR-0015): React + TypeScript + Tailwind SPA with
  sign-in/registration, scan list, new-scan form with AI opt-in, live progress,
  risk verdict with its assessment, findings with filters and a detail sheet,
  dependencies, AI review and coverage views, JSON report and SBOM downloads.
- `GET /scans/{id}/report` JSON report (sorted, deterministic, redacted).
- nginx web container (same-origin `/api` proxy, SPA fallback, strict CSP,
  non-spoofable `X-Forwarded-For`) and a `web` service in Docker Compose.
- Frontend tests (Vitest, Testing Library, MSW, axe); CI frontend job,
  production-like compose smoke test, CodeQL for TypeScript, Dependabot for npm.
- Node 26 pinned for local, CI and Docker builds.

### Added (Phase 5)

- Phase 5 risk scoring (ADR-0013): 0–100 overall and per-category scores with
  a stored breakdown, exclusions and floors; an assessment that distinguishes
  "no issues" from "no issues in analyzed files" and "analysis incomplete".
  Calibrated on real scans.
- Dependency scope (runtime / development / unknown) from manifests.
- Opt-in AI review with Claude (ADR-0007, ADR-0014): `ai_review` flag on scan
  creation, `GET /scans/{id}/ai-review`, `ai_reviews` table, AI observations as
  unscored `source = "ai"` findings, separate rate limit.

### Changed

- The risk model draft from Phase 0 overstated risk for development-only
  dependencies and example code; it now applies scope factors, one penalty per
  package and a cap on test/example code (ADR-0013).

### Added (Phase 4)

- Phase 4 dependency analysis (ADR-0012): OSV-Scanner adapter with full
  dependency inventory, advisory grouping, CVSS-based severity, fixed and
  recommended versions; direct/transitive and pinned/unpinned classification
  from requirements, PEP 621, Poetry and Pipfile manifests.
- License inventory from deps.dev with categorization; copyleft and unknown
  licenses reported as `license` findings (not legal advice).
- CycloneDX SBOM from Syft, enriched with licenses, stored per scan and
  downloadable via `GET /scans/{id}/sbom`.
- `GET /scans/{id}/dependencies` with vulnerability, relationship, license
  and text filters.
- `dependencies`, `vulnerabilities`, `dependency_vulnerabilities` and
  `sbom_records` tables.
- Worker image and CI install OSV-Scanner 2.7.1 and Syft 1.57.2, verified by
  SHA-256.

### Fixed

- OSV-Scanner reported only vulnerable packages, so the inventory was
  incomplete (`--all-packages`).
- SBOM license enrichment missed packages whose versions differed only in
  trailing zeros (`5.3` vs `5.3.0`).

### Added (Phase 3)

- Phase 3 core analysis: Bandit (security), Gitleaks (secrets) and Ruff
  (quality) adapters producing one normalized finding model with severity,
  confidence, CWE, redacted evidence and remediation.
- Analyzer hardening (ADR-0011): repository-controlled configuration and
  inline suppressions are ignored; tools run without a shell, without
  application secrets in their environment, with per-tool timeouts and output
  caps.
- Secondary redaction of credential-like values in all stored text; Gitleaks
  runs with `--redact=100`.
- Stable finding fingerprints, duplicate merging, `tracked_issues` and
  `findings` tables; issue status survives re-scans.
- `GET /scans/{id}/findings` (filters, search, severity ordering, counts) and
  `GET /scans/{id}/findings/{finding_id}`; scans become `partial` when an
  analyzer fails.
- Worker image ships pinned Bandit and Ruff (from `uv.lock`) and Gitleaks
  8.30.1 verified by SHA-256; CI installs the same Gitleaks the same way.

### Fixed

- Bandit read `.bandit` files from scanned repositories, letting them skip
  tests (found by a test before release).
- The per-analyzer findings cap was applied before duplicate merging and could
  drop distinct findings.
- Dict-style secrets such as `"password": 'x'` were not redacted.

### Added (earlier phases)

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
