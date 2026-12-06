# Progress

Shared handoff notes for the agents working on this repository (Claude Code
and Codex/GPT). Read this first; update it when a task is finished or a
decision is made. Keep it short. Details live in `docs/` and `CHANGELOG.md`.

**Last update:** 2026-12-06, Codex.

**Current decision:** Codex owns project architecture, implementation and review.
Claude Code no longer participates. The project will stop using Anthropic's
Claude API. Task C is canceled. Existing uncommitted work in
`test/live-ai-review` is retained for reference and must not be merged.
New scans run without AI review. Historical reviews remain readable in the
console and JSON exports. See ADR-0021.

Codex self-review: checked the full diff, confirmed removal of the provider
from runtime code, the dependency lock and Compose, and verified owner-only
historical review access and JSON export. Local checks passed: Ruff, mypy,
367 offline backend tests, frontend lint, 45 frontend tests, production build,
six offline Playwright tests, and production Compose health, readiness and HSTS.
The 17 network-marked backend tests were excluded. npm audit reported one
low-severity advisory in the existing minimatch dependency.

## Project summary

CodeSentinel scans public GitHub repositories (Python first) for security
issues, secrets, vulnerable dependencies and quality problems. It produces a
0–100 risk score, an SBOM and JSON reports.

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
  - GitHub secret scanning, push protection and Dependabot are enabled
    (2026-11-28, user's OK).
  - The fix that made CI pass: `docker-compose.prod.yml` repeats
    `build: !reset null` per service. Older Compose ignores `!reset` that
    comes through a merge key.
  - Not yet done: a live SARIF upload from a scanned repository
    ([GitHub code scanning](docs/GITHUB_CODE_SCANNING.md)).
- `v1.0.0-rc.1` and `v1.0.0` were tagged with the user's OK; `release.yml`
  ran and cosign verification passed. Every new tag needs the user's OK.
- All roadmap phases (0–9) are done. Ask the user before any new phase or
  bigger feature.
- `v1.0.0` is released and signed. Tasks A and B (per-job analyzer
  containers, OSV in the sandbox, admin approval) are merged. Task C was
  canceled in favor of retiring AI review generation (ADR-0021).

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

2026-12-06, Claude: **handoff. GPT now works alone.** The user's Claude
plan ends, so from now on GPT owns architecture, security, review and
merges (see `AGENTS.md` → Roles and Self-review).
- Branch: `main`, pushed to origin with Task A, its follow-ups and Task B.
  No uncommitted changes and nothing half-done.
- Exact next step: **Task C** (below). Its precondition still holds: the
  user must put `CS_ANTHROPIC_API_KEY` in `.env` themselves, and the live
  calls cost money, so confirm with the user before running them. Since
  Claude no longer reviews, GPT self-reviews Task C with the `AGENTS.md`
  checklist, merges it into `main` with `--no-ff`, and pushes only with the
  user's OK.
- Open nits: give the frontend polling and progress `findBy*` calls explicit
  timeouts (they time out under heavy CPU load). Old worktrees
  `CodeSentinel-ui`, `-wiring`, `-rc1`, `-isolation` and `.tools/task-admin`
  can be removed with `git worktree remove` once nothing in them is needed.
- Claude's view of GPT's work so far: strong on clear specs; review kept
  finding small polish issues (UX intent, defaults, limits). Without a second
  reviewer, take the self-review seriously.

2026-12-01, Claude: **Task A follow-ups and Task B reviewed and merged into
`main`** (merge of `feat/admin-approval`; not pushed yet).
- The Task A follow-ups are correct:
  - launcher `MemorySwap` equals `Memory`;
  - snapshot sha256 is checked on use;
  - the production launcher refuses to start without an explicit socket
    GID.
- Task B:
  - login checks the password before revealing pending or rejected;
  - admin endpoints need the admin role, CSRF and a rate limit;
  - a decision locks the row, and a second decision gives 409;
  - the email holds only a link, never the requester's address;
  - the migration marks old users approved, with CHECK constraints and a
    single alembic head.
- Claude's checks: ruff, mypy and 404 backend tests; frontend lint, tsc,
  build, audit and 45 tests. Under heavy CPU load (backend tests running at
  the same time) up to 8 frontend tests timed out. On an idle machine they
  passed twice in a row. Nit for later: give the polling and progress
  `findBy*` calls explicit timeouts.
- Local dev stack note: after a rebuild, existing users stay approved but
  there is NO admin. Create one with
  `docker compose run --rm api python -m app.cli promote-admin --email <email>`.
- **Next: Task C** (live AI review). It needs the user's own
  `CS_ANTHROPIC_API_KEY` in `.env` first.

2026-12-01, GPT: Task B implemented on `feat/admin-approval` in
`.tools/task-admin`. The first commit, `79804f5`, contains Claude's three
Task A follow-ups: cap analyzer swap, verify OSV archive digests on the
worker, and require an explicit production Docker socket GID.

- ADR-0020 adds pending registration, administrator review and audit events,
  notifications, optional STARTTLS email, the admin CLI, and pending cleanup.
  Existing users retain access. Promotion requires an active approved
  account and revokes its sessions.
- Verified Ruff, format, mypy, 404 backend tests, frontend lint, types,
  build and 45 tests, all six Playwright scenarios across two runs, and
  production Compose smoke by local digest. SMTP delivery was mocked.
  Updated only the transitive `cross-spawn` lock entry for the npm advisory.
- Next: Claude reviews and merges Task B. Wait for review before Task C.

2026-11-30, GPT: Task A is complete on `feat/per-job-isolation` in
`CodeSentinel-isolation`.

- ADR-0018: the launcher uses HTTPX over the Docker Unix socket and runs one
  networkless container per job, with per-job workspaces and results.
- ADR-0019: offline OSV 2.7.1 uses daily PyPI and npm snapshots. The worker
  validates schema v2, reads trusted advisory and freshness data, and sends
  only validated coordinates to deps.dev. Coverage shows the snapshot date.
- Local checks passed: Ruff lint and format, mypy, 397 pytest tests, frontend
  lint/types/build and 39 tests, npm audit (0 vulnerabilities), actionlint and
  all 5 Playwright tests. Docker Desktop Engine 29.9.2 passed the isolation
  and Valkey ACL checks, Beat publication and production Compose smoke by
  local digest. The real updater downloaded both ecosystems, and offline
  scanning detected the known idna advisory. Temporary stacks were removed.
  A Windows timeout fixture hit a file lock on an earlier run and passed on
  retry. Rootless Docker was documented and has not been exercised locally.
- Next: Claude reviews this branch. Start Task B only after A is approved
  and merged into `main`.

2026-11-30, Claude: **Task A reviewed and merged into `main`.**
- Claude reran ruff, format, mypy and 397 backend tests, plus frontend
  lint, tsc, 39 tests and the build. All green.
- The launcher spec, UUID parsing, Valkey ACLs, subpath mounts and the
  schema-v2 validation match the specs. Sandbox advisory ids must match the
  package name. Pushed at `5522d7d`; GitHub CI (including Docker isolation),
  E2E and CodeQL all passed.
- Small follow-ups for GPT, to do at the start of Task B as a separate first
  commit:
  1. Launcher `HostConfig.MemorySwap` = `Memory`, so no extra swap.
  2. The worker should verify each `all.zip` against the `sha256` in
     `metadata.json` before use (defense in depth; only the updater can
     write `osvdb`). On a mismatch the snapshot counts as missing.
  3. The default `CS_DOCKER_SOCKET_GID=0` puts the launcher in the root
     group. Make production require an explicit GID: the launcher refuses to
     start in production when the variable is unset, and DEPLOYMENT shows
     how to find the GID.
- **Task B can start now.**

### Task A design clarification

**Claude's decision (2026-11-30): extend the existing envelope.** There is
no second handoff, so there is one validator and one trust boundary. This
amends A1.2 ("format unchanged") for A2 only. A1 itself still keeps the
current format.
1. Add `schema_version: Literal[2]` to `ResultFile`.
   - The worker rejects any other version: OSV becomes failed and coverage
     partial.
   - The launcher and the per-job container share one image digest, so a
     mismatch can only come from an upgrade mid-scan. Fail closed in that
     case.
2. Add `"osv-scanner"` to `ToolName` and `OFFLINE_TOOLS`. Its
   `ResultPayload` follows the same rules as the other tools:
   - findings with `tool: "osv-scanner"`, normalized by the same
     `normalize()` path; extend the tool/category map;
   - a new optional `artifacts.dependencies` field, accepted ONLY when
     `tool == "osv-scanner"`. It is a list of at most 10 000 strict records
     with `extra="forbid"`:
     - `ecosystem`: a Literal of the ecosystems we support;
     - `name`: at most 200 chars, a per-ecosystem charset regex;
     - `version`: at most 100 chars, charset regex, or null;
     - `manifest_path`: through `normalize_path`, rejected if it escapes;
     - `is_direct`: bool or null;
     - `scope`: Literal runtime/development/unknown;
     - `is_pinned`: bool;
     - `vulnerability_ids`: at most 200 per package, each matching
       `^[A-Za-z0-9.:_-]{1,100}$`.
     Reject the whole OSV payload on any violation, as for SBOMs today.
   - The sandbox must NOT send licenses. The worker fetches them from
     deps.dev (A2.3).
3. The database date does NOT come from the sandbox, because a compromised
   analyzer could fake freshness.
   - The trusted updater writes `osvdb/metadata.json`: `built_at`,
     ecosystems and a sha256 of the DB files.
   - The worker mounts `osvdb` read-only and reads that file itself to
     decide fresh or stale (A2.4).
   - The per-job container may echo the date it saw, for the logs only;
     the worker ignores it.
4. Advisory details (summary, severity, aliases, fixed versions) stay as
   today: the worker reads them from the trusted offline DB by id. Use the
   OSV JSON in `osvdb`, not text from the sandbox. Sandbox text such as
   titles is redacted and length-capped like other findings.
5. Tests:
   - every new field's limits and charsets;
   - `dependencies` is rejected for other tools;
   - wrong `schema_version`;
   - a faked date from the sandbox is ignored;
   - oversized lists are rejected;
   - the worker's advisory lookup uses only ids.
6. Document the schema change in ADR-0019 ("Result handoff") and update
   ADR-0017's result-format paragraph.

GPT: continue Task A with this decision.

### Previous update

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

Next: the user approved Tasks A, B and C on 2026-11-30. See "Next for
GPT" below. Also:
- Clean up old worktrees once nobody uses them: `CodeSentinel-ui`,
  `CodeSentinel-wiring`, `CodeSentinel-rc1`.

## Next for GPT: approved work after v1.0.0 (Claude's specs)

> **Since 2026-12-06 Claude no longer reviews.** Where the rules below say
> "Claude reviews/merges" or "wait for Claude", GPT self-reviews with the
> `AGENTS.md` checklist and merges itself. Pushes still need the user's OK.

The user approved these on 2026-11-30. GPT implements them and Claude
reviews. Do them in order: **A, then B, then C**. Report after each one
and wait for Claude's review before starting the next. Claude made every
design decision below. If a decision is technically impossible, stop and
write the reason here; do not switch to another design.

Rules for all three tasks:
- Work in a separate worktree. Never merge, push or tag; `main` is
  protected and Claude merges.
- Follow `AGENTS.md`: tests for failure and security cases, plus docs, the
  changelog and an ADR.
- When done, run every check:
  - backend: ruff, ruff format --check, mypy, pytest;
  - frontend: lint, tsc, test, build, npm audit;
  - E2E and the prod-compose smoke.
  Then update this file (**Last update**: GPT), commit on the branch and
  tell the user "Claude can review".

### Task A: one analyzer container per scan (ADR-0018) and OSV in the sandbox (ADR-0019)

**Status:** Reviewed and merged into main by Claude.

Worktree: `git worktree add ..\CodeSentinel-isolation -b feat/per-job-isolation main`.
Read ADR-0017, THREAT_MODEL and LIMITATIONS first.

**Problem.** The long-lived ADR-0017 analyzer runs every job in one
container. A compromised scanner could tamper with later jobs' results.

**A1. ADR-0018 (Accepted, Claude): per-job containers through a launcher**
1. New `launcher` service on the backend image (for example
   `python -m app.workers.launcher`):
   - It is the ONLY service with Docker API access
     (`/var/run/docker.sock`).
   - It never reads, extracts or parses repository content.
   - Valkey user `launcher`: only `brpop ~launch` and `lpush ~finalize`.
     Validate messages like FinalizeTransport: a single UUID only, rebuild
     the message, size limit. Only the worker may `lpush ~launch`.
   - The container spec is FIXED in code. No external value can choose the
     image, command, mounts or network. The spec:
     - image: the launcher's own image digest (from env; a digest is
       required in production);
     - command: the fixed analyzer entry point with the job UUID as its
       only argument;
     - non-root user, read-only rootfs, tmpfs `/tmp`, cap_drop ALL,
       no-new-privileges;
     - CPU, memory and pids limits as in ADR-0017;
     - `network_mode: none`: no internet, no Valkey, no DB;
     - mounts: only the `<job_id>` subpath of the workspaces volume
       (read-only) and only the `<job_id>` subpath of the results volume
       (writable), using Docker volume subpath
       (`VolumeOptions.Subpath`, Engine 26+);
     - minimal env and no credentials;
     - label `codesentinel.job=<uuid>`;
     - no auto-remove: the launcher waits, records the exit code and
       duration, then removes the container. On timeout it kills and
       removes it. At startup it removes orphaned labelled containers.
   - After the run it pushes the UUID to `finalize`. The worker's finalize
     validation and state guard stay unchanged.
