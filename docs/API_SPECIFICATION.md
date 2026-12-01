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
| 422 | Invalid request body, or repository cannot be scanned |
| 429 | Rate limited (`Retry-After` header) or too many active scans |
| 503 | Dependency unavailable (GitHub, broker, rate-limit store) |

Rate limits (defaults, see ADR-0010): login 20/5 min per IP and 10/15 min per
account; registration 10/hour per IP; scan creation 20/hour per user.

## Health

### `GET /health`
Liveness. No dependencies checked. `200 {"status": "ok", "version": "1.0.0"}`.
The version is the running release (public, like the image tag).

### `GET /health/ready`
Readiness; checks the database. `200 {"status": "ready"}` or
`503 {"detail": "Database unavailable"}`.

## Authentication

### `POST /auth/register`
```json
{ "email": "alice@example.com", "password": "at least 12 characters" }
```
- `202` → `{"status":"pending_approval"}`. No session or cookies are issued.
- `409` email already registered (case-insensitive)
- `422` invalid email, password shorter than 12 or longer than 128 characters,
  or unknown fields

### `POST /auth/login`
Same body as register.
- `200` → user object; sets `cs_session` (HttpOnly) and `cs_csrf` cookies,
  both `Secure` (configurable for local http), `SameSite=Lax`.
- `401 {"detail": "Invalid email or password"}` — identical for unknown email,
  wrong password and inactive account.
- `403` with `detail` set to `account_pending` or `account_rejected` after a valid password.
- User objects from login and `/auth/me` include `role` (`user` or `admin`).

### Account review

- `GET /admin/registrations?status=pending&limit=25&offset=0` lists user
  objects with `approval_status`. Status also accepts `approved` and
  `rejected`. Limits range from 1 to 100.
- `POST /admin/registrations/{id}/approve` and
  `POST /admin/registrations/{id}/reject` return `204`. Reject requires
  `{"reason":"..."}` with 1–500 nonblank characters after trimming.
  Decisions require CSRF. Self-rejection returns `403`, a missing
  registration returns `404`, and a previous decision returns `409`.
- These endpoints return `401` without a session, `403` without the admin
  role, and `429` with `Retry-After` when the review budget is exceeded.
- `GET /notifications?limit=25&offset=0` returns
  `{"items":[...],"unread_count":0}` for the current user. Each item has
  `id`, `kind`, `subject_user_id`, `created_at` and nullable `read_at`.
- `POST /notifications/{id}/read` requires CSRF and returns `204` even if
  already read. Missing and other users' notifications return `404`.

### `POST /auth/logout`
Requires session and CSRF header. Deletes the session server-side.
- `204`, cookies cleared
- `401` / `403`

### `GET /auth/me`
- `200` → current user
- `401`

### `POST /auth/change-password`

Requires the session cookie and matching `X-CSRF-Token`. Send
`{"current_password":"...","new_password":"..."}`. The new password must
meet the registration policy. Success returns `204`, revokes every session
for this account and clears the caller's cookies. Invalid credentials or a
missing session return `401`. Invalid CSRF returns `403`, an invalid body
`422`, and an exceeded per-user budget `429` with `Retry-After`.

## Scans

### `POST /scans`
Requires session and CSRF header.
```json
{ "repository_url": "https://github.com/octocat/Hello-World", "ai_review": false }
```
Only `https://github.com/<owner>/<repo>` (optionally with `.git` or a trailing
slash) is accepted. The optional `commit_sha` field pins a specific public
commit (40 lowercase hexadecimal characters) at a branch tip of the named
repository or in its default branch history. If omitted, the current
commit of the default branch is pinned.
`ai_review` (default `false`) opts this scan into the AI review: short,
redacted excerpts of flagged code are sent to the AI provider (ADR-0014).

