"""Shared analyzer plumbing: context, snippet reading, error handling."""

import json
import logging
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.analyzers.models import AnalyzerResult, AnalyzerStatus, NormalizedFinding
from app.analyzers.process import (
    ToolNotFoundError,
    ToolOutputTooLargeError,
    ToolTimeoutError,
    resolve_tool,
    run_tool,
)
from app.core.config import Settings

logger = logging.getLogger(__name__)

MAX_SNIPPET_LINES = 5
MAX_SNIPPET_FILE_BYTES = 2 * 1024 * 1024
_VERSION = re.compile(r"\d+\.\d+(?:\.\d+)?")


class AnalyzerOutputError(Exception):
    """The tool ran but its output could not be parsed."""


@dataclass(frozen=True)
class AnalyzerContext:
    source: Path  # extracted repository root
    settings: Settings
    analyzable_python_files: int


def read_snippet(root: Path, rel_path: str, start: int | None, end: int | None) -> str:
    """Read a few lines of a repository file, staying inside ``root``."""
    if start is None:
        return ""
    path = (root / rel_path).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        return ""
    if path.stat().st_size > MAX_SNIPPET_FILE_BYTES:
        return ""
    last = min(end or start, start + MAX_SNIPPET_LINES - 1)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[start - 1 : last])


def merge_duplicates(findings: list[NormalizedFinding]) -> list[NormalizedFinding]:
    """Collapse findings with the same fingerprint; count them in details["occurrences"]."""
    unique: dict[str, NormalizedFinding] = {}
    for finding in findings:
        fp = finding.fingerprint
        if fp in unique:
            kept = unique[fp]
            kept.details["occurrences"] = int(kept.details.get("occurrences", 1)) + int(
                finding.details.get("occurrences", 1)
            )
        else:
            unique[fp] = finding
    return list(unique.values())


def parse_json(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise AnalyzerOutputError("invalid JSON output") from exc


class Analyzer(ABC):
    name: str
    executable: str
    # Set by analyze() for non-finding outputs (dependency inventory, SBOM).
    artifacts: dict[str, Any]

    def tool_path(self, ctx: AnalyzerContext) -> str:
        extra = (ctx.settings.scanner_bin_dir,) if ctx.settings.scanner_bin_dir else ()
        return resolve_tool(self.executable, extra)

    def version(self, ctx: AnalyzerContext) -> str | None:
        try:
            result = run_tool([self.tool_path(ctx), "--version"], cwd=ctx.source, timeout_s=30)
        except (ToolNotFoundError, ToolTimeoutError, ToolOutputTooLargeError):
            return None
        match = _VERSION.search(result.stdout or result.stderr)
        return match.group(0) if match else None

    def should_skip(self, ctx: AnalyzerContext) -> str | None:
        """Return a reason to skip, or None to run."""
        return None

    @abstractmethod
    def analyze(self, ctx: AnalyzerContext) -> tuple[list[NormalizedFinding], int]:
        """Run the tool. Returns (findings, number of findings dropped as unsafe)."""

    def run(self, ctx: AnalyzerContext) -> AnalyzerResult:
        start = time.monotonic()
        result = AnalyzerResult(name=self.name, status=AnalyzerStatus.OK)
        reason = self.should_skip(ctx)
        if reason:
            result.status, result.error = AnalyzerStatus.SKIPPED, reason
            return result
        result.version = self.version(ctx)
        self.artifacts = {}
        try:
            findings, dropped = self.analyze(ctx)
            result.artifacts = self.artifacts
            # Merge identical findings first, so the cap only ever drops distinct ones.
            findings = merge_duplicates(findings)
            limit = ctx.settings.max_findings_per_analyzer
            if len(findings) > limit:
                dropped += len(findings) - limit
                findings = findings[:limit]
                result.error = f"truncated to {limit} findings"
            result.findings, result.dropped = findings, dropped
        except ToolNotFoundError:
            result.status, result.error = AnalyzerStatus.FAILED, "tool_not_installed"
        except ToolTimeoutError:
            result.status, result.error = AnalyzerStatus.TIMEOUT, "timeout"
        except ToolOutputTooLargeError:
            result.status, result.error = AnalyzerStatus.FAILED, "output_too_large"
        except AnalyzerOutputError:
            result.status, result.error = AnalyzerStatus.FAILED, "invalid_output"
        except Exception:  # an adapter bug must not fail the whole scan
            logger.exception("analyzer crashed", extra={"analyzer": self.name})
            result.status, result.error = AnalyzerStatus.FAILED, "internal_error"
        result.duration_ms = int((time.monotonic() - start) * 1000)
        logger.info(
            "analyzer finished",
            extra={
                "analyzer": self.name,
                "status": result.status.value,
                "findings": len(result.findings),
                "duration_ms": result.duration_ms,
            },
        )
        return result