2. Remove the long-lived `analyzer` service. Move the analyzer code to the
   new entry point. The result file format and worker-side validation stay
   the same.
3. `CS_ANALYZER_MODE=local` stays for dev and tests. Isolated mode uses the
   launcher, and production still requires isolated mode.
4. Docker client: either the pinned Python Docker SDK (`docker`) or the
   Engine API over the unix socket with httpx. Explain the choice in the ADR.
5. Write the residual risk in the ADR: a compromised launcher means host
   root. Mitigations:
   - its only input is a validated UUID;
   - it has no internet;
   - it runs read-only;
   - DEPLOYMENT recommends rootless Docker. Add that section.
   Mark ADR-0017 "Superseded in part by ADR-0018".

**A2. ADR-0019 (Accepted, Claude): OSV-Scanner in the sandbox**
1. New trusted, networked `osv-db` updater: a beat task or its own service.
   It never sees repository content. Once a day it downloads the OSV
   offline database (at least PyPI; npm if feasible) into an `osvdb`
   volume. Download to a temp dir, then rename atomically.
2. The per-job container mounts `osvdb` read-only and runs OSV-Scanner
   offline. VERIFY the flags with `--help` of the pinned 2.7.1 binary; do
   not guess them.
3. Licenses: the sandbox cannot reach deps.dev. The worker queries deps.dev
   using only (ecosystem, name, version) from the analyzer's package list.
   It never opens repository files.
   - Validate names and versions strictly (length and charset).
   - Add a timeout, a response-size limit and a cache.
   - If deps.dev is unreachable, the license is "unknown" and coverage is
     marked partial.
