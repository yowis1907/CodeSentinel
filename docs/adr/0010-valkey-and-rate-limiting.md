# ADR-0010: Valkey as broker and fail-closed fixed-window rate limiting

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

ADR-0003 chose a Redis-protocol broker for Celery. Login, registration and scan
creation also need rate limits that work across several API processes
(T-WEB-2, T-WEB-7). Since Redis 7.4 the Redis server is no longer released
under a BSD license.

## Options considered

1. Redis server (current licensing).
2. **Valkey** — Linux Foundation fork of Redis 7.2, BSD-3-Clause, protocol
   compatible.
3. Rate limiting in PostgreSQL.
4. In-process rate limiting.

## Decision

- Run **Valkey 8** as the broker and rate-limit store. Client libraries stay
  `redis-py` and Celery's Redis transport.
- Rate limiting is a **fixed window** per scope and identifier:
  `INCR key` + `EXPIRE key window NX`, in one transaction.
- Identifiers containing personal data (emails) are hashed before use as keys.
- The limiter **fails closed**: if Valkey is unreachable the request gets 503.
- Persistence is disabled (`--save "" --appendonly no`): queue messages for
  unfinished jobs can be lost on restart, and the stale-job reaper marks those
  jobs failed. PostgreSQL remains the source of truth.

| Scope | Default |
|-------|---------|
| Login per IP | 20 / 5 min |
| Login per account | 10 / 15 min |
| Registration per IP | 10 / hour |
| Scan creation per user | 20 / hour |

## Rationale

- Valkey keeps an OSI-approved license with no code changes.
- In-process limits do not work with multiple workers; PostgreSQL counters add
  write load on the main database for every login attempt.
- A fixed window is simple to reason about and test. It allows up to twice the
  limit across a window boundary, which is acceptable for these limits.
- Failing open would silently remove brute-force protection during an outage.

## Consequences

- **Positive:** shared limits across processes; no PII in the store.
- **Negative:** Valkey is now required for login, not just for scanning.
- **Negative:** per-account limits let an attacker temporarily lock a victim out
  of login (accepted; limits are short and per-IP limits apply too).
