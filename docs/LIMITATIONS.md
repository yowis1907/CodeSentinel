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
- Registration is open to anyone who can reach the UI. There is no admin role
  or account approval. Restrict access at the TLS proxy for private use
  ([Deployment](DEPLOYMENT.md#first-start)).
- Behind a TLS proxy, per-IP limits need `CS_TRUSTED_PROXY_CIDRS`. Without
  it, all clients share the proxy's address.

## Deployment (Phase 9)

- One host only: no high availability, and Valkey state (queues, rate-limit
  counters) is lost on restart.
- Downgrade migrations are not tested. Rollback means restoring a backup.
- Release signing uses cosign keyless signing. The signature, the image digest
  and the workflow identity, which includes the repository name, are recorded
  in the public Sigstore transparency log.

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
- Each isolated analyzer sees only one job's workspace and results. A
  compromised analyzer can falsify its own results. With rootful Docker,
  a launcher compromise gives host root. Native `CS_ANALYZER_MODE=local`
  is for development and tests.

## Dependencies, SBOM and licenses (Phase 4)

- Isolated dependency analysis uses an offline PyPI and npm OSV snapshot.
  A missing snapshot or one older than three days makes coverage partial.
  Transitive resolution that needs a network is disabled.
- The trusted worker sends only validated package coordinates to deps.dev.
  Lookup failures leave licenses unknown and mark coverage partial.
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

## Web interface (Phase 6)

- Progress updates by polling every 2 seconds, not push.
- The UI needs JavaScript; there is no server-rendered fallback.
- Chromium E2E tests include axe colour contrast checks. Screen-reader and
  cross-browser testing are still pending.
- Browser fixtures simulate GitHub and OSV. Those contracts still need
  separate integration coverage.

## Scope

- Isolated analyzer containers require volume-subpath support in Docker
  Engine 26 or later.
- Production requires HTTPS termination for secure cookies and HSTS.

- Public GitHub repositories only.
- Exact commit scans require a branch tip or a commit in the default branch
  history of the named repository. For a fork PR, use the fork's public URL
  and its branch tip. GitHub-generated PR merge commits may be rejected.
- JSON and SARIF exports are available. PDF is deferred.
- Resolved findings reopen when found again and count in the new scan.
  False positives and accepted risks persist. Stored risk scores are snapshots.
- The GitHub Actions upload step needs a caller-supplied SARIF file for the
  checked-out commit. It does not start scans or fetch reports.

## Risk score (Phase 5)

- The score summarizes what the tools reported; it is not a measure of how
  secure a repository is. A score of 0 never means "secure".
- Constants were calibrated on a handful of repositories (ADR-0013) and are
  judgment calls; they are versioned and may change.
- Test/example code is recognized by path names only.
- Dependency scope is inferred from manifests; transitive packages of projects
  that have runtime dependencies are `unknown` and weighted at half.

## AI

- AI suggestions can be wrong and are never treated as verified findings.
- Prompt injection can influence AI text; it cannot change scores or verified
  findings, and observations must point inside the excerpts that were sent.
- The AI review was developed and tested against a fake model client. It has
  **not been exercised against the live Claude API** in this environment
  because no API key was available.
- Only the highest-severity 12 eligible findings are reviewed per scan.

## Security status

- Not independently audited.
