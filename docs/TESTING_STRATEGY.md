# Testing Strategy

## Principles

- Test behavior and security boundaries, not implementation details.
- Integration tests use a **real PostgreSQL** (Testcontainers), never mocks of
  the database.
- Every security control has a negative test: the attack must fail.
- Test counts and coverage are reported from actual runs only.

## Backend layout

| Directory | What | External needs |
|-----------|------|----------------|
| `backend/tests/unit/` | Pure functions, schemas, app wiring without DB | None |
| `backend/tests/analyzers/` | Adapters against the **real** Bandit, Ruff and Gitleaks | Scanner binaries |
| `backend/tests/integration/` | API + database, migrations, full scan pipeline with real tools | Docker + scanner binaries |
| `frontend/src/test/` | Components, routing, auth guard and API client against mocked HTTP (MSW, unhandled requests fail the test), axe accessibility checks | Node 26 |
| CI `compose-smoke` | Whole stack behind nginx: deep-link refresh, API health and JSON errors through the proxy, CSP header | Docker |

## Isolation

One PostgreSQL container per test session. Each test runs inside an outer
transaction that is rolled back afterwards; application `commit()` calls
release a SAVEPOINT instead (`join_transaction_mode="create_savepoint"`). Tests
therefore see real constraints and real SQL but leave no data behind.

The migration round-trip test uses a separate scratch database.

## Running

```powershell
cd backend
uv run pytest                 # all tests (Docker required for integration)
uv run pytest tests/unit      # no Docker
```

To reuse existing servers instead of starting containers, set
`CS_TEST_DATABASE_URL` and/or `CS_TEST_REDIS_URL`.

Bandit and Ruff come from the `scanners` dependency group (installed by
`uv sync`). Gitleaks is a separate binary: put it on `PATH` or point
`CS_SCANNER_BIN_DIR` at its directory. CI downloads the pinned release and
verifies its SHA-256 before use.

Vulnerable sample repositories (`tests/analyzers/fixtures.py`) are written to a
temp directory at test time and are never imported or executed. Fake secrets
are assembled from pieces so this repository's own secret scanning stays clean.

## Test doubles

Only the network to GitHub is faked: `tests/fakes.py` serves metadata, commits,
redirects and tarballs through `httpx.MockTransport`, so the real
`GitHubClient` code (redirect allowlist, size caps, header handling) runs in
tests. Malicious archives are generated in tests with `tarfile`. The job queue
is replaced by a recording dispatcher; the worker pipeline is tested by calling
it directly against the real database.

## Security tests implemented

### Phase 1

| Test | Threat |
|------|--------|
| Wrong password and unknown email return identical 401 bodies | T-WEB-8 |
| Session cookie is HttpOnly, Secure, SameSite=Lax | T-WEB-3 |
| Only token hashes stored in the database | T-WEB-3 |
| Forged, expired and idle sessions rejected; expired rows deleted | T-WEB-3 |
| Logout without, with wrong, or with another session's CSRF token → 403 | T-WEB-4 |
| Unknown request fields rejected | T-WEB-5 |
| Log formatter redacts sensitive keys | T-SEC-2 |
| Security headers present; docs disabled in production | T-WEB-6 |
| Models and migrations do not drift | — |

### Phase 2

| Test | Threat |
|------|--------|
| 24 malformed or hostile URLs rejected (SSRF targets, lookalike hosts, credentials, ports, traversal, encoded slashes) without contacting GitHub | T-ING-1 |
| Redirects to other hosts, `http`, credentials, non-443 ports, `file:` and empty locations rejected; redirect loops bounded | T-ING-1 |
| GitHub token sent to `api.github.com` only, never to `codeload` | T-SEC-2 |
| Path traversal in archive rejected; nothing written outside the workspace | T-ING-2 |
| Absolute paths land inside the workspace | T-ING-2 |
| Symlinks, hardlinks, device files and FIFOs skipped | T-ING-3 |
| Highly compressible archive rejected from header sizes before writing | T-ING-4 |
| File-count cap, download cap (declared and streamed), corrupt archive | T-ING-4 |
| Private, missing and oversized repositories rejected | FR-SCAN-4 |
| Other users' scans return 404 and never appear in listings | T-WEB-1 |
| Duplicate active scan → 409 (partial unique index); active-scan cap → 429 | T-WEB-7 |
| Broker failure marks the job failed instead of leaving it queued | NFR-REL-1 |
| Worker: malicious archive fails safely; workspace always deleted; finished jobs not re-run; transient errors retried, then failed | T-ING-*, NFR-REL-1 |
| Reaper fails stuck and stale jobs and leaves healthy ones | NFR-REL-1 |
| Login (per IP, per account, case-insensitive), registration limits; `Retry-After`; fails closed when store is down; no emails in keys | T-WEB-2, T-WEB-7 |
| Empty `CS_GITHUB_TOKEN` treated as no token (regression found by smoke test) | — |

