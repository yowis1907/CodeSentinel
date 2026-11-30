"""Strict dependency coordinates crossing the analyzer boundary."""

import re
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.analyzers.models import normalize_path
from app.analyzers.osv_database import ID_PATTERN, Ecosystem
from app.analyzers.redaction import redact_text

NAME_PATTERNS = {
    "PyPI": r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?",
    "npm": r"(?:@[a-z0-9_][a-z0-9._-]*/)?[a-z0-9_][a-z0-9._-]*",
}
VERSION_PATTERN = r"[0-9][A-Za-z0-9.+!_-]*"
AdvisoryID = Annotated[str, StringConstraints(strict=True, pattern=f"^{ID_PATTERN}$")]


class DependencyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    ecosystem: Ecosystem
    name: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    version: Annotated[str, StringConstraints(min_length=1, max_length=100)] | None
    manifest_path: Annotated[str, StringConstraints(min_length=1, max_length=1000)]
    is_direct: bool | None
    scope: Literal["runtime", "development", "unknown"]
    is_pinned: bool
    vulnerability_ids: Annotated[list[AdvisoryID], Field(max_length=200)]

    @field_validator("manifest_path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        path = normalize_path(value)
        if path is None or ":" in path:
            raise ValueError("invalid manifest path")
        return path

    @model_validator(mode="after")
    def validate_coordinates(self) -> "DependencyPayload":
        if not re.fullmatch(NAME_PATTERNS[self.ecosystem], self.name):
            raise ValueError("invalid package name")
        if self.version is not None and not re.fullmatch(VERSION_PATTERN, self.version):
            raise ValueError("invalid package version")
        version = self.version or ""
        if redact_text(self.name) != self.name or redact_text(version) != version:
            raise ValueError("invalid package coordinate")
        if any(not re.fullmatch(ID_PATTERN, item) for item in self.vulnerability_ids):
            raise ValueError("invalid advisory id")
        return self
