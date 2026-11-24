# ADR-0012: Dependency vulnerabilities via OSV-Scanner, licenses via deps.dev, SBOM via Syft

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

Phase 4 adds a dependency inventory, known-vulnerability detection, license
information and a CycloneDX SBOM (FR-AN-4..7). Constraints from earlier ADRs:
repository code is never installed or executed (ADR-0005), and the scanned
repository must not be able to switch analysis off (ADR-0011).

Packages are never installed, so licenses cannot be read from installed
package metadata, and versions are only exact where a lockfile or `==` pin
exists.

## Options considered

| Need | Options |
|------|---------|
| Vulnerabilities | OSV-Scanner; own OSV API client; pip-audit |
| Licenses | Syft (installed metadata only); PyPI JSON API per package; deps.dev through OSV-Scanner `--licenses` |
| SBOM | Syft; OSV-Scanner CycloneDX output |
| Direct vs. transitive | OSV-Scanner alone; parse manifests ourselves |

## Decision

- **OSV-Scanner** scans lockfiles and requirement files recursively with
  `--all-packages --licenses`, our own empty `--config`, `--no-ignore`, and
  `--no-call-analysis=all` (call analysis can run build scripts).
- **Licenses** come from deps.dev via OSV-Scanner. They are categorized as
  permissive, weak-copyleft, strong-copyleft, network-copyleft or unknown.
  Strong/network copyleft and unknown licenses become `license` findings
  labelled "not legal advice".
- **Syft** produces the CycloneDX JSON SBOM with our own config (offline, no
  repository `.syft.yaml`). CodeSentinel adds deps.dev licenses to components
  that have none, marked with a `codesentinel:license-source` property, and
  strips the worker's workspace path.
- **Direct vs. transitive and pinned vs. unpinned** are decided by parsing
  `requirements*.txt`, `pyproject.toml` (PEP 621, dependency groups, Poetry)
  and `Pipfile` as data. Packages found only in a lockfile are transitive; with
  no manifest in that directory the relationship is unknown.
- One finding per **advisory group** (OSV-Scanner groups aliases such as
  PYSEC/GHSA/CVE). Severity comes from the group's highest CVSS score; without
  a score it is `medium` and the finding says so. Unpinned requirements get
  `low` confidence, because OSV-Scanner assumes the lowest matching version.
- Remediation names the smallest fixed version above the current one, and
  each dependency records the version that clears all of its advisories.

## Rationale

- OSV-Scanner reads all common lockfiles without installing anything and
  groups duplicate advisories; writing our own resolver would duplicate it.
- deps.dev licenses avoid hundreds of PyPI requests per scan and are what
  OSV-Scanner already fetches.
- Syft's SBOM is a widely used, schema-conformant CycloneDX document.

## Consequences

- **Positive:** complete inventory with relationship and pin status; advisories
  deduplicated; SBOM downloadable.
- **Negative:** the worker sends package names and versions (never source
  code) to `api.osv.dev` and `api.deps.dev`. Documented in
  SECURITY_ARCHITECTURE.md.
- **Negative:** scans depend on those services; if they fail, the analyzer is
  `failed` and the scan is `partial`.
- **Negative:** license data is missing for some packages (reported as
  `unknown`), and the categorization is coarse.
- **Follow-up:** other ecosystems (npm, Go) are inventoried by the same tools
  but direct/transitive classification is Python-only for now.