### Phase 3

| Test | Threat |
|------|--------|
| Bandit still reports `B602`/`B324`/`B301` despite `# nosec`, `.bandit` and `[tool.bandit]` in the scanned repo (this test found a real bypass) | T-ING-9 |
| Ruff ignores the repo's `ruff.toml`, `[tool.ruff]` and `# noqa` | T-ING-9 |
| Gitleaks finds a token despite the repo's `.gitleaks.toml` allowlist and `.gitleaksignore` | T-ING-9 |
| The raw secret never appears in analyzer output or any API response (list, detail, scan, scan list) | T-SEC-1 |
| Tools never receive `CS_*` variables or other credentials from the environment | T-ING-10 |
| Arguments are not shell-interpreted; stdin is closed; timeouts kill the tool; oversized output refused | T-ING-5, T-ING-7, T-ING-11 |
| Paths escaping the repository are dropped; CWE and line values validated | T-ING-8 |
| Redaction of token formats, key=value and dict-style secrets, URL credentials; ordinary code unchanged | T-SEC-1 |
| Fingerprints ignore line moves and whitespace; change with tool, rule, file or code | FR-FND-2 |
| Duplicates merged before the per-analyzer cap (regression from a real scan) | T-ING-11 |
| Failed analyzer → scan `partial`, other results kept; tracked-issue status survives a re-scan | NFR-REL-1, FR-FND-4 |
| Findings filters, severity ordering, LIKE-wildcard escaping, invalid filters → 422 | T-WEB-5 |
| Other users get 404 for findings; a finding must belong to the given scan | T-WEB-1 |

### Phase 4

| Test | Threat |
|------|--------|
| OSV-Scanner still reports a vulnerability the repo's `osv-scanner.toml` ignores, and finds lockfiles the repo `.gitignore`s | T-ING-12 |
| Syft ignores a repo `.syft.yaml` that excludes everything; the SBOM contains no workspace path | T-ING-12 |
| Packages without advisories are in the inventory (regression: `--all-packages`) | FR-AN-4 |
| Advisory groups → one finding each; CVSS → severity; missing CVSS → `medium` labelled `default`; fixed-version selection; GIT ranges ignored | FR-AN-4 |
| Unpinned requirement → `low` confidence with a note | T-ING-15 |
| Manifests: pinned/unpinned, options/URLs skipped, PEP 621, groups, Poetry, Pipfile, malformed files; lockfile direct/transitive/unknown | FR-AN-5 |
| License categories for SPDX ids and `OR`/`AND`/`WITH` expressions; only copyleft/unknown become findings | FR-AN-7 |
| SBOM license enrichment matches `5.3` with `5.3.0` (regression), never overwrites Syft licenses, does not mutate input; canonical hash | FR-AN-6 |
| Dependencies/SBOM persisted in the scan transaction; shared advisories stored once | — |
| Dependencies and SBOM endpoints: filters, 404 for other users, download headers, no secret in SBOM | T-WEB-1, T-SEC-1 |

Tests marked `network` contact OSV and deps.dev; run without them with
`uv run pytest -m "not network"`.

### Phase 5

| Test | Threat / requirement |
|------|----------------------|
| Score formula matches the documented curve; bounded and monotonic; clean scan = 0 | FR-RISK-1 |
| AI suggestions, license findings and false positive / accepted risk / resolved issues never change the score | ADR-0007, FR-RISK-1 |
| Floors: critical (production, runtime only) and secret (production only) | ADR-0013 |
| One penalty per package; scope factors; test-code discount and cap | ADR-0013 |
| Assessment never reports "no issues" when analysis was incomplete or partial | FR-RISK-2 |
| A false positive marked after one scan lowers the next scan's score | FR-FND-4 |
| Dependency scope from requirement file names, PEP 621 / PEP 735, transitive-of-dev-only projects | ADR-0013 |
| Secrets, dependency and license findings are never sent to the AI; excerpts and replies are redacted | T-SEC-3 |
| Data block delimited by a per-request random id; injected closing tags neutralized | T-AI-6 |
| Invalid JSON, schema violations, unknown fields, over-long text, refusals and truncation discard the reply | T-AI-3 |
| Reviews referencing unknown findings and observations outside the sent excerpts are dropped | T-AI-1 |
| AI observations stored as `source = "ai"`, low confidence, never scored; AI errors never fail a scan | ADR-0007 |
| AI opt-in rejected when no provider is configured; separate AI rate limit; AI review endpoint owner-only | T-AI-4, T-AI-5, T-WEB-1 |

The AI tests use a fake client. A model's behaviour under prompt injection
cannot be unit tested; the tests verify the controls that bound any reply.

### Phase 6

