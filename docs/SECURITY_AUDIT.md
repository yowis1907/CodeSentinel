# CodeSentinel security self-review

**Internal self-review. This is not an independent security audit.**

## Scope and method

Reviewed the local stack, API, UI, ingestion, analyzer boundaries, reports
and GitHub workflows through Phase 8. The evidence below is repository
code, tests and workflow definitions. Browser tests use synthetic data and
no external service traffic. A test covers the stated behavior and does
not establish that every bypass is impossible.

The Phase 7 review found a regression in tracked issue state. A resolved
issue stayed resolved after a new scan found it and was excluded from risk
scoring and SARIF. The fix reopens it before scoring and appends history in
the same transaction. The rescan integration test also checks that explicit
false positive and accepted risk decisions survive.

The first image scan found fixable advisories in both base images, the
Python image's package installer and the upstream Gitleaks binary.
The runtime now uses a patched Python base without the package installer,
fixed Alpine packages and Gitleaks rebuilt with a pinned Go toolchain and
checksum-locked dependencies.

## Threat coverage

Backend test paths below are relative to `backend/tests`. GitHub code
scanning upload is unverified on this private repository.

| Threat | Status | Evidence | Remaining risk |
|---|---|---|---|
| T-ING-1 | mitigated | `unit/test_github_client.py`, `unit/test_url.py` | Fixed hosts still depend on DNS and GitHub. |
| T-ING-2 | mitigated | `unit/test_extract.py` | Archive parser defects remain possible. |
| T-ING-3 | mitigated | `unit/test_extract.py` | Archive parser defects remain possible. |
| T-ING-4 | mitigated | `unit/test_github_client.py`, `unit/test_extract.py` | Bounded jobs still consume CPU and storage. |
| T-ING-5 | partially | `unit/test_process.py`, scanner and job deadlines | A parser can consume its allowed resources until stopped. |
| T-ING-6 | mitigated | `app/ingestion/extract.py` in backend, scanner command builders | Parser vulnerabilities are separate from intentionally running repository code. |
| T-ING-7 | partially | `docker-compose.yml`, `deploy/check-analyzer.py`, ADR-0017 | Analyzer workspaces are shared across scans. OSV-Scanner remains networked. |
| T-ING-8 | mitigated | `unit/test_finding_model.py`, frontend text rendering | Unfamiliar Unicode can still mislead reviewers. |
| T-ING-9 | partially | `analyzers/test_real_tools.py` | Gitleaks inline allow directives remain a limitation. |
| T-ING-10 | partially | `unit/test_process.py` | Filtered process environment does not isolate the worker filesystem. |
| T-ING-11 | mitigated | `unit/test_process.py`, `unit/test_merge.py` | Limits may truncate real findings. |
| T-ING-12 | mitigated | `analyzers/test_dependency_tools.py` | Coverage is limited by supported manifests. |
| T-ING-13 | mitigated | `backend/app/analyzers/osv.py` disables call analysis | Tool regressions remain possible. |
| T-ING-14 | partially | OSV and license client inputs in `backend/app/analyzers/` | Package identifiers go to advisory and license providers. |
| T-ING-15 | partially | `unit/test_osv_parsing.py` | Unpinned versions remain an estimate. |
| T-ING-16 | mitigated | `unit/test_github_client.py` verifies branch or ancestry evidence | Tag-only and detached PR commits can be rejected. |
| T-WEB-1 | mitigated | `integration/test_findings_api.py`, Playwright scan flow | New routes must apply the same owner scope. |
| T-WEB-2 | partially | `integration/test_rate_limits.py`, `integration/test_auth_api.py` | Distributed attempts and credential reuse remain possible. |
| T-WEB-3 | mitigated | `integration/test_auth_api.py`, `unit/test_http_hardening.py`, nginx header test | HTTPS termination must be configured for production. |
| T-WEB-4 | mitigated | `integration/test_auth_api.py`, `integration/test_scans_api.py` | A compromised same-origin script can act as the user. |
| T-WEB-5 | mitigated | SQLAlchemy statements in `backend/app/repositories/`; validated filters and body limit | New hand-written SQL requires review. |
| T-WEB-6 | mitigated | Frontend ESLint rule, `frontend/nginx.conf`, browser header test | Browser and third-party script bugs remain possible. |
| T-WEB-7 | partially | `integration/test_scans_api.py` verifies user active caps and throttles | Coordinated users can queue work. Global queue cap verification ?. |
| T-WEB-8 | partially | `integration/test_auth_api.py`, dummy Argon2 hash | Register returns conflict for an existing account. |
| T-WEB-9 | partially | `integration/test_findings_api.py`, `integration/test_scan_runner.py` | History follows parent retention. A general audit event store is absent. |
| T-WEB-10 | mitigated | `frontend/src/pages/AuthPage.tsx`, `frontend/src/test/auth.test.tsx` | Routing changes must preserve local-only redirects. |
| T-WEB-11 | partially | `frontend/nginx.conf`, localhost API port in Compose | Operators must limit direct API access and trust only intended proxies. |
| T-SEC-1 | partially | `unit/test_redaction.py`, `integration/test_findings_api.py`, Playwright | Detection and masking patterns can miss new formats. |
| T-SEC-2 | partially | `unit/test_logging.py`, Playwright API and worker logs check | External logging and retention vary by deployment. |
| T-SEC-3 | mitigated | `unit/test_ai_review.py`, `integration/test_scan_runner.py` | Provider was tested with a fake client. Missed patterns can appear in non-secret excerpts. |
| T-SEC-4 | mitigated | `integration/test_findings_api.py`, Playwright JSON, SARIF and SBOM downloads | Future export fields require redaction review. |
| T-AI-1 | partially | `unit/test_ai_review.py`, ADR-0007 | Model suggestions remain unverified under real injection attempts. |
| T-AI-2 | mitigated | `backend/app/ai/client.py`, ADR-0007 | Future tool integrations would change this boundary. |
| T-AI-3 | mitigated | `unit/test_ai_review.py`, response schema and limits | Valid structured output can still be misleading. |
| T-AI-4 | mitigated | `integration/test_scans_api.py`, ADR-0014 | Opted-in excerpts are sent to the model provider. |
| T-AI-5 | partially | `integration/test_scans_api.py`, per-user AI limit in `backend/app/api/v1/scans.py` | Distributed accounts can incur cost. |
| T-AI-6 | partially | `unit/test_ai_review.py`, per-request delimiter | A model can still interpret data as instructions. |
| T-SC-1 | partially | Lock files, dependency audits and Dependabot workflows | Advisory lag and unknown compromises remain. |
| T-SC-2 | partially | SHA-pinned GitHub Actions and narrow workflow permissions | A pinned revision may already be compromised. |
| T-SC-3 | partially | Dockerfile digest/checksum pins and Trivy workflow step | Scan policy focuses on fixable high and critical vulnerabilities. |
| T-SC-4 | mitigated | `unit/test_osv_parsing.py`, `unit/test_licenses.py` | Upstream data can be incomplete or incorrect. |

## Open work

The ADR-0017 boundary checks cover external connectivity, direct PostgreSQL
connectivity, workspace writes, credential absence and broker ACL denials.
Offline Playwright continues to exercise secret handling through the scan
pipeline. Shared analyzer volumes and OSV-Scanner in the networked worker
remain within the project's threat model.

Live CodeQL and SARIF uploads require a repository with code scanning enabled.
The load run covers a local fixture and cannot establish production capacity.
