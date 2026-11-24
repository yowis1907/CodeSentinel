"""The normalized finding model shared by all analyzers (docs/ARCHITECTURE.md section 6)."""

import hashlib
import re
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Any

from app.analyzers.redaction import redact_text


class Category(StrEnum):
    SECURITY = "security"
    SECRET = "secret"  # noqa: S105 - category name, not a credential
    DEPENDENCY = "dependency"
    QUALITY = "quality"
    LICENSE = "license"


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Source(StrEnum):
    SCANNER = "scanner"
    AI = "ai"


class AnalyzerStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"
    TIMEOUT = "timeout"
    SKIPPED = "skipped"


MAX_TITLE = 300
MAX_DESCRIPTION = 4000
MAX_EVIDENCE = 2000
MAX_PATH = 1000
_CWE = re.compile(r"CWE-\d{1,5}")
_WS = re.compile(r"\s+")


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def normalize_path(raw: str, root: str | None = None) -> str | None:
    """Return a safe repository-relative POSIX path, or None if it escapes the root."""
    text = raw.replace("\\", "/")
    if root:
        prefix = root.replace("\\", "/").rstrip("/") + "/"
        if text.startswith(prefix):
            text = text[len(prefix) :]
    text = text.removeprefix("./")
    path = PurePosixPath(text)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        return None
    if any(ord(c) < 0x20 for c in text):
        return None
    return _clip(path.as_posix(), MAX_PATH)


@dataclass
class NormalizedFinding:
    category: Category
    tool: str
    rule_id: str
    severity: Severity
    confidence: Confidence
    title: str
    description: str
    file_path: str
    line_start: int | None = None
    line_end: int | None = None
    evidence: str = ""
    cwe: str | None = None
    remediation: str = ""
    details: dict[str, Any] = field(default_factory=dict)
    source: Source = Source.SCANNER

    def __post_init__(self) -> None:
        # Every text field that can contain repository content is redacted and bounded.
        self.title = _clip(redact_text(self.title), MAX_TITLE)
        self.description = _clip(redact_text(self.description), MAX_DESCRIPTION)
        self.evidence = _clip(redact_text(self.evidence), MAX_EVIDENCE)
        self.remediation = _clip(self.remediation, MAX_DESCRIPTION)
        self.rule_id = _clip(self.rule_id, 100)
        if self.cwe is not None and not _CWE.fullmatch(self.cwe):
            self.cwe = None
        for attr in ("line_start", "line_end"):
            value = getattr(self, attr)
            if value is not None and (not isinstance(value, int) or value < 1):
                setattr(self, attr, None)

    @property
    def fingerprint(self) -> str:
        """Stable identity across scans. Line numbers are excluded: edits move them.

        Evidence is already redacted, so secrets never enter the hash input.
        """
        snippet = _WS.sub(" ", self.evidence).strip()
        anchor = snippet or f"line:{self.line_start}"
        raw = "\x1f".join((self.tool, self.rule_id, self.file_path, anchor))
        return hashlib.sha256(raw.encode()).hexdigest()


@dataclass
class AnalyzerResult:
    name: str
    status: AnalyzerStatus
    version: str | None = None
    findings: list[NormalizedFinding] = field(default_factory=list)
    duration_ms: int = 0
    error: str | None = None
    dropped: int = 0  # findings rejected during normalization (e.g. unsafe paths)
    # Non-finding outputs, e.g. the dependency inventory or the SBOM document.
    artifacts: dict[str, Any] = field(default_factory=dict)

    def coverage_entry(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "version": self.version,
            "findings": len(self.findings),
            "duration_ms": self.duration_ms,
            "error": self.error,
            "dropped": self.dropped,
        }
