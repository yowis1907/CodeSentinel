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

- **Console (after 1.0.0):**
  - GPT redesigned the console and polished its motion, the risk trend and
    the status badges.
  - Claude added the console API: `/overview`, scan list query, finding
    sort, status and exact filters, `/findings/groups`, dependency `summary`.
  - GPT wired the console to that API.

## Next

- **GitHub (2026-11-28):** the repo is now public, so Actions runs again.
  - `main` at `9db79f1`: CI (backend, frontend, Docker images, prod-like
    smoke), E2E and CodeQL all passed.
  - CodeQL reports 0 open alerts. Dependabot reports 0.
  - GitHub secret scanning is disabled. The user may enable it.
  - The fix that made CI pass: `docker-compose.prod.yml` repeats
    `build: !reset null` per service. Older Compose ignores `!reset` that
    comes through a merge key.
  - Not yet done: a live SARIF upload from a scanned repository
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

- **No live scan `stage` field:** isolated ingest holds the job row lock for
  the whole download. A mid-ingest commit would release the lock, and a
  redelivered message could then run ingest twice. The UI shows
  queued/preparing, then analyzing at 60%.
- **No skipped file paths in coverage:** counts by reason are enough, and
  storing repository paths adds retention cost.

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

## Last update

2026-11-28, Claude: **CodeSentinel `v1.0.0` is released.** It is GitHub's
"Latest" release: https://github.com/yowis1907/CodeSentinel/releases/tag/v1.0.0
- The release workflow passed: CI, E2E, images, signing and release.
- Images:
  - `ghcr.io/yowis1907/codesentinel-backend:1.0.0@sha256:a2474b3ae07ef8ab61d1624c4b935baf13b8c5ff94b7f89db904658891ae32f0`
  - `ghcr.io/yowis1907/codesentinel-web:1.0.0@sha256:835c73f277658e1b0ea6415020fea5ec69d7ec877a22464d9e130f6d7908e257`
- Claude verified both with cosign v3.1.5: the signature and the CycloneDX
  attestation are valid for the `v1.0.0` workflow identity, and the rc.1
  identity is rejected.
- These images were rebuilt from `4981870`. rc.1 was built from `3049ea5`.
  The only changes since rc.1 are test ids and docs, so the rc.1 production
  validation still applies.

Next (each needs the user's approval):
- "Possible later work": one analyzer container per job, OSV inside the
  sandbox, an admin role or closed registration.
- The AI review has never run against the live Claude API.
- Clean up old worktrees once nobody uses them: `CodeSentinel-ui`,
  `CodeSentinel-wiring`, `CodeSentinel-rc1`.

### Earlier notes (2026-11-28)

2026-11-28, Claude:
- **`v1.0.0-rc.1` released** (GitHub pre-release). The release workflow
  passed: CI, E2E, images, signing and release.
  - GHCR images are public (anonymous pull works). Digests are in the release
    notes.
  - Claude verified both images with cosign v3.1.5 from Windows: the
    signature and the CycloneDX SBOM attestation are valid for the release
    workflow identity, and a wrong repository identity is rejected. Both
    images carry BuildKit SLSA provenance.
- **Public-repo security audit** (Claude, double check after GPT):
  - Gitleaks covered all 87 commits on every ref. The only findings are the
    3 ignored synthetic fixtures.
  - No local `.env` value, real key format, personal email or local path
    appears in history. Commits use `Baran <baran@example.com>`.
  - GitHub side:
    - 2 closed PRs, no comments, no issues, no repo secrets;
    - workflow token is read-only by default;
    - 38 run logs scanned clean;
    - the 11 test-report artifacts only held fake fixture tokens via pytest
      ids. Fixed in `38b0eee` (named ids). Old artifacts expire after 14
      days.
- **rc.1 review:** Claude reviewed
  GPT's rc.1 validation (below): `csrc1` left no containers or volumes, the
  temp env files are gone, and the screenshot matches the dev baseline.
- **GitHub settings enabled with the user's OK (2026-11-28):**
  - secret scanning with push protection; non-provider patterns need
    paid GHAS and stayed off;
  - Dependabot alerts and security updates;
  - workflow approval for all outside contributors;
  - ruleset "Protect main": no deletion, no force-push. Rewriting `main`
    history is now blocked.

### rc.1 validation (GPT)

All checks passed on 2026-11-28 in the separate `csrc1` production
Compose project at `127.0.0.1:18090`.

- **Images and startup:** Compose had zero build entries and ran with
  `--no-build`. All backend services used the published rc.1 digest
  `sha256:d957e9227ba63e4a81c834386670996adb133a548c097399d2cc4139a8b16d9a`.
  Web used `sha256:32b74675bf6db7160e14c94b251d3ebba18eec94d59efbd07d344166979ec7f0`.
  Migration exited 0. Health returned version `1.0.0`, readiness returned
  `ready`, and API docs returned 404.
- **Security:** HSTS and strict CSP passed. PostgreSQL, Valkey and API had
  no published ports. All four analyzer isolation checks passed:
  external HTTPS and PostgreSQL unreachable, workspace writes denied,
  database/GitHub/AI/trusted broker credentials absent, and Valkey ACL
  blocking unrelated keys and reverse queue access.
- **Live scan:** Chromium registration returned 201 and set a Secure,
  HttpOnly session cookie. The UI scan of `fportantier/vulpy` completed
  with AI disabled at `5249cc8b05a1c37f6b2f757b1cf16a509c327122`.
  Results matched the baseline: 126 findings (5 high, 39 medium, 82 low),
  risk score 50, and nine dependencies. Bandit, Gitleaks, Ruff,
  OSV-Scanner and Syft all reported `ok`.
- **UI and downloads:** Overview, a finding drawer, Dependencies and
  Coverage opened. JSON, SARIF 2.1.0 and CycloneDX SBOM downloads parsed.
  A dark scan screenshot is at `%TEMP%\cs-rc1-scan-dark.png`.
- **Logs and cleanup:** The generated account password and requested
  credential patterns were absent from Compose logs. Removed the
  `csrc1` containers, volumes, networks and both temporary config files.
