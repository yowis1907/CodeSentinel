# ADR-0004: Authenticate with server-side sessions in HttpOnly cookies

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

The React frontend and FastAPI backend are served from the same site. Users
log in with email and password. Sessions must be revocable (logout, password
change, suspected compromise), and tokens must not be readable by JavaScript.

## Options considered

1. **JWT access + refresh tokens** stored in `localStorage`.
2. **JWT in an HttpOnly cookie.**
3. **Opaque session ID in an HttpOnly cookie**, session stored server-side.

## Decision

Use an opaque, randomly generated session token (256 bits) in an
`HttpOnly; Secure; SameSite=Lax` cookie. The database stores only a SHA-256
hash of the token, with expiry and user ID. State-changing requests require a
CSRF token (double-submit pattern). Passwords are hashed with Argon2id.

## Rationale

- `localStorage` tokens are readable by any XSS payload.
- JWTs are hard to revoke before expiry and add signing-key management, with
  no benefit for a single backend.
- Hashing the stored token means a database leak does not yield usable
  sessions.
- Argon2id is the current OWASP-recommended password hashing algorithm.

## Consequences

- **Positive:** immediate revocation; no token in JavaScript; simple model.
- **Negative:** one database lookup per authenticated request; CSRF protection
  must be implemented explicitly.
- **Follow-up:** login rate limiting and generic error messages (no account
  enumeration). GitHub OAuth may be added later as an additional login method.
