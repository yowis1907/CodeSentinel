# ADR-0007: AI analysis is opt-in, tool-less, schema-validated and excluded from scoring

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

An LLM can explain findings and point out suspicious code. But repository
content is attacker-controlled and can contain prompt-injection text, LLM
output can be wrong, and sending code to a third party has privacy
implications.

## Decision

1. **Opt-in per scan.** Disabled by default; the data sent is documented.
2. **Minimal input.** Only short, redacted code excerpts around existing
   findings are sent. Findings from the secrets category are **never** sent.
3. **Untrusted content is data.** Repository text is placed in a clearly
   delimited data section; system instructions state that it may contain
   instructions that must be ignored.
4. **No tools.** The model cannot call functions, browse, or execute code.
5. **Structured output.** Responses must validate against a Pydantic schema.
   Invalid output is discarded, not repaired by guessing.
6. **Grounding check.** AI output may only reference file paths and finding IDs
   that exist in the scan; anything else is dropped.
7. **Labeling.** AI output is stored with `source = "ai"` and shown as an
   "AI suggestion", never as a verified finding.
8. **No influence on scores.** AI suggestions do not change the risk score.
9. **Provider abstraction.** The LLM client sits behind an interface so the
   provider can be changed or mocked in tests.

## Rationale

Prompt injection is not a solved problem. The design therefore limits what a
successful injection can achieve: no tools, no score impact, schema-bounded
output, and visible labeling.

## Consequences

- **Positive:** AI value without letting it fabricate verified findings.
- **Negative:** explanations are limited to what fits in small excerpts.
- **Residual risk:** a manipulated explanation could still mislead a reader;
  documented in the threat model.
