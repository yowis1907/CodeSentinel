"""LLM provider abstraction (ADR-0007). The review logic only sees ``AiClient``."""

import logging
from dataclasses import dataclass
from typing import Protocol

import anthropic

from app.ai.schema import OUTPUT_JSON_SCHEMA
from app.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AiResponse:
    text: str | None  # JSON text, or None if nothing usable came back
    stop_reason: str | None
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


class AiClientError(Exception):
    """Provider unavailable, rejected the request, or returned an error."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class AiClient(Protocol):
    def review(self, *, system: str, user: str) -> AiResponse: ...


class AnthropicAiClient:
    """Claude via the official SDK: no tools, structured JSON output, bounded retries."""

    def __init__(self, settings: Settings) -> None:
        if settings.anthropic_api_key is None:
            raise AiClientError("ai_not_configured")
        self._settings = settings
        # The key is passed explicitly; nothing else in the environment is used.
        self._client = anthropic.Anthropic(
            api_key=settings.anthropic_api_key.get_secret_value(),
            timeout=float(settings.ai_timeout_s),
            max_retries=2,
        )

    def review(self, *, system: str, user: str) -> AiResponse:
        s = self._settings
        try:
            response = self._client.beta.messages.create(
                model=s.ai_model,
                max_tokens=s.ai_max_output_tokens,
                # If the model declines, the API retries on its default fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={
                    "effort": s.ai_effort,
                    "format": {"type": "json_schema", "schema": OUTPUT_JSON_SCHEMA},
                },
            )
        except anthropic.AuthenticationError as exc:
            raise AiClientError("ai_auth_failed") from exc
        except anthropic.RateLimitError as exc:
            raise AiClientError("ai_rate_limited") from exc
        except anthropic.BadRequestError as exc:
            logger.warning("ai request rejected", extra={"error": type(exc).__name__})
            raise AiClientError("ai_bad_request") from exc
        except anthropic.APIStatusError as exc:
            raise AiClientError(f"ai_http_{exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise AiClientError("ai_unreachable") from exc

        text = next((b.text for b in response.content if b.type == "text"), None)
        logger.info(
            "ai review response",
            extra={
                "request_id": response._request_id,
                "stop_reason": response.stop_reason,
                "model": response.model,
            },
        )
        return AiResponse(
            text=text,
            stop_reason=response.stop_reason,
            model=response.model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
