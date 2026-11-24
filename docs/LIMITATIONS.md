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

- **No rate limiting yet** on login and registration. Planned with Redis in
  Phase 2 (T-WEB-2, T-WEB-7).
- Registration returns 409 for an existing email, which reveals that the
  account exists. Avoiding this needs email verification (T-WEB-8, accepted
  for now).
- No password reset or email verification.

## Scope

- Public GitHub repositories only.
- No PDF reports in the MVP (JSON and SARIF only).

## AI

- AI suggestions can be wrong and are never treated as verified findings.
- Prompt injection can influence AI text; it cannot change scores or verified
  findings.

## Security status

- Not independently audited.