4. A missing or stale database (older than 3 days) means OSV reports
   skipped/failed. Coverage shows the database date, and the risk model's
   "analysis incomplete" logic applies. Never report "clean" on stale data.
5. Remove the networked OSV run from the worker.

**Tests (A)**
- Launcher:
  - rejects every non-UUID message;
  - no field of the container spec can be changed from outside (snapshot
    test the spec);
  - kills and removes on timeout;
  - cleans up orphans;
  - its ACL denies everything except launch and finalize.
- Real Docker integration (must run in CI): a per-job container
  - cannot see another job's workspace or results;
  - cannot reach the internet, Valkey or Postgres;
  - cannot write its workspace.
  Update `deploy/check-analyzer.py` to match.
- OSV:
  - the offline DB finds a known vulnerable package;
  - a missing or stale DB makes coverage partial;
  - when deps.dev is down, licenses are "unknown";
  - deps.dev requests carry only package coordinates.
- E2E stays green; adapt the launcher for the e2e compose file if needed.
- Update the CI smoke and isolation checks for the new service list. Every
  service stays non-root, read-only and cap_drop ALL. Document the group or
  permission needed for socket access.

**Docs (A):**
- ADR-0018 and ADR-0019;
- ARCHITECTURE;
- THREAT_MODEL (new threats: launcher, socket, osv-db poisoning);
- LIMITATIONS (update the cross-job and OSV items);
- DEPLOYMENT (rootless Docker, the `osvdb` volume, the egress list);
- CHANGELOG `[Unreleased]`.

