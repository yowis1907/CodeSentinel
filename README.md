# CodeSentinel

> **Status: v1.0.0, first release.** Production setup:
> [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
> What it does: account/session authentication with rate limiting, and
> asynchronous scans of public GitHub repositories with Bandit, Gitleaks, Ruff,
> OSV-Scanner and Syft: normalized, redacted, deduplicated findings, a
> dependency inventory with known vulnerabilities, licenses and scope, a
> CycloneDX SBOM, a documented risk score and an opt-in AI review, through the
> API and a web interface (scan list, live progress, findings, dependencies,
> coverage, finding status updates, and JSON, SARIF and SBOM downloads).
> The [GitHub Actions upload step](docs/GITHUB_CODE_SCANNING.md) publishes
> a report supplied by the caller.

CodeSentinel is a security-focused analysis platform for GitHub repositories.
It runs established open-source scanners against a repository, normalizes their
results into one finding model, and explains them with severity, confidence,
evidence and remediation guidance.

CodeSentinel is a personal software engineering project. It has **not** been
independently audited.

## Planned capabilities

| Area | Tooling | Planned phase |
|------|---------|---------------|
| Static security analysis | Bandit (Semgrep under evaluation) | 3 ✓ |
| Secret detection | Gitleaks | 3 ✓ |
| Code quality | Ruff | 3 ✓ |
| Dependency vulnerabilities | OSV-Scanner / OSV API | 4 ✓ |
| SBOM | Syft (CycloneDX JSON) | 4 ✓ |
| License inventory | deps.dev via OSV-Scanner | 4 ✓ |
| Risk score | Documented model (ADR-0013) | 5 ✓ |
| AI explanations (opt-in) | Claude API, structured output | 5 ✓ |
| Reports | JSON, SARIF | 6–7 ✓ |

Verified scanner findings and AI-generated suggestions are always labeled
separately. A clean scan does not prove that a repository is secure.

## Design principles

- **Never execute submitted code.** Repositories are downloaded and read, never
  installed, built or run.
- **Treat repository content as untrusted input**, including file names,
  comments and README text.
- **Never store or display complete secrets.** Detected credentials are redacted.
- **Be honest about coverage.** Reports state what was analyzed and what was not.

## Web console

![Security overview in dark mode](docs/screenshots/overview-dark.png)

![Scan results in light mode](docs/screenshots/scan-light.png)

[Sign-in screen](docs/screenshots/login-dark.png) ·
[Finding details](docs/screenshots/finding-dark.png) ·
[More screenshots](docs/screenshots/)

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
| [API specification](docs/API_SPECIFICATION.md) | Endpoints implemented so far |
| [Testing strategy](docs/TESTING_STRATEGY.md) | Test layers and security tests |
| [Limitations](docs/LIMITATIONS.md) | What CodeSentinel does not do |
| [ADRs](docs/adr/README.md) | Architecture decisions |

## Running locally

Requirements: Docker with Compose. For running tests outside Docker:
[uv](https://docs.astral.sh/uv/).

```powershell
Copy-Item .env.example .env   # then set POSTGRES_PASSWORD to a random value
docker compose up -d --build
```

Open the app at **`http://127.0.0.1:8080`** (nginx serves the UI and proxies
`/api`). The API is also published on `http://127.0.0.1:8000`; interactive docs
at `http://127.0.0.1:8000/api/docs`. Migrations run automatically through the
`migrate` service.

Frontend development with hot reload (needs Node 26, see `frontend/.nvmrc`;
the API must be running):

```powershell
cd frontend
npm ci
npm run dev      # http://127.0.0.1:5173, proxies /api to :8000
npm test ; npm run lint ; npx tsc -p .
```

Tests (Docker must be running for integration tests; Gitleaks must be on
`PATH` or in `CS_SCANNER_BIN_DIR`, see
[docs/TESTING_STRATEGY.md](docs/TESTING_STRATEGY.md)):

```powershell
cd backend
uv sync
uv run pytest
uv run ruff check . ; uv run ruff format --check . ; uv run mypy
```

See [docs/TESTING_STRATEGY.md](docs/TESTING_STRATEGY.md) and
[docs/API_SPECIFICATION.md](docs/API_SPECIFICATION.md).

## Roadmap

| Phase | Focus | Status |
|-------|-------|--------|
| 0 | Engineering foundation: requirements, architecture, threat model, ADRs | Done |
| 1 | Backend foundation: FastAPI, PostgreSQL, Alembic, Docker, tests | Done |
| 2 | Safe repository ingestion and background jobs | Done |
| 3 | Core security analysis and normalized findings | Done |
| 4 | Dependencies, OSV, SBOM, licenses | Done |
| 5 | Risk scoring and opt-in AI review | Done |
| 6 | Frontend dashboard | Done |
| 7 | Finding management, SARIF, GitHub Actions | Done |
| 8 | Hardening and end-to-end testing | Done |
| 9 | Release | Done |

## License

[MIT](LICENSE)
