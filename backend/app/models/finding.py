import uuid
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.analyzers.models import Category, Confidence, Severity, Source
from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


def _in(column: str, values: type) -> str:
    return f"{column} IN ({', '.join(repr(v.value) for v in values)})"  # type: ignore[attr-defined]


ISSUE_STATUSES = ("open", "resolved", "false_positive", "accepted_risk")
_ISSUE_STATUS_VALUES = ", ".join(repr(value) for value in ISSUE_STATUSES)


class TrackedIssue(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Long-lived identity of a finding for one user and repository.

    Status (e.g. false positive) lives here so it survives later scans.
    """

    __tablename__ = "tracked_issues"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="open")
    status_reason: Mapped[str | None] = mapped_column(Text)
    first_seen_scan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scan_jobs.id", ondelete="SET NULL"), nullable=True
    )
    last_seen_scan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scan_jobs.id", ondelete="SET NULL"), nullable=True
    )

    __table_args__ = (
        UniqueConstraint("user_id", "repository_id", "fingerprint"),
        CheckConstraint(
            f"status IN ({_ISSUE_STATUS_VALUES})",
            name="status_valid",
        ),
    )


class Finding(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One occurrence of an issue in one scan."""

    __tablename__ = "findings"

    scan_job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scan_jobs.id", ondelete="CASCADE"), nullable=False
    )
    tracked_issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tracked_issues.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False, server_default="scanner")
    tool: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_id: Mapped[str] = mapped_column(String(100), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    remediation: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    file_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    line_start: Mapped[int | None] = mapped_column(Integer)
    line_end: Mapped[int | None] = mapped_column(Integer)
    evidence_redacted: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    cwe: Mapped[str | None] = mapped_column(String(16))
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    __table_args__ = (
        UniqueConstraint("scan_job_id", "tracked_issue_id"),
        Index("ix_findings_scan_job_id_severity", "scan_job_id", "severity"),
        Index("ix_findings_scan_job_id_category", "scan_job_id", "category"),
        Index("ix_findings_tracked_issue_id", "tracked_issue_id"),
        CheckConstraint(_in("category", Category), name="category_valid"),
        CheckConstraint(_in("severity", Severity), name="severity_valid"),
        CheckConstraint(_in("confidence", Confidence), name="confidence_valid"),
        CheckConstraint(_in("source", Source), name="source_valid"),
    )


class FindingStatusHistory(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "finding_status_history"

    tracked_issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tracked_issues.id", ondelete="CASCADE"), index=True
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    old_status: Mapped[str] = mapped_column(String(20))
    new_status: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(f"old_status IN ({_ISSUE_STATUS_VALUES})", name="old_status_valid"),
        CheckConstraint(f"new_status IN ({_ISSUE_STATUS_VALUES})", name="new_status_valid"),
    )
