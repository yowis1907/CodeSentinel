# CodeSentinel

> **Status: early development (Phase 0 — engineering foundation).**
> Nothing is runnable yet. This README describes the planned system and will be
> updated as features are actually implemented.

CodeSentinel is a security-focused analysis platform for GitHub repositories.
It runs established open-source scanners against a repository, normalizes their
results into one finding model, and explains them with severity, confidence,
evidence and remediation guidance.

CodeSentinel is a personal software engineering project. It has **not** been
independently audited.

## Planned capabilities

| Area | Tooling | Planned phase |
|------|---------|---------------|
| Static security analysis | Bandit (Semgrep under evaluation) | 3 |
| Secret detection | Gitleaks | 3 |
| Code quality | Ruff | 3 |
| Dependency vulnerabilities | OSV-Scanner / OSV API | 4 |
| SBOM | Syft (CycloneDX JSON) | 4 |
| License inventory | Package metadata | 4 |
| AI explanations (opt-in) | LLM API, structured output | 5 |
| Reports | JSON, SARIF | 6–7 |

Verified scanner findings and AI-generated suggestions are always labeled
separately. A clean scan does not prove that a repository is secure.

## Design principles

- **Never execute submitted code.** Repositories are downloaded and read, never
  installed, built or run.
- **Treat repository content as untrusted input**, including file names,
  comments and README text.
- **Never store or display complete secrets.** Detected credentials are redacted.
- **Be honest about coverage.** Reports state what was analyzed and what was not.

## Architecture

Modular monolith: FastAPI backend, PostgreSQL, Celery workers with Redis,
React + TypeScript frontend.

| Document | Content |
|----------|---------|
| [Requirements](docs/REQUIREMENTS.md) | Functional and non-functional requirements, MVP scope |
| [Architecture](docs/ARCHITECTURE.md) | Components, analysis pipeline, finding model, scoring |
| [Database design](docs/DATABASE_DESIGN.md) | Schema, constraints, ownership rules |
| [Threat model](docs/THREAT_MODEL.md) | Assets, actors, threats and mitigations |
| [Security architecture](docs/SECURITY_ARCHITECTURE.md) | Security controls |
| [Limitations](docs/LIMITATIONS.md) | What CodeSentinel does not do |
| [ADRs](docs/adr/README.md) | Architecture decisions |

## Roadmap

| Phase | Focus |
|-------|-------|
| 0 | Engineering foundation: requirements, architecture, threat model, ADRs |
| 1 | Backend foundation: FastAPI, PostgreSQL, Alembic, Docker, tests |
| 2 | Safe repository ingestion and background jobs |
| 3 | Core security analysis and normalized findings |
| 4 | Dependencies, OSV, SBOM, licenses |
| 5 | Risk scoring and opt-in AI review |
| 6 | Frontend dashboard |
| 7 | Finding management, SARIF, GitHub Actions |
| 8 | Hardening and end-to-end testing |
| 9 | Release |

## License

[MIT](LICENSE)
