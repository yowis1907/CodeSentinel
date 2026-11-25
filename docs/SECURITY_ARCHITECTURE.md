# Security Architecture

> Describes the security controls CodeSentinel is designed to have. Each
> control lists the threat IDs from [THREAT_MODEL.md](THREAT_MODEL.md) it
> addresses. Controls are marked *Planned* until implemented and tested.

## 1. Principles

1. **Repository content is hostile.** Every byte from a scanned repository is
   untrusted, including names and metadata.
2. **Never execute submitted code.**
3. **Least privilege** for processes, containers, database roles, GitHub
   permissions and CI tokens.
4. **Secrets are never stored in full** — neither ours nor ones we detect.
5. **Fail closed.** On validation or limit errors, reject; never "best effort"
   past a security check.
6. **Honest output.** Unverified results are labeled; incomplete analysis is
   shown as incomplete.

## 2. Authentication — *Planned (Phase 1)*

| Control | Detail | Threats |
|---------|--------|---------|
| Password hashing | Argon2id (`argon2-cffi`), parameters per OWASP guidance | T-WEB-2 |
| Password policy | Minimum 12 characters; maximum length enforced to bound hashing cost | T-WEB-2 |
| Session token | 256-bit random, cookie `HttpOnly; Secure; SameSite=Lax; Path=/` | T-WEB-3 |
| Session storage | SHA-256 hash in `sessions`; absolute and idle expiry | T-WEB-3 |
| Session rotation | New token on login; all sessions revoked on password change | T-WEB-3 |
| Login throttling | Redis counters per IP and per account | T-WEB-2 |
| Uniform errors | Same response for unknown email and wrong password | T-WEB-8 |

See [ADR-0004](adr/0004-server-side-sessions.md).

## 3. Authorization

- Every user-owned query passes the authenticated user's ID to the repository
  layer; there is no "get by ID" method without an owner parameter.
- Foreign resources return 404.
- Tests: for every user-scoped endpoint, a second user attempts access and must
  receive 404 (T-WEB-1).

## 4. Web protections

| Control | Detail | Threats |
|---------|--------|---------|
| CSRF | Double-submit token header on non-GET requests + SameSite | T-WEB-4 |
| CSP | `default-src 'self'`; no inline scripts; `frame-ancestors 'none'` | T-WEB-3, T-WEB-6 |
| Security headers | `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, HSTS in production | — |
| Input validation | Pydantic models with explicit types, lengths and patterns | T-WEB-5, T-ING-8 |
| Output encoding | React text rendering only | T-WEB-6 |
| Rate limiting | Login, registration, scan creation | T-WEB-2, T-WEB-7 |
| CORS | Not enabled; frontend served same-origin | — |

### Web UI (Phase 6, ADR-0015)

| Control | Detail | Threats |
|---------|--------|---------|
| Same origin | nginx serves the UI and proxies `/api`; no CORS | T-WEB-4 |
| HTML CSP | `default-src 'self'`, no inline script/style, `frame-ancestors 'none'`, self-hosted fonts | T-WEB-3, T-WEB-6 |
| Text-only rendering | `dangerouslySetInnerHTML` banned by lint; https-only external links | T-WEB-6 |
| Safe redirects | Post-login `next` limited to same-site paths | T-WEB-10 |
| Client IP | nginx overwrites `X-Forwarded-For`; API trusts it only because its port is localhost-bound | T-WEB-11 |
| Container | Unprivileged nginx image, read-only root, all capabilities dropped | — |

## 5. Repository ingestion

Defined in [ADR-0005](adr/0005-repository-ingestion.md). Controls:
strict URL parsing, host allowlist, redirect allowlist, streaming size cap,
`tarfile` data filter, extracted size and file-count caps, per-job workspace,
guaranteed cleanup. Threats T-ING-1 to T-ING-8.

## 6. Worker isolation

| Control | Detail |
|---------|--------|
| Process separation | Dedicated offline analyzer for Bandit, Ruff, Gitleaks and Syft |
| Non-root | Analyzer uses the backend image's unprivileged user, drops all capabilities and sets no-new-privileges |
| Filesystem | Read-only root and workspaces, writable result volume and /tmp tmpfs |
| Resources | CPU, memory and PID limits, one task at a time, one task per child |
| Subprocesses | Argument lists, `shell=False`, minimal environment variables |
| Credentials | Analyzer receives only its restricted broker credential and has no route to PostgreSQL or the internet |
| Broker | Separate API, worker and analyzer ACL users. The analyzer can pop only its own queue and push only finalize. The trusted transport rebuilds the finalize message before acknowledgement tracking |
| Results | Bounded UUID-named files, strict result schemas, repeat redaction and fresh fingerprints on the worker |

See [ADR-0017](adr/0017-analyzer-sandbox.md) for the shared-container risk
and the networked OSV scan.

## 7. Secret handling

- **Detected secrets:** Gitleaks runs with `--redact`; a second redaction pass
  masks credential-like strings in all evidence; only a hash is kept for
  fingerprinting.
- **Application secrets:** provided via environment variables, never
  committed; `.env.example` contains placeholders only; Gitleaks runs in CI on
  this repository.
- **Logs:** structured JSON; a filter masks keys such as `password`, `token`,
  `secret`, `authorization`, `cookie`.

## 8. External communication

All outbound HTTP goes through one client wrapper that enforces the host
allowlist, TLS verification, timeouts and response-size limits.

### Third-party data sharing

| Service | What is sent | When |
|---------|--------------|------|
| GitHub | Repository owner/name | Every scan |
| api.osv.dev, api.deps.dev | Package names and versions from manifests/lockfiles | Every scan with dependencies |
| Anthropic (Claude API) | ≤ 12 security/quality findings with ≤ 40 redacted lines of context each; never secret, dependency or license findings | Only for scans where the user set `ai_review: true` and the server has `CS_ANTHROPIC_API_KEY` |

## 9. Data retention

| Data | Retention |
|------|-----------|
| Downloaded repository files | Deleted at the end of each job |
| Findings and scan summaries | Until the user deletes the scan or account |
| Sessions | Deleted after expiry |
| Audit events | Kept for the life of the account |

## 10. Supply chain and CI

- Locked dependencies with hashes (uv, npm lockfile).
- GitHub Actions pinned to commit SHAs; default `permissions: contents: read`.
- CodeQL, Gitleaks, dependency audits and container image scanning in CI.
- Docker base images pinned by digest.

## 11. What this is not

CodeSentinel has **not** been independently audited. `SECURITY_AUDIT.md`
(Phase 8) will document a self-review: its scope, findings and unresolved
risks.
