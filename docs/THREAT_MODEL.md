# Threat Model

AI review generation was retired in ADR-0021. AI-related threats below describe historical report content and the retired integration.

> Version 0.1 — written in Phase 0, before implementation. Each phase that adds
> a security-sensitive feature updates this document in the same pull request.
> This is a self-assessment, not an independent review.

## 1. Scope and method

Scope: the CodeSentinel API, worker, database, broker, frontend and their
communication with GitHub, OSV and an optional LLM provider.

Method: data-flow based analysis with STRIDE categories
(**S**poofing, **T**ampering, **R**epudiation, **I**nformation disclosure,
**D**enial of service, **E**levation of privilege). Each threat has an ID that
tests and code comments can reference.

## 2. System and trust boundaries

```mermaid
flowchart LR
    subgraph Internet
        U[User browser]
        ATT[Attacker]
        GH[GitHub]
        OSV[OSV API]
        LLM[LLM provider]
    end
    subgraph TB1[Trust boundary: application]
        API[FastAPI]
        DB[(PostgreSQL)]
        R[(Redis)]
        subgraph TB2[Trust boundary: untrusted content processing]
            W[Worker]
            WS[/Scan workspace/]
        end
    end
    U -->|TB-1| API
    ATT -->|TB-1| API
    API --> DB
    API --> R --> W
    W --> DB
    GH -->|TB-3: repository content| W
    W --> WS
    DEPS[deps.dev] <-->|TB-4| W
    OSV -->|TB-8| OSVU[OSV updater]
    W -->|TB-5| LLM
```

| Boundary | Crossing | Data crossing it |
|----------|----------|------------------|
| TB-1 | Browser → API | Credentials, session cookie, repository URLs, filters |
| TB-2 | API → worker | Scan job ID only |
| TB-3 | GitHub → worker | Attacker-controlled archive and metadata |
| TB-4 | Worker ↔ deps.dev | Validated package coordinates and license metadata |
| TB-5 | Worker → LLM | Redacted excerpts (opt-in); response is untrusted |
| TB-6 | Analyzer → worker | Per-job result volume. Validate size, job UUID and versioned schemas. The launcher publishes finalize. |
| TB-7 | Worker → launcher → Docker | A canonical UUID selects only per-job volume directories. The launcher owns the socket. |
| TB-8 | OSV storage → updater | Fixed ecosystem archives over HTTPS, validated and published atomically. |

## 3. Assets

| ID | Asset | Why it matters |
|----|-------|----------------|
| A1 | User credentials and sessions | Account takeover |
| A2 | Scan results of a user | May reveal weaknesses in their code |
| A3 | Secrets detected in repositories | Directly usable by attackers |
| A4 | Worker host and network position | Pivot to internal services (SSRF, RCE) |
| A5 | Service availability | Scans and UI |
| A6 | Integrity of findings and scores | Users rely on them for decisions |
| A7 | Application secrets (DB password, API keys) | Full compromise |

## 4. Threat actors

| ID | Actor | Capability |
|----|-------|------------|
| TA1 | Anonymous internet user | Sends arbitrary HTTP requests |
| TA2 | Authenticated user | Valid account, tries to reach other users' data |
| TA3 | Malicious repository author | Controls every byte of a scanned repository |
| TA4 | Compromised upstream | Malicious dependency, tool release or advisory data |
| TA5 | Prompt attacker | Places instructions in code, comments or README |

## 5. Threats and mitigations

### Ingestion (TA3)