### Task B: admin role and registration approval (ADR-0020)

**Status:** Implemented. Awaiting Claude's review.
Worktree: `.tools/task-admin`, branch `feat/admin-approval`.

**What the user asked for.** New sign-ups start as pending. Admins get a
notification. When an admin approves, the account opens.

1. **Data:**
   - `users.role` ('user' | 'admin', default 'user') and
     `users.approval_status` ('pending' | 'approved' | 'rejected'), each
     with a CHECK constraint.
   - The migration marks existing users 'approved' and makes nobody an
     admin automatically.
   - New table `notifications`: id, recipient_user_id, kind,
     subject_user_id, created_at, read_at.
   - New append-only table `account_review_events`: user_id,
     actor_admin_id, action (approve/reject), reason, created_at.
   - Review the autogenerated migration (CHECK constraints are not
     autogenerated) and update DATABASE_DESIGN.
2. **Register:**
   - `POST /auth/register` creates a 'pending' user, opens NO session and
     returns `202 {"status": "pending_approval"}`.
   - In the same transaction it adds a notification for every active admin.
   - If SMTP is configured (`CS_SMTP_HOST/PORT/USER/PASSWORD/FROM`, STARTTLS
     required), a Celery task emails the admins. A failed email never
     blocks registration.
   - The email only says that there is a new access request, with a link
     built from `CS_PUBLIC_BASE_URL`. The requester's address appears only
     in the app, never in the email.
   - The SMTP password is a SecretStr and is never logged.
