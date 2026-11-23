# ADR-0008: Use Python 3.13 with uv for reproducible dependency management

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

Builds must be reproducible: the same commit must produce the same dependency
set locally, in CI and in Docker images. Dependency drift is also a
supply-chain risk.

## Options considered

1. `pip` + hand-maintained `requirements.txt`
2. Poetry
3. uv

## Decision

- Python **3.13** in all Docker images and CI.
- **uv** manages dependencies, with `pyproject.toml` as the declaration and a
  committed `uv.lock` as the exact resolution (including hashes).
- CI and Docker install with `uv sync --locked`; a stale lockfile fails the
  build.
- Ruff for linting and formatting, mypy for type checking, pytest for tests.

## Rationale

- uv produces a cross-platform lockfile with hashes and is fast enough to keep
  CI short.
- Poetry would also work; uv was chosen for speed and a simpler toolchain.
- 3.13 is a stable release supported by the core libraries in this stack.

## Consequences

- **Positive:** deterministic installs; hash-verified packages.
- **Negative:** contributors need uv installed (or use Docker).
- **Follow-up:** Dependabot (or Renovate) proposes lockfile updates as pull
  requests that run the full CI.
