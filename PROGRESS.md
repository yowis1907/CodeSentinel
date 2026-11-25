# Progress

Shared handoff notes for the agents working on this repository (Claude Code
and Codex/GPT). Read this first; update it when a task is finished or a
decision is made. Keep it short. Details live in `docs/` and `CHANGELOG.md`.

## Project summary

CodeSentinel scans public GitHub repositories (Python first) for security
issues, secrets, vulnerable dependencies and quality problems. It produces a
0–100 risk score, an SBOM and JSON reports, with an optional AI review.

The backend is FastAPI with PostgreSQL (SQLAlchemy 2, Alembic) and Celery on
Valkey. It runs Bandit, Gitleaks, Ruff, OSV-Scanner and Syft. The frontend is
React 19, TypeScript, Vite and Tailwind 4, served by nginx. Everything runs in
Docker Compose.

## Done

Implemented phases of the roadmap (README → Roadmap):

- **Phase 0:** requirements, architecture, threat model and ADRs 0001–0008.
- **Phase 1:** FastAPI, PostgreSQL and Alembic; Argon2id auth with server-side sessions and CSRF; Docker and CI.
- **Phase 2:** safe tarball ingestion (repository code is never executed); Celery jobs; rate limiting.
- **Phase 3:** Bandit, Gitleaks and Ruff adapters; normalized findings, fingerprints, redaction, `tracked_issues`.
- **Phase 4:** OSV-Scanner dependencies, deps.dev licenses, Syft CycloneDX SBOM.
- **Phase 5:** risk scoring (ADR-0013); opt-in Claude AI review (ADR-0007, ADR-0014).
- **Phase 6:** React web UI (ADR-0015); nginx `web` service on `127.0.0.1:8080`; `GET /scans/{id}/report`.
- **Phase 7:** finding status updates and history, SARIF, exact commit scans, and a GitHub Actions upload step.
- **Phase 7 review:** resolved findings reopen on recurrence before scoring,
  owner-only history is available in the API and UI, and exact SHAs require
  repository branch evidence. Compose smoke separates health and process
  checks, and CodeQL can read workflow run metadata. See ADR-0016.
- **Phase 8 (outside ADR-0017):** offline Compose browser coverage, manual k6
  baseline, bounded API requests and throttles, session revocation on password
  change, container restrictions, and CI dependency, secret and image checks.
  See [security self-review](docs/SECURITY_AUDIT.md) and
  [load baseline](docs/PERFORMANCE.md).

Last locally verified (2026-11-25, Phase 8): 330 backend tests, 28 frontend
unit tests and 4 Chromium tests passed. Lint, format, type checks and build
passed. All seven Compose service restrictions and a fresh database startup
passed. k6 recorded 0/359 endpoint errors and 10 of 15 database connections.

Phase 8 [CI](https://github.com/yowis1907/CodeSentinel/actions/runs/45502345470)
and [E2E](https://github.com/yowis1907/CodeSentinel/actions/runs/45502345436)
passed on `main` at `6ea75c3`, including the runtime and image checks. The separate
[CodeQL run](https://github.com/yowis1907/CodeSentinel/actions/runs/45502345206)
still failed at upload because this private repo has code scanning disabled.

GitHub [CI](https://github.com/yowis1907/CodeSentinel/actions/runs/45494351408)
passed all jobs on merge commit `1ae4633`, including the Compose smoke test.
[CodeQL](https://github.com/yowis1907/CodeSentinel/actions/runs/45494351453)
passed the previous workflow metadata check and failed at upload because
code scanning is disabled on this private personal repository.

## Next

- **Claude review:** inspect Phase 8 in `b8947c9..6ea75c3`. Start with the
  offline E2E boundary and leak checks, then password and session changes,
  API limits and headers, and the image patches. Check the self-review and
  k6 baseline against their evidence.
- **ADR-0017:** Claude selected the long-lived Compose analyzer. Implementation
  is paused on `feat/analyzer-sandbox` for approval of transport-level validation.
  The installed Kombu Redis transport writes serialized messages with LPUSH.
  Valkey ACLs can restrict the destination key, and Celery dispatches by the
  task name carried inside the message. A finalize queue ACL alone therefore
  cannot enforce finalize-only dispatch on a worker that also registers ingest
  and maintenance tasks. This was verified in the installed transport and
  consumer source. Runtime isolation and CI remain unverified.
  The dedicated finalize queue and consumer validation were approved.
  Further source inspection found that Kombu's Redis BRPOP returns the
  actual list key, but the virtual transport does not pass it to Celery's
  task handler. Kombu's QoS records message-supplied routing information
  before the handler and uses it to choose queues during redelivery.
  Next step after approval: add a worker-side Kombu Redis transport guard
  at delivery, before QoS or dispatch. Use the actual list key to permit only
  a bounded finalize message containing a UUID and no embedded callbacks or
  chains. Test that a mismatched route never enters the redelivery store.
  Then implement the Compose sandbox.
- Verify a live SARIF upload when GitHub code scanning is available.
  See [GitHub code scanning](docs/GITHUB_CODE_SCANNING.md).
- **Phase 9:** release; `DEPLOYMENT.md`.

## Decisions (why)

- **Modular monolith (ADR-0001):** one codebase with two processes (API and worker), simple to run.
- **Never execute or install repository code (ADR-0005):** download a tarball and extract it with `tarfile` `filter="data"`.
- **Repository config and inline suppressions are ignored (ADR-0011):** `# nosec`, `# noqa` and tool configs can't hide findings.
- **Synchronous SQLAlchemy (ADR-0009)** and **Valkey with fail-closed rate limits (ADR-0010).**
- **Risk score (ADR-0013):** 0 means low risk and 100 high. The model is saturating and has these rules:
  - development dependencies and test code are discounted;
  - AI and license findings are never scored.
- **AI review (ADR-0007, ADR-0014):** opt-in per scan; only redacted excerpts are sent; output is unverified and unscored.
- **Same-origin UI behind nginx, no CORS (ADR-0015).**
- **Semgrep and PDF reports are deferred** (Semgrep because of its rules license).
- **Process:**
  - ask the user before starting each roadmap phase;
  - docs are written in English, and the chat with the user is in Turkish;
  - one `feat/<topic>` branch per phase, with logical commits, merged into `main` with `--no-ff`.

## Known issues / watch out

- **AI review was never tested against the live Claude API:** there is no key. It was tested with a fake client only.
- **Local tests need the scanner binaries:**
  - Gitleaks, OSV-Scanner and Syft `.exe` files are in `.tools/`, which is gitignored;
  - set `CS_SCANNER_BIN_DIR=<repo>\.tools` before running tests.
- **Integration tests need Docker Desktop running** (Testcontainers). Docker Desktop is sometimes stopped.
- **`uv` may not be on PATH:** it is in the Microsoft Store Python user `Scripts` directory.
- **`network`-marked tests call OSV and deps.dev**, so they need internet access.
- **Edits on disk may come from the other agent.** Treat them as deliberate and check `git diff` before overwriting.
- More limitations: `docs/LIMITATIONS.md`.

## Last update

2026-11-25, GPT (Codex): On `feat/analyzer-sandbox`. The frontend Dockerfile
now removes unused modules and upgrades Alpine packages without exact version
pins. The upstream image package set was not verified against the full
previous patch set. Docker engine was unavailable locally, so the build,
image scan, CI and E2E are unverified. Sandbox implementation awaits approval
of the transport guard. Branch has not been merged or pushed.
