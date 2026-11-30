# ADR-0019 — Scan dependencies against an offline OSV database

- **Status** Accepted
- **Date** 2026-11-30

## Decision

A dedicated updater with outbound HTTPS downloads PyPI and npm archives
from the OSV storage bucket. It stages both archives, checks their ZIP
structure, computes SHA-256 and publishes the completed generation by
atomically replacing its metadata pointer. The updater holds no repository
content. Job containers and the trusted worker see the database read-only.
OSV-Scanner 2.7.1 runs with `--offline` and `--no-resolve` in the job.
A missing or more than three-day-old snapshot fails OSV coverage.

## Result handoff

The existing bounded JSON envelope now requires `schema_version: 2`. The
worker rejects any other version. The worker validates OSV findings with the
same origin and normalization checks as other scanner findings. Only OSV can
supply a dependency artifact. Validated records carry package coordinates,
manifest path, relationship, scope, pinning and advisory IDs. The sandbox
supplies no licenses or authoritative freshness timestamp. The worker reads
freshness and advisory JSON from the trusted snapshot. It computes CVSS
scores from stored vectors using the locked `cvss` library and reads nothing from
the repository to enrich dependencies. It requests licenses by coordinate
from deps.dev with bounded responses, timeouts and an in-memory per-scan
cache. An unavailable license lookup produces unknown licenses and partial
coverage.

## Residual risks

The upstream advisory feed can be incomplete or compromised. HTTPS protects
transport and SHA-256 records the content received. Scoring and exports
depend on the published advisory data and may miss findings. A compromised
sandbox can still omit results from its own scan.
