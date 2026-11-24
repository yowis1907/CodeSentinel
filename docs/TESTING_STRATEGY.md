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
| `backend/tests/integration/` | API + database, migrations | Docker |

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

## Manual end-to-end check (Phase 2)

With `docker compose up`, a scan of `https://github.com/octocat/Hello-World`
and `https://github.com/pallets/itsdangerous` completed through API, Valkey,
worker and PostgreSQL; the worker workspace was empty afterwards.

## Planned

- Analyzer adapters against fixture repositories with known findings (Phase 3).
- Frontend: Vitest + Testing Library (Phase 6).
- End-to-end: Playwright user journey and secret-leak checks (Phase 8).
