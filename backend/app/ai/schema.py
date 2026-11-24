"""Output contract for the AI review. The JSON schema is sent as the structured
output format; the Pydantic model validates the reply again on our side, with
length limits the schema cannot express."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class FindingReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(max_length=10)
    explanation: str = Field(max_length=2000)
    false_positive_likelihood: Literal["low", "medium", "high"]
    suggested_fix: str = Field(max_length=2000)


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_path: str = Field(max_length=1000)
    line: int = Field(ge=1)
    category: Literal["security", "quality"]
    title: str = Field(max_length=200)
    description: str = Field(max_length=2000)


class ReviewOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(max_length=3000)
    finding_reviews: list[FindingReview] = Field(max_length=50)
    observations: list[Observation] = Field(max_length=10)


_STR = {"type": "string"}

OUTPUT_JSON_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "summary": _STR,
        "finding_reviews": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ref": _STR,
                    "explanation": _STR,
                    "false_positive_likelihood": {
                        "type": "string",
                        "enum": ["low", "medium", "high"],
                    },
                    "suggested_fix": _STR,
                },
                "required": ["ref", "explanation", "false_positive_likelihood", "suggested_fix"],
                "additionalProperties": False,
            },
        },
        "observations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "file_path": _STR,
                    "line": {"type": "integer"},
                    "category": {"type": "string", "enum": ["security", "quality"]},
                    "title": _STR,
                    "description": _STR,
                },
                "required": ["file_path", "line", "category", "title", "description"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["summary", "finding_reviews", "observations"],
    "additionalProperties": False,
}
