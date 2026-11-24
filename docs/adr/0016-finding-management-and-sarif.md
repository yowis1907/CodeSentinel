# ADR-0016 — Track finding status across scans and export open findings

- **Status** Accepted
- **Date** 2026-11-25

## Context

A finding is one occurrence in a scan. A tracked issue identifies the same
finding across scans for one owner and repository. Review decisions need to
survive repeated scans without hiding regressions.

## Options considered

1. Store a status separately on each finding occurrence.
2. Store the current status on the tracked issue and keep a change history.

## Decision

Store status and its reason on the tracked issue. Append a history entry with
the previous and new state, actor, reason and timestamp in the same
transaction. The history API is read-only and scoped to the scan owner.

A resolved issue seen in a different scan reopens before scoring. The scan
owner is the actor and the reason names the scan. False positive and accepted
risk decisions persist. Previously stored risk scores stay as snapshots.

SARIF exports only open scanner findings. A reopened issue returns to the
export with its stable fingerprint. The GitHub upload step requires a
completed scan and a matching checkout commit.

## Consequences

Reviewers can handle repeat findings once and still see recurrences of
resolved issues. A current status change can affect SARIF exports for past
scans because those exports read the tracked issue's current state.