| ID | STRIDE | Threat | Mitigation | Residual |
|----|--------|--------|------------|----------|
| T-ING-1 | E/I | **SSRF**: URL or redirect points to internal address or metadata service | URL parsed to owner/repo only; requests only to `api.github.com`; redirects only to `codeload.github.com` | Low |
| T-ING-2 | T/E | **Path traversal** via `../` or absolute paths in archive | `tarfile` `filter="data"`; resolved paths must stay inside workspace | Low |
| T-ING-3 | T/E | **Symlink/hardlink escape** to read or overwrite host files | Data filter rejects links outside the workspace; analyzers do not follow symlinks out of workspace | Low |
| T-ING-4 | D | **Archive bomb** or huge repository | Size check via metadata; streaming byte cap; extracted size and file-count caps | Low |
| T-ING-5 | D | Pathological file (giant line, deep nesting) hangs a parser | Per-file size cap; per-tool timeout; whole-job time limit | Medium |
| T-ING-6 | E | **Code execution** through build/install scripts | Repository code is never installed, built, imported or run (ADR-0005) | Low |
| T-ING-7 | E | Exploit of a bug in an analyzer's parser | Pinned, updated tool versions; non-root worker; resource limits; no app secrets in worker beyond DB/broker | Medium |
| T-ING-8 | T | Malicious file names (control chars, very long) break UI or logs | Normalize and length-limit paths; escape on output; structured logging | Low |
| T-ING-9 | T | **Suppression by the scanned repository**: `# nosec`, `# noqa`, `.bandit`, `pyproject.toml`, `ruff.toml`, `.gitleaks.toml`, `.gitleaksignore` hide findings | Tools run with our own config and flags that ignore repository config and inline suppressions (ADR-0011) | Medium (Gitleaks `gitleaks:allow` comments cannot be disabled) |
| T-ING-10 | I | Analyzer subprocess reads application secrets from its environment | Tools get a minimal allowlisted environment; no `CS_*` variables | Low |
| T-ING-11 | D | Tool emits unbounded output or findings | Output size cap; per-analyzer findings cap after merging duplicates | Low |
| T-ING-12 | T | Repository hides vulnerable dependencies via `osv-scanner.toml` ignores, `.gitignore`d lockfiles or `.syft.yaml` excludes | Our own `--config` / `-c`, `--no-ignore`; tested with hostile fixtures (ADR-0012) | Low |
| T-ING-13 | E | Dependency tooling executes repository code (OSV-Scanner call analysis runs build scripts) | `--no-call-analysis=all`; no package installation anywhere | Low |
| T-ING-14 | I | Package names/versions disclosed to deps.dev | Only names and versions, never source; documented | Accepted |
| T-ING-15 | T | Misleading dependency results from unpinned versions | Unpinned → `low` confidence with an explicit note | Medium |
| T-ING-16 | T | A fork-network commit is attributed to the wrong repository | Require a branch head in the named repository or ancestry of its default branch tip before downloading an explicit SHA | Low |

### Scan isolation and database updates (TA3, TA4)

| ID | STRIDE | Threat | Mitigation | Residual |
|----|--------|--------|------------|----------|
| T-ISO-1 | T/E | Untrusted work request alters the Docker specification | Canonical UUID, fixed container spec, queue-scoped ACLs, project-scoped cleanup | Low |
| T-ISO-2 | E | Launcher compromise gives access to the Docker socket | Only launcher has the socket. It is read-only, has no repository or result mounts and uses an internal network. Prefer rootless Docker. | High with rootful Docker |
| T-ISO-3 | T/D | OSV snapshot is poisoned, corrupt, missing or stale | Fixed HTTPS origin, size limits, atomic publication, read-only consumers, fail closed on missing or stale snapshots | Medium |

### Web application (TA1, TA2)

