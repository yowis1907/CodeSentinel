# ADR-0011: Analyzers ignore repository-controlled configuration; findings have stable identities

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

Phase 3 integrates Bandit, Ruff and Gitleaks (ADR-0006). Each tool reads
configuration and suppression markers from the project it scans: `# nosec`,
`# noqa`, `.bandit`, `pyproject.toml`, `ruff.toml`, `.gitleaks.toml`,
`.gitleaksignore`. In CodeSentinel the scanned project is untrusted, so its
author could hide findings from us. During implementation a test proved this
was real: Bandit silently applied a `.bandit` file from the scanned repository
and skipped `B602` and `B324`.

Findings also need an identity that survives re-scans, so a status such as
*false positive* is not lost when code moves.

## Decision

**Configuration and suppression**

| Tool | Measure |
|------|---------|
| Bandit | `--ignore-nosec`; our own `-c bandit.yaml` and `--ini bandit.ini` |
| Ruff | `--isolated` (no config files), `--ignore-noqa`, explicit `--select` |
| Gitleaks | our own `--config` (default rules), empty `--gitleaks-ignore-path`, working directory outside the repository, `--redact=100` |

Tools run through one subprocess wrapper: argument lists, no shell, a minimal
environment without application secrets, per-tool timeout with process-group
kill, capped output.

**Finding identity**

- Fingerprint = SHA-256 of `tool | rule_id | file_path | whitespace-normalized
  evidence`. Line numbers are excluded. Evidence is redacted before hashing,
  so secrets never enter the hash input.
- Identical fingerprints within a scan are merged and counted
  (`details.occurrences`) *before* the per-analyzer cap.
- `tracked_issues (user, repository, fingerprint)` carries status across scans;
  `findings` are per-scan occurrences.

## Consequences

- **Positive:** a repository cannot opt out of being analyzed; statuses survive
  code movement; caps never discard distinct findings because of repetition.
- **Negative:** legitimate `# nosec` annotations by honest projects are also
  ignored, so results can be noisier than the project's own CI.
- **Negative:** Gitleaks inline `gitleaks:allow` comments cannot be disabled
  by a flag; a repository can still hide individual lines from Gitleaks
  (documented in LIMITATIONS.md; Bandit `B105`/`B106` partially overlap).
- **Negative:** identical code in the same file with the same rule is one
  issue; editing the flagged line creates a new identity.
