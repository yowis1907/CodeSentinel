# ADR-0005: Ingest repositories as GitHub tarballs, never executing their code

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

Users submit public GitHub repository URLs. Repository content is fully
attacker-controlled: file names, sizes, symlinks, archive structure and text.
The ingestion step is the largest attack surface of the system.

## Options considered

1. **`git clone`** of the submitted URL.
2. **Fetch the submitted URL directly** over HTTP.
3. **Resolve owner/name, then download the tarball of a specific commit**
   through the GitHub API.

## Decision

1. Parse the submitted URL strictly; accept only
   `https://github.com/<owner>/<repo>` with GitHub's allowed name characters.
   Only `owner` and `repo` are kept. The submitted URL is never requested.
2. Query `api.github.com` for metadata (visibility, default branch, size) and
   pin the commit SHA.
3. Download the tarball for that SHA as a stream. Redirects are followed only
   to an allowlist (`codeload.github.com`). Download size is capped while
   streaming.
4. Extract with Python's `tarfile` data filter (`filter="data"`), which rejects
   absolute paths, paths escaping the target directory, links pointing
   outside it, and device files. File count and total extracted size are
   capped.
5. Each job uses its own temporary directory, deleted in a `finally` block.
6. Repository code is **never installed, built, imported or executed**.
   Analyzers read files only.

## Rationale

- `git clone` brings submodules (fetching arbitrary URLs), LFS pointers and
  full history, and has a larger parsing surface. History is not needed for
  the MVP.
- Fetching user-supplied URLs is a direct SSRF vector.
- A pinned SHA makes scans reproducible and reports traceable.

## Consequences

- **Positive:** small, testable ingestion surface; reproducible scans.
- **Negative:** no git history, so Gitleaks finds secrets only in the current
  tree, not in past commits. Documented in `LIMITATIONS.md`.
- **Negative:** dependency analysis cannot resolve versions that are not
  pinned in a lockfile, because packages are never installed.
- **Follow-up:** private repositories will use a GitHub App with read-only
  contents permission (separate ADR).
