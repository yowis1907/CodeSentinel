# ADR-0014: Implement the opt-in AI review with Claude via the Anthropic SDK

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

ADR-0007 fixed the boundary for AI analysis (opt-in, minimal redacted input,
untrusted content as data, no tools, schema-validated output, grounding, never
scored). This ADR records how it is implemented.

## Decision

- **Provider:** Anthropic Claude through the official `anthropic` Python SDK,
  behind an `AiClient` protocol so the provider can be replaced or faked.
- **Model:** `claude-opus-5-5` by default (`CS_AI_MODEL`), effort `high`
  (`CS_AI_EFFORT`); adaptive thinking is on by default for this model.
- **Structured output:** `output_config.format` with a JSON schema; the reply is
  validated again with Pydantic (field lengths, item counts, `extra="forbid"`).
- **Refusals:** server-side fallback (`fallbacks="default"`, beta
  `server-side-fallback-2026-07-01`). A final `refusal`, `max_tokens` or invalid
  JSON discards the whole reply.
- **No tools** are declared; the model can only return text.
- **Input:** at most `CS_AI_MAX_FINDINGS` (default 12) security/quality findings,
  highest severity first, each with ±8 lines (≤ 40 lines) of redacted context.
  Secret, dependency and license findings are never sent.
- **Prompt:** a fixed system prompt states that the `<repository_data>` block is
  untrusted and must never be followed. The block is delimited by a random
  per-request id; copies of the delimiter inside the data are removed.
- **Grounding:** reviews must reference a finding that was sent; observations
  must point to a line inside a sent excerpt. Observations are stored as
  findings with `source = "ai"`, `confidence = low`, `severity = info`,
  `tool = "ai-review"`.
- **Opt-in per scan** (`ai_review: true`); unavailable (422) unless
  `CS_ANTHROPIC_API_KEY` is configured; a separate per-user rate limit
  (default 10/day). The API key is passed explicitly to the client and is never
  given to analyzer subprocesses.
- **Isolation from the scan:** the call runs before results are written (no
  open transaction), and any AI failure is recorded without failing the scan.

## Consequences

- **Positive:** the AI step adds explanations without being able to change
  verified findings or scores.
- **Negative:** excerpts of the scanned code leave the system when a user opts
  in; this is documented in SECURITY_ARCHITECTURE.md.
- **Negative:** cost per AI-enabled scan depends on excerpt size and model;
  token counts are stored per review.
- **Known gap:** the integration was tested with a fake client only; no live
  API key was available during development (LIMITATIONS.md).
