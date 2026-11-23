# ADR-0006: MVP scanners are Bandit, Gitleaks, Ruff and OSV-Scanner

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

The MVP analyzes Python repositories. Each integrated tool adds an adapter,
tests, version pinning, container size and maintenance. Tools must run
without executing repository code and must produce machine-readable output.

## Options considered

| Need | Candidates |
|------|------------|
| Python security patterns | Bandit, Semgrep, Opengrep |
| Secrets | Gitleaks, TruffleHog |
| Code quality | Ruff, Pylint |
| Known vulnerable dependencies | OSV-Scanner, pip-audit |
| SBOM | Syft |

## Decision

MVP: **Bandit** (security), **Gitleaks** (secrets), **Ruff** (quality),
**OSV-Scanner** (dependencies). Syft (SBOM) and license analysis follow in
Phase 4. Semgrep is **deferred** pending a license review.

## Rationale

- **Bandit** is Python-specific, maps findings to CWE, and reports severity
  and confidence separately, which fits the finding model directly.
- **Semgrep** overlaps heavily with Bandit for Python. Its engine is open
  source, but the rules in the `semgrep/semgrep-rules` repository are
  published under the *Semgrep Rules License v1.0*, not an OSI license. The
  terms must be reviewed before those rules are used inside a hosted scanning
  service. Alternatives to evaluate in Phase 4: Opengrep (LGPL-2.1 engine fork)
  with permissively licensed or self-written rules.
- **Gitleaks** supports `--redact`, so complete secrets never reach our process
  output or logs.
- **Ruff** is fast, actively maintained and includes McCabe complexity checks.
- **OSV-Scanner** reads lockfiles without installing packages and queries the
  OSV database, which aggregates multiple advisory sources.
- **pip-audit** may install or resolve packages in some modes, which conflicts
  with ADR-0005.

## Consequences

- **Positive:** four focused tools with low overlap; one finding model.
- **Negative:** Python-only security rules in the MVP; no duplicate-code
  detection.
- **Follow-up:** every tool version is pinned in the worker image and recorded
  per scan in `scan_jobs.tool_versions`.