- `202` → scan object (status `queued`)
- `409 {"detail": "scan_already_active"}` — same user, repository and commit
- `422 {"detail": "<code>"}` — `invalid_url`, `repository_not_found`,
  `repository_not_public`, `repository_too_large`, `commit_not_reachable`,
  `ai_review_unavailable`
  (no AI provider configured on the server)
- `429` — `too_many_active_scans` (default 2) or rate limited (AI-enabled scans
  have an extra limit, default 10 per user per day)
- `503 {"detail": "upstream_unavailable"}` — GitHub or the job queue unavailable

### `GET /scans?limit=20&offset=0`
Current user's scans.

| Parameter | Values |
|-----------|--------|
| `q` | substring of `owner/name` (1–140 chars); `%` and `_` match literally |
| `status` (repeatable) | `queued`, `running`, `completed`, `partial`, `failed`, `cancelled` |
| `sort` | `newest` (default), `oldest`, `risk_desc`, `risk_asc`; unscored scans sort last |
| `limit` / `offset` | 1–100 / 0–10000 |

```json
{ "items": [ <scan> ], "total": 1, "limit": 20, "offset": 0 }
```

### `GET /scans/{id}`
`200` → scan, `404` if missing or owned by another user.

### Scan object
```json
{
  "id": "uuid",
  "status": "queued | running | completed | partial | failed | cancelled",
  "progress": 0,
  "error_code": null,
  "commit_sha": "7fd1a60b01f91b314f59955a4e4d4e80d8edf11d",
  "ai_review": false,
  "risk": {
    "overall": 0.0, "security": 0.0, "secrets": 0.0, "dependencies": 0.0,
    "quality": 0.0, "assessment": "no_issues_in_analyzed_files", "model_version": 1
  },
  "repository": {
    "owner": "octocat", "name": "Hello-World",
    "default_branch": "master", "url": "https://github.com/octocat/Hello-World"
  },
  "coverage": {
    "version": 2,
    "download_bytes": 265,
    "extraction": { "files": 1, "bytes": 13, "skipped": {} },
    "inventory": {
      "total_files": 1, "total_bytes": 13, "analyzable_files": 0,
      "languages": {}, "project_types": [], "config_files": [], "skipped": {}
    },
    "analyzers": {
      "bandit": { "status": "skipped", "version": null, "findings": 0,
                  "duration_ms": 0, "error": "no_python_files", "dropped": 0 },
      "gitleaks": { "status": "ok", "version": "8.30.1", "findings": 0,
                    "duration_ms": 1138, "error": null, "dropped": 0 },
      "ruff": { "status": "skipped", "version": null, "findings": 0,
                "duration_ms": 0, "error": "no_python_files", "dropped": 0 }
    },
    "incomplete_analyzers": [],
    "findings": { "total": 0, "by_severity": {}, "by_category": {} }
  },
  "created_at": "...", "started_at": "...", "finished_at": "..."
}
```
For isolated scans, `coverage.osv_database_built_at` reports the trusted
OSV snapshot timestamp when available. Missing or stale snapshots make OSV
coverage partial. Failed deps.dev lookups appear in the `deps.dev` coverage
entry and leave the affected licenses unknown.

`coverage.analyzers` has one entry per analyzer or enrichment service. `status` is `ok`, `failed`,
`timeout` or `skipped`; `error` explains failures, skips and truncation
(`truncated to N findings`); `dropped` counts findings rejected during
normalization or cut by the cap. If `coverage.incomplete_analyzers` is
non-empty the scan status is `partial` with `error_code: "analyzer_failed"`.
The worker marks missing or invalid isolated analyzer results as failed.
A stale job whose analyzer never reports back can become `failed` with
`error_code: "worker_lost"`.
A `skipped` analyzer (e.g. no Python files) does not make a scan partial, but
it does mean that class of issue was not analyzed.

### `GET /scans/{id}/findings`
Query parameters (all optional, repeatable where noted):

