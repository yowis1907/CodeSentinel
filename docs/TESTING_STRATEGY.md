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

To reuse an existing PostgreSQL instead of starting a container, set
`CS_TEST_DATABASE_URL`.

## Security tests implemented (Phase 1)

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

## Planned

- Frontend: Vitest + Testing Library (Phase 6).
- End-to-end: Playwright user journey and secret-leak checks (Phase 8).
- Ingestion: malicious archive fixtures (path traversal, symlinks, bombs) in
  Phase 2.
