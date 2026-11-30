# Architecture

> Status: design for Phase 1+. Sections describe planned behavior until the
> corresponding phase is implemented. Decisions are recorded in [adr/](adr/).

## 1. Overview

CodeSentinel is a modular monolith ([ADR-0001](adr/0001-modular-monolith.md)).
One Python codebase supplies the FastAPI API, the trusted Celery worker,
the analyzer launcher, the one-shot analyzer, the OSV updater and the scheduler.
PostgreSQL holds persistent state and Valkey brokers tasks.

```mermaid
flowchart LR
    U[Browser<br/>React SPA] -- HTTPS + session cookie --> WEB[nginx<br/>static UI + /api proxy]
    WEB --> API[FastAPI API]
    API -- SQL --> DB[(PostgreSQL)]
    API -- enqueue job ID --> R[(Valkey broker)]
    R --> W[Celery worker]
    R --> L[Launcher]
    L -- isolated job --> A[Networkless analyzer]
    L -- finalize continuation --> R
    A -- read-only --> OSVDB[(OSV snapshot)]
    W -- read-only --> OSVDB
    UO[OSV database updater] --> OSVDB
    W -- SQL --> DB
    W -- metadata, tarball --> GH[GitHub API / codeload]
    W -- license coordinates --> D[deps.dev]
    UO -- advisory archives --> OSV[OSV storage]
    W -. opt-in, redacted .-> LLM[LLM provider]
```

## 2. Components

| Component | Responsibility | Trust level |
|-----------|----------------|-------------|
| React SPA | UI; no secrets; talks only to the API (ADR-0015) | Untrusted client |
| nginx (`web`) | Serves the built UI, proxies `/api` on the same origin, sets CSP | Trusted |
| FastAPI API | Auth, validation, authorization, enqueueing, reads | Trusted |
| PostgreSQL | Persistent state, integrity constraints | Trusted |
| Valkey | Message broker, rate-limit counters, per-service ACLs | Trusted, no persistent data |
| Celery worker | Ingestion, result and advisory validation, license lookup, scoring and persistence | Trusted code processing untrusted data |
| Launcher | Starts one fixed Docker container per scan | Trusted with Docker API access |
| Analyzer job | Bandit, Gitleaks, Ruff, Syft and offline OSV-Scanner | Untrusted output, no network |
| OSV database updater | Downloads and atomically publishes advisory snapshots | Trusted, no repository access |
| External tools | Pinned subprocesses with bounded resources | Third-party binaries |

## 3. Backend module layout

```
backend/app/
├── api/            # Routers: HTTP in/out only, no business logic
├── core/           # Settings, security primitives, logging, errors
├── db/             # Declarative base, naming convention, engine/session
├── models/         # SQLAlchemy ORM models
├── schemas/        # Pydantic request/response models
├── repositories/   # Data access; ownership filters enforced here
├── services/       # Use cases (start scan, change issue status, ...)
├── ingestion/      # URL parsing, GitHub client, safe download/extract
├── analyzers/      # One adapter per tool -> NormalizedFinding
├── scoring/        # Risk score model
├── reporting/      # JSON and SARIF exporters
├── workers/        # Celery app and task orchestration
└── main.py
```

Dependency rule: `api → services → repositories → models`. Analyzers depend
only on the normalized finding schema, never on the database.

## 4. Scan lifecycle

```mermaid
stateDiagram-v2
    [*] --> queued: POST /scans
    queued --> running: worker picks up
    running --> completed: all analyzers succeeded
    running --> partial: some analyzers failed
    running --> failed: ingestion error / limit / timeout
    queued --> cancelled: user cancels
    completed --> [*]
    partial --> [*]
    failed --> [*]
    cancelled --> [*]
```

## 5. Analysis pipeline

