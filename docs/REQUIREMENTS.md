# Requirements

Requirement IDs are referenced from tests, ADRs and the threat model.
**MVP** items are required for v0.1; **Later** items are planned but not
committed to a release.

## Functional requirements

### Accounts

| ID | Requirement | Scope |
|----|-------------|-------|
| FR-ACC-1 | Users register with email and password and log in/out. | MVP |
| FR-ACC-2 | Users see only their own scans, findings and reports. | MVP |
| FR-ACC-3 | Users can sign in with GitHub. | Later |

### Repository scanning

| ID | Requirement | Scope |
|----|-------------|-------|
| FR-SCAN-1 | Users submit a public GitHub repository URL; invalid URLs are rejected with a clear error. | MVP |
| FR-SCAN-2 | The system records repository metadata and the exact commit SHA scanned. | MVP |
| FR-SCAN-3 | Scans run asynchronously; the UI shows status and progress. | MVP |
| FR-SCAN-4 | Repositories over the configured size or file-count limit are rejected before analysis. | MVP |
| FR-SCAN-5 | A second scan of the same commit by the same user while one is active is rejected. | MVP |
| FR-SCAN-6 | Each scan records analysis coverage: files analyzed, files skipped and why, tools that failed. | MVP |
| FR-SCAN-7 | Private repositories via a GitHub App. | Later |

### Analysis

| ID | Requirement | Scope |
|----|-------------|-------|
| FR-AN-1 | Python security patterns via Bandit. | MVP |
| FR-AN-2 | Secrets via Gitleaks; values are redacted before storage. | MVP |
| FR-AN-3 | Code quality via Ruff, including complexity. | MVP |
| FR-AN-4 | Known vulnerable dependencies via OSV, with fixed versions when known. | MVP |
| FR-AN-5 | Direct vs. transitive dependencies when a lockfile allows it. | Later |
| FR-AN-6 | CycloneDX SBOM via Syft. | Later |
| FR-AN-7 | License inventory and categories. | Later |
| FR-AN-8 | Opt-in AI explanations and suggestions (ADR-0007). | Later |

### Findings and scoring

| ID | Requirement | Scope |
|----|-------------|-------|
| FR-FND-1 | Every finding has: ID, title, description, category, severity, confidence, file, line, source tool, rule ID, redacted evidence, remediation, CWE when known. | MVP |
| FR-FND-2 | Findings are deduplicated by a stable fingerprint. | MVP |
| FR-FND-3 | Findings can be filtered by severity and category and searched by text. | MVP |
| FR-FND-4 | Users mark issues resolved, false positive or accepted risk (with reason); status survives later scans. | Later |
| FR-FND-5 | Status changes are recorded in an audit trail. | Later |
| FR-FND-6 | Scans of the same repository can be compared (new / fixed issues). | Later |
| FR-RISK-1 | Each scan gets a documented 0–100 risk score with category sub-scores. | MVP |
| FR-RISK-2 | The UI distinguishes "no issues", "no issues in analyzed files" and "analysis incomplete". | MVP |

### Reports and integration

| ID | Requirement | Scope |
|----|-------------|-------|
| FR-REP-1 | JSON export of a scan. | MVP |
| FR-REP-2 | SARIF 2.1.0 export. | MVP |
| FR-REP-3 | PDF export. | Later |
| FR-GH-1 | GitHub Action that runs CodeSentinel on a repository. | Later |
| FR-GH-2 | Pull request analysis with comments on changed files. | Later |

## Non-functional requirements

| ID | Requirement |
|----|-------------|
| NFR-SEC-1 | Submitted repository code is never executed, installed or imported. |
| NFR-SEC-2 | Complete secrets never appear in the database, logs, API responses, reports or AI requests. |
| NFR-SEC-3 | Every user-scoped query enforces ownership; foreign resources return 404. |
| NFR-SEC-4 | Outbound requests go only to allowlisted hosts. |
| NFR-PERF-1 | API requests not involving scans respond in under 300 ms (p95) on a development machine. |
| NFR-PERF-2 | A scan has a hard time limit (default 10 minutes). |
| NFR-REL-1 | A worker crash does not lose a queued scan; stuck scans are marked failed. |
| NFR-REP-1 | Builds are reproducible from lockfiles and pinned images. |
| NFR-OBS-1 | Structured logs with request and job IDs; no secrets in logs. |
| NFR-A11Y-1 | The UI meets WCAG 2.1 AA for core flows. |

## Initial limits (configurable)

| Limit | Default |
|-------|---------|
| Repository size reported by GitHub | 200 MB |
| Downloaded tarball size | 200 MB |
| Extracted total size | 500 MB |
| Extracted file count | 20,000 |
| Single file analyzed | 1 MB |
| Scan time limit | 10 minutes |
| Concurrent active scans per user | 2 |
