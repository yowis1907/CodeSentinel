# Architecture Decision Records

Each ADR records one significant decision: its context, the options
considered, the choice and its consequences. ADRs are not edited after
acceptance; a changed decision gets a new ADR that supersedes the old one.

Use [0000-template.md](0000-template.md) for new records.

| ADR | Decision | Status |
|-----|----------|--------|
| [0001](0001-modular-monolith.md) | Modular monolith | Accepted |
| [0002](0002-postgresql.md) | PostgreSQL as primary database | Accepted |
| [0003](0003-celery-redis-jobs.md) | Celery jobs, state in PostgreSQL | Accepted |
| [0004](0004-server-side-sessions.md) | Server-side sessions in HttpOnly cookies | Accepted |
| [0005](0005-repository-ingestion.md) | Tarball ingestion, never execute code | Accepted |
| [0006](0006-mvp-scanner-selection.md) | MVP scanners: Bandit, Gitleaks, Ruff, OSV-Scanner | Accepted |
| [0007](0007-ai-analysis-boundary.md) | AI analysis boundary | Accepted |
| [0008](0008-python-tooling.md) | Python 3.13 and uv | Accepted |
| [0009](0009-synchronous-sqlalchemy.md) | Synchronous SQLAlchemy with psycopg 3 | Accepted |
| [0010](0010-valkey-and-rate-limiting.md) | Valkey broker, fail-closed rate limiting | Accepted |
| [0011](0011-analyzer-hardening-and-finding-identity.md) | Analyzer hardening and finding identity | Accepted |
| [0012](0012-dependencies-sbom-licenses.md) | OSV-Scanner, deps.dev licenses, Syft SBOM | Accepted |
| [0013](0013-risk-scoring-model.md) | Risk scoring model and calibration | Accepted |
| [0014](0014-ai-provider-claude.md) | AI review with Claude via the Anthropic SDK | Accepted |
| [0015](0015-frontend-architecture.md) | Same-origin React SPA behind nginx | Accepted |
| [0016](0016-finding-management-and-sarif.md) | Tracked issue status, history and SARIF | Accepted |
| [0017](0017-analyzer-sandbox.md) | Offline analyzer isolation | Proposed |
