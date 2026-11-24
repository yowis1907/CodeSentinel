# API Specification

Base path: `/api/v1`. JSON in and out. Interactive OpenAPI docs are served at
`/api/docs` outside production.

## Conventions

- **Authentication:** session cookie `cs_session` (HttpOnly), set by login.
- **CSRF:** every non-GET request on an authenticated endpoint must send header
  `X-CSRF-Token` with the value of the `cs_csrf` cookie issued at login.
- **Errors:** `{"detail": "<message>"}`. Validation errors (422) use FastAPI's
  standard list format.
- Resources owned by another user respond **404**, never 403.

| Status | Meaning |
|--------|---------|
| 401 | Not authenticated, or session expired |
| 403 | CSRF check failed |
| 404 | Not found (or not yours) |
| 409 | Conflict (duplicate) |
| 422 | Invalid request body |

## Health

### `GET /health`
Liveness. No dependencies checked. `200 {"status": "ok"}`

### `GET /health/ready`
Readiness; checks the database. `200 {"status": "ready"}` or
`503 {"detail": "Database unavailable"}`.

## Authentication

### `POST /auth/register`
```json
{ "email": "alice@example.com", "password": "at least 12 characters" }
```
- `201` → `{ "id": "uuid", "email": "alice@example.com", "created_at": "..." }`
- `409` email already registered (case-insensitive)
- `422` invalid email, password shorter than 12 or longer than 128 characters,
  or unknown fields

### `POST /auth/login`
Same body as register.
- `200` → user object; sets `cs_session` (HttpOnly) and `cs_csrf` cookies,
  both `Secure` (configurable for local http), `SameSite=Lax`.
- `401 {"detail": "Invalid email or password"}` — identical for unknown email,
  wrong password and inactive account.

### `POST /auth/logout`
Requires session and CSRF header. Deletes the session server-side.
- `204`, cookies cleared
- `401` / `403`

### `GET /auth/me`
- `200` → current user
- `401`

## Example (curl)

```bash
curl -c jar -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","password":"correct horse battery"}' \
  http://127.0.0.1:8000/api/v1/auth/login
curl -b jar http://127.0.0.1:8000/api/v1/auth/me
CSRF=$(awk '$6=="cs_csrf"{print $7}' jar)
curl -b jar -X POST -H "X-CSRF-Token: $CSRF" http://127.0.0.1:8000/api/v1/auth/logout
```