| ID | STRIDE | Threat | Mitigation | Residual |
|----|--------|--------|------------|----------|
| T-WEB-1 | E/I | **IDOR**: access another user's scan or finding by ID | Ownership filter in repository layer; 404 for foreign resources; dedicated tests | Low |
| T-WEB-2 | S | Credential stuffing / brute force | Argon2id; rate limit per IP and per account; generic error messages | Medium |
| T-WEB-3 | S | Session theft via XSS | HttpOnly cookies; React escaping; CSP; no `dangerouslySetInnerHTML` | Low |
| T-WEB-4 | T | **CSRF** on state-changing endpoints | SameSite=Lax + CSRF token on non-GET requests | Low |
| T-WEB-5 | T | **SQL injection** | SQLAlchemy parameterized queries only; no string-built SQL | Low |
| T-WEB-6 | I | **Stored XSS** via finding text, file names, repo description | All data rendered as text; CSP blocks inline script | Low |
| T-WEB-7 | D | Scan request flooding | Per-user concurrent scan cap; rate limit on `POST /scans`; queue length cap | Medium |
| T-WEB-8 | I | Account enumeration via registration/login responses | Uniform responses and timing where practical | Medium |
| T-WEB-9 | R | User denies changing an issue status | Append-only `finding_status_history` and `audit_events` | Low |
| T-WEB-10 | S | Open redirect after login via a crafted `next` parameter | Only same-site relative paths accepted; tested | Low |
| T-WEB-11 | S/D | Client forges `X-Forwarded-For` to dodge per-IP rate limits | nginx overwrites the header with the peer address. It applies a forwarded address only from `CS_TRUSTED_PROXY_CIDRS` and rejects `0.0.0.0/0`. The API port is localhost-only in development and unpublished in production | Low |

### Secrets handling (TA1, TA2, TA4)

| ID | STRIDE | Threat | Mitigation | Residual |
|----|--------|--------|------------|----------|
| T-SEC-1 | I | Detected secret stored or displayed in full | Gitleaks `--redact`; secondary redaction before persistence; only hashes stored | Low |
| T-SEC-2 | I | Secret written to logs or exception traces | Redaction filter in logging; scanner raw output never logged | Low |
| T-SEC-3 | I | Secret sent to LLM provider | Secret-category findings excluded; redaction pass on every excerpt | Low |
| T-SEC-4 | I | Secret included in exported reports | Reports built from redacted DB fields only; E2E test checks exports | Low |

### AI (TA5)

| ID | STRIDE | Threat | Mitigation | Residual |
|----|--------|--------|------------|----------|
| T-AI-1 | T | Prompt injection makes the model fabricate or hide findings | AI output separate from scanner findings; no score impact; labeled | **Medium** |
| T-AI-2 | E | Injection triggers actions | Model has no tools and no execution capability | Low |
| T-AI-3 | T | Malformed or oversized model output | Pydantic schema validation; length limits; drop on failure | Low |
| T-AI-4 | I | Source code sent without consent | Opt-in per scan; minimal excerpts; documented data handling | Low |
| T-AI-5 | D | Cost abuse through many AI-enabled scans | Separate per-user AI rate limit; findings and excerpt size capped | Low |
| T-AI-6 | T | Injected text closes the data block early and poses as instructions | Random per-request delimiter id; delimiter copies stripped from data | Low |

### Supply chain (TA4)

| ID | STRIDE | Threat | Mitigation | Residual |
|----|--------|--------|------------|----------|
| T-SC-1 | T | Malicious dependency in CodeSentinel itself | Locked, hash-verified dependencies; Dependabot; OSV/pip-audit/npm audit in CI | Medium |
| T-SC-2 | T | Compromised GitHub Action | Actions pinned to commit SHAs; least-privilege `permissions` | Low |
| T-SC-3 | T | Compromised scanner binary or image | Pinned versions and image digests; checksums verified at build | Medium |
| T-SC-4 | T | Malicious advisory or package metadata | Schema validation; length limits; rendered as text | Low |

## 5a. Implementation status