```mermaid
flowchart TD
    A[Validate URL<br/>owner + repo only] --> B[GitHub metadata<br/>pin commit SHA, check limits]
    B --> C[Create scan_jobs row<br/>partial unique index blocks duplicates]
    C --> D[Worker: stream tarball<br/>host allowlist, byte cap]
    D --> E[Safe extract<br/>tarfile data filter, file and size caps]
    E --> F[Publish UUID to launcher]
    F --> G[Analyze in one networkless container<br/>read-only per-job workspace and OSV snapshot]
    G --> H[Write result JSON<br/>launcher removes container and publishes finalize]
    H --> I[Worker: validate results and redact<br/>attach trusted advisories and licenses]
    I --> J{AI opt-in?}
    J -- yes --> K[AI suggestions<br/>redacted, schema-validated]
    J -- no --> L
    K --> L[Score]
    L --> M[Persist in one transaction]
    M --> N[Delete workspace and results]
    G -. lost task .-> P[Reaper fails stale job and removes files]
```

Each analyzer runs independently. A failing analyzer marks the scan `partial`
and is listed in coverage; it never silently disappears.

## 6. Normalized finding model

All analyzers emit the same structure:

| Field | Notes |
|-------|-------|
| `category` | `security`, `secret`, `dependency`, `quality`, `license` |
| `source` | `scanner` or `ai` |
| `tool`, `rule_id` | e.g. `bandit`, `B602` |
| `severity` | `critical`, `high`, `medium`, `low`, `info` |
| `confidence` | `high`, `medium`, `low` |
| `title`, `description`, `remediation` | |
| `file_path`, `line_start`, `line_end` | Relative to repository root |
| `evidence_redacted` | Code excerpt with secrets masked |
| `cwe` | e.g. `CWE-78`, when known |
| `fingerprint` | Stable identity across scans (below) |

**Fingerprint:** `sha256(tool | rule_id | file_path | normalized_snippet)`.
Line numbers are excluded because unrelated edits move them. For secrets the
snippet is replaced by a hash of the secret, so the fingerprint is stable
without storing the value.

**Occurrences vs. tracked issues:** a `finding` is one occurrence in one scan.
A `tracked_issue` is the long-lived identity (per user, repository and
fingerprint) that carries status such as *false positive*. See
[DATABASE_DESIGN.md](DATABASE_DESIGN.md).

## 7. Risk scoring (summary)

Scores range from 0 (lowest risk) to 100 (highest risk). Full model,
constants and calibration: [ADR-0013](adr/0013-risk-scoring-model.md).

- Penalty per finding: `w(severity) × c(confidence) × m(context)`; development
  dependencies and test/example code are discounted.
- Advisories of one package count once; test/example code is capped per category.
- Category risk: `R = 100 × (1 − e^(−P/λ))` with a per-category `λ`.
- Overall: weighted sum (security 0.35, secrets 0.25, dependencies 0.25,
  quality 0.15), floored at 70 for a high-confidence critical finding in
  production code and at 50 for a probable secret in production code.
- Never counted: AI suggestions, license findings, and issues the user marked
  false positive, accepted risk or resolved.
- Coverage does not change the number; it determines the displayed assessment
  (`no_issues_detected`, `no_issues_in_analyzed_files`, `analysis_incomplete`,
  `issues_detected`).

## 7a. Opt-in AI review

Runs in the worker after the analyzers and before results are written, only
for scans created with `ai_review: true`. See
[ADR-0007](adr/0007-ai-analysis-boundary.md) (boundary) and
[ADR-0014](adr/0014-ai-provider-claude.md) (implementation). Output is stored
in `ai_reviews`; observations become `source = "ai"` findings that are never
scored.

## 8. External communication

| Destination | Purpose | Notes |
|-------------|---------|-------|
| `api.github.com` | Metadata, tarball endpoint | Optional token for rate limits; read-only |
| `codeload.github.com` | Tarball download (redirect target) | Only allowed redirect host |
| `osv-vulnerabilities.storage.googleapis.com` | Bulk offline advisory archives | Ecosystem only |
| `api.deps.dev` | License data (worker) | Package names and versions only |
| `api.anthropic.com` | Opt-in AI review (Claude) | Only when the user opts in and a key is configured; ≤ 12 redacted excerpts, never secret/dependency/license findings |

## 9. Deployment

Docker Compose runs `web`, `api`, `worker`, `launcher`, `osv-db`, `beat`, `postgres`
and `valkey`, with a one-shot `migrate` service. Containers run as non-root
with resource limits. Production setup: [DEPLOYMENT.md](DEPLOYMENT.md).
