import uuid
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin

AI_STATUSES = ("ok", "skipped", "refused", "truncated", "invalid_output", "error")


class AiReview(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Opt-in AI review of one scan (ADR-0007). Advisory only; never scored."""

    __tablename__ = "ai_reviews"

    scan_job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scan_jobs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    error: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(64))
    prompt_version: Mapped[int] = mapped_column(Integer, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    # [{"finding_id", "explanation", "false_positive_likelihood", "suggested_fix"}]
    reviews: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    findings_sent: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    dropped: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    __table_args__ = (
        CheckConstraint(
            "status IN (" + ", ".join(f"'{s}'" for s in AI_STATUSES) + ")", name="status_valid"
        ),
    )