| Threat IDs | Status | Where |
|------------|--------|-------|
| T-WEB-1, T-WEB-3, T-WEB-4, T-WEB-5, T-WEB-6, T-WEB-8 | Implemented and tested | Phase 1 (`app/api`, `app/services/auth.py`) |
| T-WEB-2, T-WEB-7 | Implemented and tested | Phase 2 (`app/core/rate_limit.py`, ADR-0010) |
| T-ING-1 to T-ING-4, T-ING-6 | Implemented and tested | Phase 2 (`app/ingestion/`) |
| T-ING-5, T-ING-7 | Implemented: job and per-tool time limits with process-group kill, output caps, worker resource limits, non-root, read-only FS | Phase 3 (`app/analyzers/process.py`) |
| T-ING-9, T-ING-10, T-ING-11 | Implemented and tested with the real tools | Phase 3 (ADR-0011) |
| T-ING-12, T-ING-13, T-ING-15 | Implemented and tested with the real tools | Phase 4 (ADR-0012) |
| T-SC-4 | Advisory and license data parsed defensively, length-limited, never executed | Phase 4 |
| T-SEC-1 | Implemented: Gitleaks `--redact=100`, secondary redaction of all evidence, values never stored; API responses tested for absence of the secret | Phase 3 |
| T-SEC-2 | Log redaction implemented; GitHub token never sent to redirect hosts | Phase 1–2 |
| T-SEC-3 | Implemented: secret findings never selected, excerpts and replies redacted; tested | Phase 5 |
| T-SEC-4 | JSON and SARIF use stored, redacted data and a further redaction pass. SARIF omits evidence and AI output. PDF is deferred. | Phases 6–7 |
| T-WEB-3, T-WEB-6 (UI) | Strict CSP, no `dangerouslySetInnerHTML` (lint rule), https-only external links, self-hosted fonts | Phase 6 (ADR-0015) |
| T-WEB-10, T-WEB-11 | Implemented and tested | Phase 6 |
| T-AI-2 to T-AI-6 | Implemented; controls tested with a fake model client | Phase 5 (`app/ai/`, ADR-0014) |
| T-AI-1 | Impact limited (no tools, no score effect, labelled, grounded); model behaviour under injection not testable offline | Phase 5 |
| T-SC-1, T-SC-2 | Locked dependencies, SHA-pinned actions, Dependabot | Phase 1 |
| T-SC-1, T-SC-3 | Locked Python and npm audits, redacted repository history scan, digest-pinned image scanner | Phase 8 |
| T-SEC-1, T-SEC-2, T-SEC-4 | Offline browser checks DOM, HTTP responses, exports and API/worker logs for a synthetic token | Phase 8 |
| T-WEB-2 to T-WEB-7 | API and nginx body caps and security headers, password change revokes sessions, per-user write and download throttles | Phase 8 |
| T-ING-7, T-ING-10, T-ISO-1 to T-ISO-3 | Networkless per-job analyzers, read-only workspace and OSV data, validated result handoff and restricted launcher credential | ADR-0018, ADR-0019 |

Found during Phase 3 implementation: Bandit automatically read a `.bandit` file
from the scanned repository and skipped tests listed there. A test with a
hostile fixture repository caught this before release; fixed by passing our own
`-c` and `--ini` (T-ING-9).

New residual risk found in Phase 2: the broker has persistence disabled, so a
Valkey restart drops queued jobs; the reaper marks them failed (availability,
not confidentiality).

## 6. Assumptions

- The host, Docker engine and PostgreSQL/Redis instances are not compromised.
- TLS terminates at a trusted reverse proxy in deployment.
- GitHub correctly reports repository visibility.
- Scanner tools are not malicious at their pinned versions.

## 7. Residual risks accepted for the MVP

- A compromised job can tamper with its own results. Container or kernel
  escapes remain possible. The launcher has host-wide Docker API access.
- Prompt injection (T-AI-1) cannot be fully prevented; its impact is limited by
  design.
- Static analysis has false negatives; a clean result is not proof of security.

## 8. Review triggers

Update this document when adding: private repository access, GitHub App
webhooks, PR comments, new analyzers, new external services, or any change to
authentication.

## Account approval threats

- **T-WEB-12 (administrator takeover).** Only the operator CLI grants the
  admin role. Operator promotion revokes current sessions. Review enforces
  the admin role, session-bound CSRF and a dedicated per-admin rate limit.
  An administrator with a valid session can approve new accounts. Review
  actions are recorded with the actor and subject in an append-only
  application history.
- **T-WEB-13 (notification enumeration).** The API scopes notification
  queries by the current recipient and returns the same 404 for missing and
  foreign IDs. Only administrators can list applicants. Mail contains a
  generic message and a configured link. Login returns status-specific
  errors only after password verification.
