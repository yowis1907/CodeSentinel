import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models.finding import Finding


class FindingStatusUpdate(BaseModel):
    status: Literal["open", "resolved", "false_positive", "accepted_risk"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class FindingStatusHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    old_status: str
    new_status: str
    reason: str
    created_at: datetime


class FindingOut(BaseModel):
    id: uuid.UUID
    tracked_issue_id: uuid.UUID
    status: str
    category: str
    source: str
    tool: str
    rule_id: str
    severity: str
    confidence: str
    title: str
    description: str
    remediation: str
    file_path: str
    line_start: int | None
    line_end: int | None
    evidence: str
    cwe: str | None
    details: dict[str, Any]
    created_at: datetime

    @classmethod
    def from_row(cls, finding: Finding, status: str) -> "FindingOut":
        return cls(
            id=finding.id,
            tracked_issue_id=finding.tracked_issue_id,
            status=status,
            category=finding.category,
            source=finding.source,
            tool=finding.tool,
            rule_id=finding.rule_id,
            severity=finding.severity,
            confidence=finding.confidence,
            title=finding.title,
            description=finding.description,
            remediation=finding.remediation,
            file_path=finding.file_path,
            line_start=finding.line_start,
            line_end=finding.line_end,
            evidence=finding.evidence_redacted,
            cwe=finding.cwe,
            details=finding.details,
            created_at=finding.created_at,
        )


class FindingPage(BaseModel):
    items: list[FindingOut]
    total: int
    limit: int
    offset: int
    counts: dict[str, dict[str, int]]


class FindingGroupOut(BaseModel):
    key: str
    count: int
    max_severity: str


class FindingGroupPage(BaseModel):
    by: str
    items: list[FindingGroupOut]
    # Number of groups; ``items`` is capped by ``limit``.
    total: int
