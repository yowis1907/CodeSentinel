import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.repository import Repository


class ScanStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"


ACTIVE_STATUSES = (ScanStatus.QUEUED, ScanStatus.RUNNING)
_STATUS_SQL = ", ".join(f"'{s.value}'" for s in ScanStatus)


class ScanJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One scan of one commit, requested by one user. Holds state and summary results."""

    __tablename__ = "scan_jobs"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repositories.id", ondelete="RESTRICT"), nullable=False
    )
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=ScanStatus.QUEUED.value
    )
    progress: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    error_code: Mapped[str | None] = mapped_column(String(64))
    ai_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    tool_versions: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    coverage: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    risk_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    security_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    secrets_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    dependency_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    quality_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    repository: Mapped[Repository] = relationship(lazy="joined")

    __table_args__ = (
        CheckConstraint(f"status IN ({_STATUS_SQL})", name="status_valid"),
        CheckConstraint("progress BETWEEN 0 AND 100", name="progress_range"),
        CheckConstraint("commit_sha ~ '^[0-9a-f]{40}$'", name="commit_sha_format"),
        Index("ix_scan_jobs_user_id_created_at", "user_id", text("created_at DESC")),
        Index("ix_scan_jobs_repository_id_created_at", "repository_id", text("created_at DESC")),
        Index("ix_scan_jobs_status_started_at", "status", "started_at"),
        # One active scan per user, repository and commit, enforced race-free (ADR-0002).
        Index(
            "uq_scan_jobs_active",
            "user_id",
            "repository_id",
            "commit_sha",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )
