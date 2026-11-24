# ADR-0013: Transparent, saturating risk score with documented exclusions and floors

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

FR-RISK-1 requires a documented 0–100 score per scan with category
sub-scores; FR-RISK-2 requires the UI to distinguish "no issues", "no issues in
analyzed files" and "analysis incomplete". A score must be explainable in one
paragraph, must not be dominated by noise, and must never imply that a clean
scan means a secure repository.

The first draft of the model (ARCHITECTURE.md, Phase 0) was tested against
real scans before acceptance:

| Repository | Draft score | Why it was wrong |
|------------|-------------|------------------|
| `pallets/itsdangerous` | 70 (critical floor) | All 54 advisories were in development tooling (uv, virtualenv, pytest); the library has no runtime dependencies |
| `PyCQA/bandit` | security 100 | Almost all findings are in deliberately vulnerable `examples/` and tests |

## Decision

Scores run from 0 (lowest risk) to 100 (highest risk).

```
penalty(f)    = w(severity) × c(confidence) × m(context)
w             = critical 10, high 5, medium 2, low 0.5, info 0
c             = high 1.0, medium 0.6, low 0.3
m(context)    = dependency findings: runtime 1.0, unknown 0.5, development 0.2
                other findings in test/example/docs code: 0.25 (not secrets)
P(category)   = Σ penalties, where
                · advisories of one package count once (the highest), since one
                  upgrade usually clears them all
                · test/example/docs code contributes at most λ/2
risk(category)= 100 × (1 − e^(−P/λ))
λ             = security 25, secret 10, dependency 30, quality 100
overall       = 0.35·security + 0.25·secret + 0.25·dependency + 0.15·quality
floors        = overall ≥ 70 if a high-confidence critical finding exists in
                production code (dependencies: runtime scope only);
                overall ≥ 50 if a probable secret (confidence ≥ medium) is in
                production code
```

**Never counted:** AI suggestions; license findings (compliance, not security
risk); findings whose tracked issue is `false_positive`, `accepted_risk` or
`resolved`. Excluded counts are reported per reason.

**Assessment** (shown next to the number):
`analysis_incomplete` if any analyzer failed or timed out;
`issues_detected` if anything was counted; otherwise
`no_issues_in_analyzed_files` if an analyzer was skipped, files were skipped,
or code in a language without security rules is present; otherwise
`no_issues_detected`.

The full breakdown (penalties per category, floors, exclusions, model version)
is stored in `scan_jobs.coverage.risk`.

Dependency **scope** comes from the manifests (ADR-0012): `[project]`
dependencies and extras are runtime; PEP 735 groups, Poetry non-main groups,
Pipfile `dev-packages` and `requirements-{dev,test,lint,docs,...}.txt` are
development; transitive packages of a project that declares no runtime
dependencies are development; other transitive packages are unknown.

## Calibration (real scans, after the changes)

| Repository | Overall | Security | Secrets | Dependencies | Quality |
|------------|---------|----------|---------|--------------|---------|
| `octocat/Hello-World` | 0 (`no_issues_in_analyzed_files`) | 0 | 0 | 0 | 0 |
| `pallets/itsdangerous` | 21.7 | 37.8 | 0 | 30.0 | 6.4 |
| `PyCQA/bandit` | 44.9 | 56.1 | 59.3 | 0 | 69.7 |

## Rationale

- The saturating curve is bounded, monotonic and explainable ("λ is the penalty
  at which a category reaches 63").
- A weighted average alone would hide a single leaked credential; the floors
  make the worst single finding visible.
- Discounts (development scope, test code) are explicit factors, not hidden
  filters, so the same finding is still listed and still counts a little.

## Consequences

- **Positive:** reproducible scores with a stored explanation; user decisions
  (false positive, accepted risk) lower future scores.
- **Negative:** constants are judgment calls calibrated on few repositories;
  they are versioned (`model_version`) and may change.
- **Negative:** path-based test detection can misclassify unusual layouts.
- **Follow-up:** re-calibrate with a larger sample before v1.0; any change
  increments `MODEL_VERSION`.