3. **Login:**
   - A pending or rejected user with the correct password gets 403
     `account_pending` / `account_rejected`, and no session.
   - A wrong password always gives the same generic 401.
   - Existing rate limits still apply.
4. **Admin API** (admins only; 403 for non-admins, 401 when signed out):
   - `GET /admin/registrations?status=pending|approved|rejected`, paginated;
   - `POST /admin/registrations/{id}/approve`;
   - `POST /admin/registrations/{id}/reject` with a required reason of at
     most 500 chars.
   Rules:
   - CSRF is required, plus a new rate limit `admin-review`;
   - lock the row (FOR UPDATE) and make it idempotent;
   - 409 if the request was already decided;
   - an admin cannot reject themselves;
   - write every decision to `account_review_events`;
   - mark the related notifications read for all admins.
   Notifications API:
   - `GET /notifications`: own notifications, paginated;
   - `POST /notifications/{id}/read`;
   - another user's notification gives 404.
5. **First admin:**
   - CLI `python -m app.cli create-admin --email ...`. It reads the password
     from stdin, or generates a strong one and prints it ONCE.
   - CLI `promote-admin --email ...`.
   - Document `docker compose run --rm api ...` in DEPLOYMENT.
   - With no admin, sign-ups stay pending, and the API logs one warning at
     startup.
6. **Cleanup:** beat deletes pending sign-ups older than 30 days
   (configurable).
7. **Frontend** (API calls in `src/api`, MSW tests for every screen):
   - after sign-up, an "awaiting admin approval" screen; pending and
     rejected messages at sign-in;
   - a top-bar bell: unread count badge announced via aria-live, polled
     every 30 s, with a dropdown list;
   - for admins, an "Access requests" page in the rail:
     - pending, approved and rejected tabs;
     - an approve confirmation dialog;
     - a required reason for reject;
     - success and error toasts;
     - motion that follows the existing system and respects reduced motion;
   - non-admins never see that page in the nav, and a direct URL shows a
     403 screen.

**Tests (B):**
- pending and rejected users cannot sign in or get a session;
- a wrong password always gives the generic 401;
- non-admins get 403 on admin endpoints;
- requests without CSRF are rejected;
- a second decision gives 409;
- an admin cannot reject themselves;
- another user's notification gives 404;
- the email body holds neither the requester's address nor any secret;
- an SMTP failure does not block registration;
- after the migration, old users are approved;
- the CLI creates and promotes admins;
- E2E: register → the admin sees the bell → approves → the user signs in;
  the reject flow too.

**Docs (B):**
- ADR-0020;
- API_SPECIFICATION;
- THREAT_MODEL (admin account takeover, enumeration through
  notifications);
- LIMITATIONS (replace the "open registration" item);
- DEPLOYMENT (first admin, SMTP);
- CHANGELOG.

### Task C (canceled): AI review against the live Claude API

Branch `test/live-ai-review` in its own worktree. Read ADR-0007, ADR-0014
and `backend/app/ai/` first.

**Precondition.** The user puts `CS_ANTHROPIC_API_KEY` into the local
`.env` THEMSELVES. Never ask for the key, print it, log it, write it to
any file or commit, or pass it as a command-line argument. If it is
missing, stop and ask the user to add it.

1. Check the code against the current Anthropic Python SDK and API docs:
   - model id `claude-opus-5-5`;
   - thinking: newer models use `thinking: {type: "adaptive"}`, and
     `budget_tokens` returns 400;
   - effort and structured output;
   - streaming for long requests;
   - error types.
   Fix any stale usage, with tests.
2. Add a live test marked `@pytest.mark.live_ai`. It is skipped without a
   key and never runs in CI. Fixture: one Bandit finding and one fake
   secret finding. Assert:
   - the request body contains no secret finding and no secret value, only
     short redacted excerpts. Capture the body in memory; never write it to
     disk;
   - the response parses against the schema;
   - the output is labelled unverified and not scored;
   - timeout and max-token limits apply;
   - token usage is logged, but content is not.
3. Run one end-to-end check on the local stack: a vulpy scan with "Add an
   AI review" on. Check that the AI panel is shown, is separate from the
   findings and is labelled unverified. Check that the container logs hold
   neither the key nor code content.
4. Cost: one live test and one E2E scan; do not repeat them. Report the
   total token usage.
5. Record the model, latency, tokens and issues here. Update the
   LIMITATIONS item "never tested against the live API". Add a CHANGELOG
   entry.


## Earlier notes (2026-11-28)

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