| Parameter | Values |
|-----------|--------|
| `severity` (repeatable) | `critical`, `high`, `medium`, `low`, `info` |
| `category` (repeatable) | `security`, `secret`, `dependency`, `quality`, `license` |
| `tool` (repeatable) | `bandit`, `gitleaks`, `ruff`, `osv-scanner` |
| `status` (repeatable) | `open`, `resolved`, `false_positive`, `accepted_risk` |
| `file` | exact file path (1–1000 chars) |
| `rule` | exact rule ID (1–100 chars) |
| `q` | substring of title, file path or rule ID (1–200 chars) |
| `sort` | `severity` (default), `file`, `rule`, `tool`, `title` |
| `limit` / `offset` | 1–200 / 0–100000 |

Every sort ends with the finding ID, so pages are stable.
```json
{
  "items": [ <finding> ],
  "total": 12, "limit": 50, "offset": 0,
  "counts": {
    "severity": { "high": 3, "low": 9 },
    "category": { "security": 5, "secret": 1, "quality": 6 }
  }
}
```
`404` if the scan is missing or not yours.

### `GET /scans/{id}/findings/groups?by=file`
Group counts across **all** findings that match the filters above, not one
page. `by` is required: `file`, `rule`, `tool` or `category`. `limit` 1–500
(default 200) caps `items`; `total` is the number of groups. Groups are
ordered by their most severe finding, then by count.

```json
{
  "by": "file",
  "items": [ { "key": "src/settings.py", "count": 3, "max_severity": "high" } ],
  "total": 1
}
```

### `GET /scans/{id}/findings/{finding_id}`
`200` → finding; `404` if the scan is not yours or the finding is not in it.

### Finding object
```json
{
  "id": "uuid",
  "tracked_issue_id": "uuid",
  "status": "open",
  "category": "security",
  "source": "scanner",
  "tool": "bandit",
  "rule_id": "B602",
  "severity": "high",
  "confidence": "high",
  "title": "B602: subprocess_popen_with_shell_equals_true",
  "description": "...",
  "remediation": "...",
  "file_path": "app/core.py",
  "line_start": 7, "line_end": 7,
  "evidence": "subprocess.call(cmd, shell=True)",
  "cwe": "CWE-78",
  "details": { "more_info": "https://...", "occurrences": 2 },
  "created_at": "..."
}
```
`evidence` is always redacted; secret findings never contain the value.
`details.occurrences` counts identical findings merged into this one.
`status` is the tracked issue's current state and starts as `open`.

Dependency findings (`tool: "osv-scanner"`, `category: "dependency"`) use the
advisory ID as `rule_id` (GHSA preferred), `file_path` is the manifest or
lockfile, and `details` holds `package`, `version`, `aliases`, `cvss_score`,
`severity_from` (`cvss` or `default`), `fixed_versions` and `osv_url`.
License findings (`category: "license"`) have `rule_id`
`license-strong-copyleft`, `license-network-copyleft` or `license-unknown`.

### `GET /scans/{id}/dependencies`

| Parameter | Values |
|-----------|--------|
| `vulnerable` | `true` / `false` |
| `direct` | `true` / `false` (unknown relationships match neither) |
| `license_category` (repeatable) | `permissive`, `weak-copyleft`, `strong-copyleft`, `network-copyleft`, `unknown` |
| `q` | substring of package name or manifest path |
| `limit` / `offset` | 1–500 / 0–100000 |

