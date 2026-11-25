"""Filesystem protocol between the offline analyzer and the trusted worker."""

import json
import math
import os
import stat
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints

from app.analyzers.base import AnalyzerContext
from app.analyzers.models import (
    AnalyzerResult,
    AnalyzerStatus,
    Category,
    Confidence,
    NormalizedFinding,
    Severity,
    normalize_path,
)
from app.analyzers.redaction import redact_text
from app.analyzers.registry import default_analyzers
from app.core.config import Settings
from app.ingestion.inventory import build_inventory

ToolName = Literal["bandit", "gitleaks", "ruff", "syft"]
OFFLINE_TOOLS: tuple[ToolName, ...] = ("bandit", "gitleaks", "ruff", "syft")
MAX_RESULT_BYTES = 48 * 1024 * 1024
Text = Annotated[str, StringConstraints(strict=True, max_length=4000)]
Count = Annotated[int, Field(strict=True, ge=0, le=2_147_483_647)]


class FindingPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: Literal["bandit", "gitleaks", "ruff"]
    category: Category
    severity: Severity
    confidence: Confidence
    rule_id: Text
    title: Text
    description: Text
    file_path: Text
    line_start: Count | None = None
    line_end: Count | None = None
    evidence: Text = ""
    cwe: Text | None = None
    remediation: Text = ""
    source: Literal["scanner"] = "scanner"
    details: dict[Literal["more_info", "rule_url", "occurrences"], Text | Count] = Field(
        default_factory=dict
    )

    def normalize(self, tool: str) -> NormalizedFinding:
        fields = self.model_dump(exclude={"source"})
        path = normalize_path(self.file_path)
        if self.tool != tool or path is None or ":" in path:
            raise ValueError("invalid finding origin")
        if (
            self.category
            != {
                "bandit": Category.SECURITY,
                "gitleaks": Category.SECRET,
                "ruff": Category.QUALITY,
            }[tool]
        ):
            raise ValueError("invalid finding category")
        for key in ("rule_id", "title", "description", "evidence", "remediation"):
            fields[key] = clean_text(fields[key])
        fields["file_path"] = clean_text(path)
        fields["details"] = {
            key: clean_text(value) if isinstance(value, str) else value
            for key, value in self.details.items()
        }
        return NormalizedFinding(**fields)


class Artifacts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sbom: dict[str, JsonValue] | None = None


class ResultPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ToolName
    status: AnalyzerStatus
    version: Text | None = None
    findings: list[FindingPayload]
    duration_ms: Count
    error: Text | None = None
    dropped: Count
    artifacts: Artifacts

    def normalize(self, tool: str, max_findings: int) -> AnalyzerResult:
        if self.name != tool or len(self.findings) > max_findings:
            raise ValueError("invalid analyzer result")
        sbom = self.artifacts.sbom
        artifacts = {}
        if sbom is not None:
            if tool != "syft" or sbom.get("bomFormat") != "CycloneDX":
                raise ValueError("invalid SBOM")
            components = sbom.get("components", [])
            metadata = sbom.get("metadata", {})
            if not isinstance(components, list) or not isinstance(metadata, dict):
                raise ValueError("invalid SBOM metadata")
            for component in components:
                if not isinstance(component, dict) or not isinstance(
                    component.get("properties", []), list
                ):
                    raise ValueError("invalid SBOM component")
            tools = metadata.get("tools")
            if isinstance(tools, dict) and not isinstance(tools.get("components", []), list):
                raise ValueError("invalid SBOM tools")
            artifacts = {"sbom": clean_json(sbom)}
        return AnalyzerResult(
            name=tool,
            status=self.status,
            version=clean_text(self.version)[:32] if self.version else None,
            findings=[finding.normalize(tool) for finding in self.findings],
            duration_ms=self.duration_ms,
            error="analyzer_error" if self.error else None,
            dropped=self.dropped,
            artifacts=artifacts,
        )


class ResultFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: UUID
    results: dict[ToolName, JsonValue]


def clean_text(value: str) -> str:
    return redact_text(value.replace("\x00", ""))


def clean_json(value: JsonValue) -> JsonValue:
    if isinstance(value, dict):
        return {clean_text(key): clean_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [clean_json(item) for item in value]
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("non-finite JSON number")
    return value


def result_path(settings: Settings, job_id: UUID) -> Path:
    return settings.results_root / f"{job_id}.json"


def read_results(settings: Settings, job_id: UUID) -> list[AnalyzerResult]:
    results: dict[ToolName, JsonValue] = {}
    try:
        # Do not follow links or block opening a FIFO from the untrusted volume.
        path = result_path(settings, job_id)
        if path.is_symlink():
            raise ValueError("invalid result link")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        descriptor = os.open(path, flags | getattr(os, "O_BINARY", 0))
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_RESULT_BYTES:
                raise ValueError("invalid result file")
            raw = stream.read(MAX_RESULT_BYTES + 1)
        if len(raw) > MAX_RESULT_BYTES:
            raise ValueError("oversized result file")
        envelope = ResultFile.model_validate_json(raw)
        if envelope.job_id == job_id:
            results = envelope.results
    except (OSError, ValueError, RecursionError):
        pass

    normalized = []
    for tool in OFFLINE_TOOLS:
        try:
            payload = ResultPayload.model_validate(results.get(tool))
            normalized.append(payload.normalize(tool, settings.max_findings_per_analyzer))
        except (ValueError, RecursionError):
            normalized.append(AnalyzerResult(tool, AnalyzerStatus.FAILED, error="invalid_result"))
    return normalized


def analyze(settings: Settings, job_id: UUID) -> None:
    source = settings.workspace_root / str(job_id) / "src"
    inventory = build_inventory(source, max_file_bytes=settings.max_analyzed_file_bytes)
    context = AnalyzerContext(source, settings, inventory.analyzable_files)
    results = {
        tool.name: asdict(tool.run(context))
        for tool in default_analyzers()
        if tool.name in OFFLINE_TOOLS
    }
    with tempfile.NamedTemporaryFile(
        dir=settings.results_root, prefix=f"{job_id}.", delete=False, mode="w", encoding="utf-8"
    ) as stream:
        temporary = Path(stream.name)
        try:
            json.dump({"job_id": str(job_id), "results": results}, stream)
            stream.close()
            temporary.replace(result_path(settings, job_id))
        finally:
            temporary.unlink(missing_ok=True)
