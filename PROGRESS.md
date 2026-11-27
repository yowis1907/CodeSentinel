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
- **ADR-0017:** ingestion and finalization stay on the trusted worker.
  An internal Compose analyzer handles Bandit, Gitleaks, Ruff and Syft.
  Valkey restricts its queues and the trusted transport validates finalize
  messages before acknowledgement tracking. Invalid result files produce
  partial coverage. OSV-Scanner stays networked on the worker.

- **Phase 9 (release 1.0.0, Claude):**
  - `docker-compose.prod.yml` uses released images only and publishes only
    `web` on localhost. It forces production mode and Secure cookies, and
    bounds the logs.
  - New `CS_TRUSTED_PROXY_CIDRS` in nginx. It fixes a gap: behind a TLS
    proxy, every client shared one IP in the rate limits.
  - Version 1.0.0 comes from `app.__version__` and is shown by `/health`.
  - `release.yml` runs on a tag: CI and E2E, then a GHCR push with
    provenance, a Syft SBOM and cosign keyless signing and attestation.
  - New docs: `DEPLOYMENT.md`, `RELEASE_CHECKLIST.md`. Updated:
    `SECURITY.md`, `LIMITATIONS.md`, `THREAT_MODEL.md` T-WEB-11.

Phase 9 local checks (2026-11-25):
- Backend: ruff, format, mypy, and 357 pytest tests passed. Frontend: lint,
  tsc, 28 tests and the build passed.
- The polling test now has a 10 s timeout. It failed at 5 s locally because
  of its own waits.
- actionlint is clean.
- The production stack (project `csrel`, web on 18080) passed these checks:
  - health and version, ready, HSTS and CSP; API docs return 404;
  - Secure cookies; no host ports except web;
  - register, `pg_dump`, wipe, `pg_restore`, then login 200;
  - image upgrade with migrate exit 0;
  - `check-analyzer.py`.
- Not run: a full scan in the production stack. The offline E2E covers scans.

Local ADR-0017 checks passed in the offline and production Compose stacks.
The analyzer could not connect to external HTTPS or PostgreSQL, write to
workspaces, or access unrelated Valkey keys. DB, GitHub and Anthropic
credentials were absent. All four Playwright tests passed including secret
leakage and cleanup. Phase 8 k6 recorded 0/359 endpoint errors and 10 of 15
database connections.

ADR-0017 [CI](https://github.com/yowis1907/CodeSentinel/actions/runs/45595212395)
and [E2E](https://github.com/yowis1907/CodeSentinel/actions/runs/45595212882)
passed at feature tip `9a813ec`, including Compose smoke and Trivy.
The first `main` reruns at `fc3c936` failed before any job steps. GitHub's
check annotations cite account payments or the Actions spending limit.
[Main CI](https://github.com/yowis1907/CodeSentinel/actions/runs/45596260182)
and [main E2E](https://github.com/yowis1907/CodeSentinel/actions/runs/45596260098).

Phase 8 [CI](https://github.com/yowis1907/CodeSentinel/actions/runs/45502345470)
and [E2E](https://github.com/yowis1907/CodeSentinel/actions/runs/45502345436)
passed on `main` at `6ea75c3`, including the runtime and image checks. The separate
[CodeQL run](https://github.com/yowis1907/CodeSentinel/actions/runs/45502345206)
still failed at upload because this private repo has code scanning disabled.

## Next

- **Claude approval pending (console data):** an owner-scoped overview endpoint
  would supply the distinct open-issue count and complete-history aggregates.
  The console currently uses the latest 100 scans for trends and severity.
  Global history search/sort needs scan list query parameters. Findings need
  server-side status, sort and grouping across pages. The dependency summary
  lacks an unpinned total, and coverage exposes skipped counts by reason but
  lacks their file paths. A scan stage field would make each live step observable
  in isolated mode. The console labels limited data and uses the existing API.

- **User action:** fix the GitHub Actions billing or spending limit, then
  rerun CI and E2E on `main`. Enable code scanning, or make the repo public,
  so CodeQL and live SARIF upload can be verified
  ([GitHub code scanning](docs/GITHUB_CODE_SCANNING.md)).
- **Tagging `v1.0.0` needs the user's explicit OK.** Do it only after main CI
  is green. Do a dry run with `v1.0.0-rc.1` first, following
  `docs/RELEASE_CHECKLIST.md`. Keyless signing writes the repository name to
  the public Sigstore log, so confirm that with the user first. Neither
  `release.yml` nor the release has run yet.
- All roadmap phases (0–9) are done. Ask the user before any new phase or
  bigger feature.
- Possible later work (not approved):
  - one analyzer container per job (closes the cross-job tampering risk);
  - OSV inside the sandbox;
  - an admin role or closed registration.

## Decisions (why)

- **Modular monolith (ADR-0001):** one backend codebase for the API, worker,
  analyzer and scheduler.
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

## UI polish handoff

**Last update** (2026-11-28, GPT): Finished `fix/ui-polish` in `..\CodeSentinel-ui`.
Motion, risk chart, paths, badges and drawer focus use the existing API.
Lint, TypeScript, 37 unit tests, build, npm audit and all five E2E tests
(including axe in both themes) passed in `csui` on port 18082. Updated 16
screenshots and added `docs/screenshots/console-motion.webm`.
Next: Claude reviews and merges the branch. Wire up the Console API in
the following turn. UI changes are committed in this branch.

## Last update

2026-11-25, GPT (Codex): Redesigned the console on `feat/ui-redesign`.
Added `lucide-react` for a single icon set and
`@fontsource-variable/plus-jakarta-sans` / `@fontsource-variable/jetbrains-mono`
to self-host the requested fonts under the existing CSP. Replaced both
previous font packages. CSS and native dialogs handle motion and focus.
Lint, TypeScript, 33 unit tests, the 373 kB JS build (114 kB gzip), npm audit
and five Docker Playwright tests passed. Browser tests checked axe, reduced
motion, drawer focus, the redacted fixture and widths of 375, 768, 1024 and
1440 px in both themes. Panel ink/muted contrast measured 14.65/6.26 in dark
and 15.94/7.46 in light, with a 5.24:1 CTA text contrast in both. Saved 16
fixture screenshots in `docs/screenshots/`.

Previous handoff (2026-11-25, Claude): Phase 9 (release 1.0.0) is implemented on
`feat/release-v1` and merged into `main` with `--no-ff` (merge `3a1e96e`).
`main` and `feat/release-v1` are pushed to origin (user approved).
No uncommitted changes. Nothing is tagged. The 1.0.0 tag and the
GitHub release wait for the user's OK and for a green CI.
