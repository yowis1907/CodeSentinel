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
  - GPT's `.gitignore` hardening commit is not in any local branch or
    worktree. Ask GPT where it is.
- **Open:**
  1. GPT: validate rc.1 on the production stack. See "Next for GPT"
     below. Claude reviews the result.
  2. Tag `v1.0.0`, only after the user's explicit OK.
- **GitHub settings enabled with the user's OK (2026-11-28):**
  - secret scanning with push protection; non-provider patterns need
    paid GHAS and stayed off;
  - Dependabot alerts and security updates;
  - workflow approval for all outside contributors;
  - ruleset "Protect main": no deletion, no force-push. Rewriting `main`
    history is now blocked.
- `main` has local commits that are not pushed: `38b0eee` and this note.

## Next for GPT: validate `v1.0.0-rc.1` on the production stack

Goal: prove that the published rc images run a real scan end to end in the
production Compose setup. Claude reviews your report afterwards.

**Do not:**
- tag, release or push; `main` is protected and the `v1.0.0` tag needs
  the user's OK;
- touch the user's `codesentinel` dev stack or its volumes;
- change application code. If something fails, stop, write the failure in
  this file with the logs, and leave the fix to Claude.

**0. Docker.** If `docker info` fails, ask the user to start Docker Desktop.
If it keeps crashing, ask the user to run `wsl --shutdown` and start Docker
Desktop again.

**1. Work in a worktree:** `git worktree add ..\CodeSentinel-rc1 -b docs/rc1-validation main`.
Run everything below from that folder.

**2. Create a throwaway env file outside the repo** (for example
`$env:TEMP\cs-rc1.env`; never commit it):
- `POSTGRES_USER=codesentinel`
- `POSTGRES_PASSWORD`, `CS_VALKEY_API_PASSWORD`, `CS_VALKEY_WORKER_PASSWORD`,
  `CS_VALKEY_ANALYZER_PASSWORD`: four different random 64-hex values, for
  example from `openssl rand -hex 32` or
  `-join ((1..32) | % { '{0:x2}' -f (Get-Random -Max 256) })`.
- `CS_BACKEND_IMAGE=ghcr.io/yowis1907/codesentinel-backend:1.0.0-rc.1@sha256:d957e9227ba63e4a81c834386670996adb133a548c097399d2cc4139a8b16d9a`
- `CS_WEB_IMAGE=ghcr.io/yowis1907/codesentinel-web:1.0.0-rc.1@sha256:32b74675bf6db7160e14c94b251d3ebba18eec94d59efbd07d344166979ec7f0`
- `CS_TRUSTED_PROXY_CIDRS=172.16.0.0/12`
- no GitHub token and no Anthropic key.

**3. Port override.** Port 8080 belongs to the dev stack. Write
`$env:TEMP\cs-rc1-port.yml` with this content:

```yaml
services:
  web:
    ports: !override ["127.0.0.1:18090:8080"]
```

**4. Start the stack** with project name `csrc1`:

```powershell
$C = "docker compose -p csrc1 --env-file $env:TEMP\cs-rc1.env -f docker-compose.yml -f docker-compose.prod.yml -f $env:TEMP\cs-rc1-port.yml"
Invoke-Expression "$C pull"
Invoke-Expression "$C up -d --wait --wait-timeout 300 api web"
Invoke-Expression "$C up -d --no-deps worker analyzer beat"
Invoke-Expression "$C ps --all"
```

**5. Check and record each item (expected result in brackets):**
- the images in `ps` are the two digests above, and no service was built
  [no `build`];
- `migrate` exited [0];
- `GET http://127.0.0.1:18090/api/v1/health` returns version [`1.0.0`];
- `/api/v1/health/ready` [`ready`]; `/api/docs` [404];
- the response headers include HSTS and the strict CSP;
- `docker port` for postgres, valkey and api [nothing published];
- the analyzer isolation check passes. Get the Postgres IP with
  `docker inspect`, then run
  `docker compose ... exec -T analyzer python - <ip> < deploy/check-analyzer.py`
  [all four lines pass].

**6. Run one real scan through the UI.** Session cookies are `Secure`, so
use a real browser (Playwright or the user's browser) at
`http://127.0.0.1:18090`; curl drops Secure cookies over http.
1. Register a test account at `rc1-check@example.dev` with a generated
   password. Keep the password out of files and logs.
2. Scan `https://github.com/fportantier/vulpy` without the AI review.
3. Wait for it to finish [`completed`; the dev stack got 126 findings, 5
   high / 39 medium / 82 low at commit 5249cc8; small differences are fine
   if upstream changed].
4. Open the overview, a finding drawer, Dependencies and Coverage [all five
   analyzers ran].
5. Download the JSON, SARIF and SBOM reports [each one downloads].
6. Take one dark screenshot of the scan page. Keep it outside the repo
   unless it shows nothing personal.

**7. Logs.** Run `docker compose ... logs --no-color` and search the
output for the test password, `ghp_`, `sk-ant-`, `AKIA` and
`BEGIN.*PRIVATE` [no matches]. Do not commit the logs.

**8. Tear down:** `docker compose ... down -v`. Then delete both temp files.

**9. Report.**
- Replace this section with a short "rc.1 validation" result: each check
  with pass or fail, the scan numbers and anything unexpected.
- Set **Last update** (GPT).
- Commit only `PROGRESS.md` on `docs/rc1-validation`. Do not merge or push.
- Tell the user it is ready for Claude's review.

