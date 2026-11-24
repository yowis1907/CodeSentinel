# Known Limitations

This list is kept honest and current. A limitation is removed only when the
fix is implemented and tested.

## Analysis coverage

- **Static analysis has false negatives and false positives.** A scan with no
  findings does not mean a repository is secure.
- **Python only** for security rules and dependency analysis in the MVP.
- **No git history.** Repositories are downloaded as a snapshot of one commit,
  so secrets that exist only in earlier commits are not detected.
- **Unpinned dependencies** (e.g. `requests>=2` without a lockfile) cannot be
  matched to exact versions, because CodeSentinel never installs packages.
  Such dependencies are listed with unknown version and reduced confidence.
- **Transitive dependencies** are visible only when a lockfile is present.
- **Files over the size limit** and binary files are skipped and reported in
  coverage.
- **No duplicate-code detection** in the MVP.

## Authentication (Phase 1)

- Rate limits use fixed windows, so up to twice the limit can pass around a
  window boundary. Per-account login limits can temporarily lock out a victim
  account (ADR-0010).
- Registration returns 409 for an existing email, which reveals that the
  account exists. Avoiding this needs email verification (T-WEB-8, accepted
  for now).
- No password reset or email verification.

## Scanning (Phase 2)

- Only the default branch's current commit is scanned.
- Symbolic links inside repositories are skipped, not followed; files reachable
  only through links are not analyzed.
- Dependency, build and VCS directories (`node_modules`, `.venv`, `vendor`,
  `dist`, `build`, ...) are excluded; code placed there is not analyzed.
- The broker does not persist messages. If Valkey restarts, queued jobs are
  marked failed by the reaper after the queue timeout (1 hour).
- Language detection is by file extension only.

## Analyzers (Phase 3)

- Security rules (Bandit) and quality rules (Ruff) cover **Python only**.
  Secret detection (Gitleaks) covers all text files.
- Repository suppressions (`# nosec`, `# noqa`, tool config files) are
  deliberately ignored, so results can be noisier than a project's own CI.
- Gitleaks honours inline `gitleaks:allow` comments and there is no flag to
  disable that; a repository author can hide individual lines from secret
  detection.
- Secret findings are pattern and entropy based. Test fixtures and example
  values are reported too (confidence `medium`); CodeSentinel does not check
  whether a credential is live.
- Each analyzer keeps at most 2,000 distinct findings per scan (identical
  findings are merged first and counted in `occurrences`); the rest are counted
  in `coverage.analyzers.<name>.dropped`.
- Identical code flagged by the same rule in the same file is one issue.
  Editing a flagged line gives it a new identity, so a previous status such as
  *false positive* does not carry over.
- Files larger than 1 MB are not scanned for secrets.

## Dependencies, SBOM and licenses (Phase 4)

- Dependency analysis needs network access to `api.osv.dev` and
  `api.deps.dev`. If they are unreachable, the OSV-Scanner analyzer fails and
  the scan is `partial`.
- Package names and versions are sent to those services (never source code).
- Unpinned requirements (`flask>=2`) are checked at the lowest matching
  version; results are `low` confidence and may not match what is installed.
- Direct/transitive classification is Python-only (requirements, PEP 621,
  Poetry, Pipfile). `setup.py` is never executed, so dependencies declared only
  there are classified as unknown.
- License data comes from deps.dev and is missing for some packages
  (`unknown`). License categories are a coarse automated classification, not
  legal advice; licenses of the scanned project itself are not evaluated.
- The SBOM reflects what Syft finds in the repository files; it is not an SBOM
  of an installed environment or a built artifact.
- At most 10,000 dependencies are stored per scan.

## Scope

- Public GitHub repositories only.
- No PDF reports in the MVP (JSON and SARIF only).

## AI

- AI suggestions can be wrong and are never treated as verified findings.
- Prompt injection can influence AI text; it cannot change scores or verified
  findings.

## Security status

- Not independently audited.