Sorted by number of advisories, then name. `summary` covers the whole scan
and ignores filters and paging.
```json
{
  "summary": { "total": 9, "vulnerable": 1, "unpinned": 7, "direct": 9 },
  "items": [
    {
      "id": "uuid",
      "ecosystem": "PyPI",
      "name": "jinja2",
      "version": "2.10.0",
      "purl": "pkg:pypi/jinja2@2.10.0",
      "is_direct": true,
      "is_pinned": true,
      "scope": "runtime",
      "manifest_path": "requirements.txt",
      "licenses": ["BSD-3-Clause"],
      "license_category": "permissive",
      "recommended_version": "3.1.6",
      "vulnerabilities": [
        {
          "osv_id": "GHSA-462w-v97r-4m45",
          "aliases": ["CVE-2019-10906", "PYSEC-2019-217"],
          "summary": "...",
          "severity": "high",
          "cvss_score": "8.6",
          "fixed_versions": ["2.10.1"],
          "next_safe_version": "2.10.1"
        }
      ]
    }
  ],
  "total": 69, "limit": 100, "offset": 0
}
```
`recommended_version` is the lowest version that clears every advisory with a
recorded fix; `null` if none is recorded.

### `GET /scans/{id}/sbom`
CycloneDX JSON (`application/vnd.cyclonedx+json`) as an attachment, with an
`X-Content-SHA256` header (hash of the canonical JSON). `404` if the scan is
not yours or has no SBOM.

Worker `error_code` values: `unsafe_archive_path`, `too_many_files`,
`too_large`, `corrupt_archive`, `download_too_large`, `unexpected_redirect`,
`analyzer_failed` (with status `partial`),
`upstream_unavailable`, `timeout`, `worker_lost`, `queue_timeout`,
`queue_unavailable`, `internal_error`.

### Risk
`risk` values are `null` until the scan finishes; 0 = lowest risk, 100 =
highest. Always show `assessment` with the number:

| `assessment` | Meaning |
|--------------|---------|
| `issues_detected` | At least one counted finding |
| `no_issues_detected` | Nothing counted and all present code was analyzed |
| `no_issues_in_analyzed_files` | Nothing counted, but some code or files were not analyzed |
| `analysis_incomplete` | An analyzer failed or timed out; the score is a lower bound |

`coverage.risk` holds the breakdown: `penalties`, `floors_applied`,
`counted_findings`, `excluded_findings` by reason. Model: ADR-0013.

### `GET /scans/{id}/ai-review`
`404` if the scan is not yours or has no AI review.
```json
{
  "label": "AI-generated suggestions; not verified scanner results",
  "status": "ok | skipped | refused | truncated | invalid_output | error",
  "error": null,
  "model": "claude-opus-5-5",
  "prompt_version": 1,
  "summary": "...",
  "reviews": [
    {
      "finding_id": "uuid",
      "explanation": "...",
      "false_positive_likelihood": "low | medium | high",
      "suggested_fix": "..."
    }
  ],
  "findings_sent": 5,
  "dropped": 0,
  "created_at": "..."
}
```
AI observations appear in the findings list with `source: "ai"`,
`tool: "ai-review"`, `confidence: "low"`, `severity: "info"`. They are never
part of the risk score.

### `GET /scans/{id}/report`
JSON report of a finished scan as an attachment
(`codesentinel-<owner>-<repo>-<commit7>.json`). `404` if not yours, `409
{"detail": "scan_not_finished"}` while queued or running.

Top-level keys: `report` (format, version, generated_at), `repository`
(including the commit), `scan` (status, timestamps, tool versions), `risk`
(scores and breakdown), `coverage`, `summary`, `findings` (sorted by severity,
file, line), `dependencies` (with advisories), `ai_review` (labelled, or
`null`) and `limitations`. Built only from stored, redacted data; text fields
get an extra redaction pass. Apart from `generated_at` the body is identical
for repeated downloads of the same scan.

### `PATCH /scans/{id}/findings/{finding_id}`

Send `{"status":"false_positive","reason":"Reviewed fixture"}` with
`Content-Type: application/json`, a session cookie, and `X-CSRF-Token`
matching the session's `cs_csrf` cookie. Status can be `open`, `resolved`,
`false_positive`, or `accepted_risk`. The trimmed reason must contain
1–500 characters.

