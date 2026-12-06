# ADR-0021: Retire AI review generation

- Status: Accepted
- Date: 2026-12-06
- Supersedes: ADR-0007 and ADR-0014

CodeSentinel will run its scanners without an external model provider. Remove
the Anthropic SDK, settings, worker processing and scan form opt-in. This
eliminates the provider credential and outbound code-excerpt requests.

Retain the database and owner-only API for historical reviews, and keep their
display and JSON export. Historical advice remains unverified and excluded
from scoring. Scan clients may omit the legacy `ai_review` request field or
send `false`. The API rejects `true` with `422 ai_review_unavailable`.
