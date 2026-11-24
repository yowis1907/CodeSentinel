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

- **No security analyzers run yet.** A `completed` scan currently means the
  repository was downloaded, extracted and inventoried; `coverage.analyzers`
  is empty. Analyzers arrive in Phase 3.
- Only the default branch's current commit is scanned.
- Symbolic links inside repositories are skipped, not followed; files reachable
  only through links are not analyzed.
- Dependency, build and VCS directories (`node_modules`, `.venv`, `vendor`,
  `dist`, `build`, ...) are excluded; code placed there is not analyzed.
- The broker does not persist messages. If Valkey restarts, queued jobs are
  marked failed by the reaper after the queue timeout (1 hour).
- Language detection is by file extension only.

## Scope

- Public GitHub repositories only.
- No PDF reports in the MVP (JSON and SARIF only).

## AI

- AI suggestions can be wrong and are never treated as verified findings.
- Prompt injection can influence AI text; it cannot change scores or verified
  findings.

## Security status

- Not independently audited.