| Status | Response |
|---|---|
| `200` | Updated finding, same object as the finding detail GET. |
| `401` | Missing or invalid session. |
| `403` | Missing or invalid CSRF token. |
| `404` | Missing, foreign, or mismatched scan/finding pair. |
| `422` | Invalid UUID, missing body fields, unknown status, or invalid reason. |
| `429` | Per-user finding update budget exceeded. |

Actual changes store the redacted reason and status history in one
transaction. The status applies to the tracked issue across scans. A
resolved issue seen again in a different scan reopens before scoring and
records the scan and its owner in history. False positives and accepted
risks stay dismissed. Stored risk scores remain snapshots.

### `GET /scans/{id}/findings/{finding_id}/history`

Requires a session cookie. Returns the tracked issue's history across scans,
newest first. An issue with no changes returns `[]`.
Use `limit` (1–100, default 20) and `offset` (0–100,000, default 0) to page results.
Each item contains `id`, `old_status`, `new_status`, redacted `reason`,
and `created_at`. A missing session returns `401`, a missing, foreign, or
mismatched scan/finding pair returns `404`, and invalid parameters return `422`.

### `GET /scans/{id}/sarif`

Requires a session cookie, a scan UUID in the path, and no body.
Downloads a SARIF 2.1.0 attachment for a completed or partial scan. The
report records the scanned commit and coverage status. Only open scanner
findings appear, with relative file URIs and stable
fingerprints. Evidence and AI output are omitted. See
[GitHub code scanning](GITHUB_CODE_SCANNING.md).

| Status | Response |
|---|---|
| `200` | SARIF object with `$schema`, `version` and `runs`. Content type `application/sarif+json`, attachment `codesentinel-<scan UUID>.sarif`. |
| `401` | Missing or invalid session. |
| `404` | Missing or foreign scan. |
| `409` | No finished results. Body is `{"detail":"scan_not_finished"}`. |
| `422` | Invalid scan UUID. |
| `429` | Per-user download budget exceeded. The budget is shared by JSON reports, SBOM and SARIF. |

## Overview

### `GET /overview?repositories=12&history=10`
Aggregates for the current user. `repositories` 1–50 caps the repository list
(most recently scanned first). `history` 2–50 caps the risk points per
repository.

```json
{
  "scans": { "total": 4, "active": 1, "by_status": { "completed": 2, "failed": 1, "running": 1 } },
  "repositories_total": 2,
  "repositories": [
    {
      "owner": "octo", "name": "api", "url": "https://github.com/octo/api",
      "scan_count": 3, "last_scanned_at": "2026-11-03T00:00:00Z",
      "latest_scan": { "id": "uuid", "status": "completed", "created_at": "…",
                       "finished_at": "…", "risk": 40.0, "assessment": "issues_found" },
      "risk_history": [ { "scan_id": "uuid", "created_at": "…", "risk": 70.0 } ]
    }
  ],
  "exposure": {
    "open_findings": 2,
    "by_severity": { "high": 1, "low": 1 },
    "by_category": { "secret": 1, "security": 1 },
    "repositories_considered": 1
  }
}
```

- `risk_history` lists completed or partial scans that have a risk score,
  oldest first.
- `exposure` counts open scanner findings in each repository's latest
  completed or partial scan. It excludes older scans, AI observations, and
  issues marked resolved, false positive or accepted risk.

The console uses the overview defaults for the chart selector and keeps the
recent activity list as a separate five-item scan query. The repository and
history limits apply to trend charts. Scan totals and exposure cover the
full account.

## Example (curl)

```bash
curl -c jar -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","password":"correct horse battery"}' \
  http://127.0.0.1:8000/api/v1/auth/login
curl -b jar http://127.0.0.1:8000/api/v1/auth/me
CSRF=$(awk '$6=="cs_csrf"{print $7}' jar)
curl -b jar -X POST -H "X-CSRF-Token: $CSRF" http://127.0.0.1:8000/api/v1/auth/logout
```
