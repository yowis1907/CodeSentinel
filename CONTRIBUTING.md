# Contributing

## Workflow

1. Create a branch from `main`:
   `feat/<topic>`, `fix/<topic>`, `docs/<topic>`, `chore/<topic>`,
   `test/<topic>`, `ci/<topic>`.
2. Make focused commits (see below).
3. Open a pull request. CI must pass and the PR template must be completed.
4. Merge into `main` after review. `main` is always releasable.

## Commit messages

[Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<optional scope>): <imperative summary, max 72 chars>

<optional body: why the change was made>
```

Types: `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `chore`, `ci`,
`build`, `security`.

Examples:

```
feat(ingestion): reject tarballs above the extracted size limit
fix(api): return 404 instead of 403 for foreign scan IDs
docs(adr): record Celery job state decision
```

Every commit should build and represent one meaningful change.

## Definition of done

- Tests cover the new behavior, including failure and security cases.
- Linters, type checks and tests pass locally and in CI.
- Documentation is updated in the same pull request (API, database design,
  threat model, limitations — whichever is affected).
- Significant design decisions have an ADR in `docs/adr/`.
- `CHANGELOG.md` has an entry under *Unreleased* for user-visible changes.

## Security-sensitive changes

Changes to authentication, authorization, ingestion, subprocess execution,
outbound HTTP, logging of user data or AI prompts must:

- reference the relevant threat IDs from `docs/THREAT_MODEL.md`,
- include negative tests (the attack must fail),
- update the threat model if assumptions change.

Never commit real secrets, even in tests. Use obviously fake values.

## Development setup

See [Running locally](README.md#running-locally). Before pushing:

```powershell
cd backend
uv run ruff check . ; uv run ruff format --check . ; uv run mypy ; uv run pytest
cd ../frontend
npm run lint ; npx tsc -p . ; npm test ; npm run build
```

Frontend rules: render repository content as text only (the linter rejects
`dangerouslySetInnerHTML`), keep every API call in `src/api/`, and give each new
screen tests with mocked HTTP (`src/test/server.ts`).

Schema changes: edit the models, then `uv run alembic revision --autogenerate -m "<summary>"`,
review the generated file, and update `docs/DATABASE_DESIGN.md`.