| Test | Threat / requirement |
|------|----------------------|
| CSRF cookie echoed only on unsafe requests; API error codes and `Retry-After` surfaced | T-WEB-4 |
| Post-login redirect accepts only same-site paths (`//evil`, `https://evil`, `/\evil` rejected) | T-WEB-10 |
| Signed-out visitors are sent to login and back; wrong password is not treated as expiry; a 401 mid-session leads to login with a notice (this test found a bug: the guard did not re-check the session) | ADR-0015 |
| Client-side validation blocks bad input before any request | — |
| A double click starts exactly one scan | — |
| Progress shown while running; polling stops when the scan finishes; failures explained; `analysis_incomplete` never shown as clean | FR-SCAN-3, FR-RISK-2 |
| Findings severity filter reaches the API; finding sheet opens/closes; only `https:` reference links rendered; AI findings labelled | T-WEB-6, ADR-0007 |
| Arrow-key tab navigation; axe finds no violations (contrast checked in a browser) | NFR-A11Y-1 |
| JSON report: complete, sorted, deterministic, contains no secret, owner-only, 409 while unfinished | FR-REP-1, T-SEC-4, T-WEB-1 |

## Manual end-to-end check (Phase 6)

In a real browser against `docker compose up` (nginx on :8080): sign-in
redirect with `next`, scan start, live progress, results with risk verdict,
finding sheet as a true modal (`:modal`), focus moved inside, Escape closes it
and focus returns to the opening button; refresh on
`/scans/<id>?tab=dependencies` restores the page and tab; JSON report download
`200 application/json` with 135 findings; no CSP errors in the console. Through
the proxy, `/api/v1/does-not-exist` returns JSON 404, an unauthenticated
`/api/v1/scans` returns JSON 401, and a forged `X-Forwarded-For` header was
replaced by the real peer address. Found and fixed: progress bars used the
browser's default green.

## Manual end-to-end check (Phase 5)

Real pipeline after rebuild: `pallets/itsdangerous` scored 21.67 (all 69
dependencies classified `development`, matching the offline calibration);
`octocat/Hello-World` scored 0 with assessment `no_issues_in_analyzed_files`.
A scan request with `ai_review: true` returned 422 because no API key was
configured. The AI path was not exercised against the live API.

## Manual end-to-end check (Phase 4)

`docker compose up`, scan of `pallets/itsdangerous`: all five analyzers `ok`.
The first run listed only 11 dependencies (all vulnerable) while the SBOM had
90 components: OSV-Scanner's JSON omits packages without advisories unless
`--all-packages` is passed. After the fix: 69 dependencies (15 direct, 54
transitive from `uv.lock`), 11 vulnerable, SBOM download 200 with no workspace
path.

## Manual end-to-end check (Phase 3)

With `docker compose up` (tools inside the worker image), scans of
`pallets/itsdangerous` and `PyCQA/bandit` completed with all three analyzers
`ok`. The `PyCQA/bandit` scan exposed the cap-before-merge problem (one file
with 1,835 identical lines filled Ruff's cap); after the fix it reported 314
distinct Ruff findings with none dropped. Its three secret findings showed only
redacted evidence.

## Manual end-to-end check (Phase 2)

With `docker compose up`, a scan of `https://github.com/octocat/Hello-World`
and `https://github.com/pallets/itsdangerous` completed through API, Valkey,
worker and PostgreSQL; the worker workspace was empty afterwards.

## Planned

- End-to-end: Playwright user journeys and secret-leak checks.

## Offline Compose browser tests

Use a clean test environment with throwaway database values. From the repo
root, install locked frontend dependencies and Chromium, then start the
fixture stack. Stop any other stack using port 8080 or set `E2E_PORT` and
`E2E_BASE_URL` to matching local values.

```powershell
npm --prefix frontend ci --ignore-scripts
cd frontend
npx playwright install chromium
cd ..
docker compose -f docker-compose.yml -f docker-compose.e2e.yml up -d --build --wait api web
docker compose -f docker-compose.yml -f docker-compose.e2e.yml up -d --no-build --no-deps worker
npm --prefix frontend run test:e2e
```

The override mounts a separate test-only entry point. It gives the real
GitHub client deterministic in-memory HTTP responses and replaces the OSV
CLI result, avoiding any TLS or DNS override in production. The API, worker,
database and broker share an internal network. Only nginx joins the host
bridge, and Playwright intercepts requests outside its local origin.
Gitleaks, Bandit, Ruff and Syft still run on the synthetic archive.

Browser tests cover auth, progress, ownership, review history, downloads,
session expiry and keyboard dismissal. axe includes WCAG colour contrast.
The synthetic token is checked in the DOM, API responses, downloads and
API/worker logs. The E2E workflow installs its tooling before the run and
retains traces and screenshots on failure.

## Manual load test

Run k6 against the same fixture stack and concurrently sample PostgreSQL API
connections. See [the run command and baseline](PERFORMANCE.md). CI does
not run load tests.
