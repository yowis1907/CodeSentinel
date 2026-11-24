import uuid
from typing import Any

from sqlalchemy import (
    Boolean,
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

from app.analyzers.licenses import LicenseCategory
from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin

_LICENSE_SQL = ", ".join(f"'{c.value}'" for c in LicenseCategory)


class Dependency(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One package found in one scan (inventory, FR-AN-4/5/7)."""

    __tablename__ = "dependencies"

    scan_job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scan_jobs.id", ondelete="CASCADE"), nullable=False
    )
    ecosystem: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[str | None] = mapped_column(String(100))
    purl: Mapped[str | None] = mapped_column(String(400))
    is_direct: Mapped[bool | None] = mapped_column(Boolean)
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False)
    scope: Mapped[str] = mapped_column(String(16), nullable=False, server_default="unknown")
    manifest_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    licenses: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    license_category: Mapped[str] = mapped_column(String(20), nullable=False)
    vulnerability_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    recommended_version: Mapped[str | None] = mapped_column(String(100))

    __table_args__ = (
        Index("ix_dependencies_scan_job_id_name", "scan_job_id", "name"),
        CheckConstraint(f"license_category IN ({_LICENSE_SQL})", name="license_category_valid"),
        CheckConstraint("scope IN ('runtime', 'development', 'unknown')", name="scope_valid"),
    )


class Vulnerability(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Shared advisory data from OSV (not user-owned)."""

    __tablename__ = "vulnerabilities"

    osv_id: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    aliases: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    cvss_score: Mapped[str | None] = mapped_column(String(16))


class DependencyVulnerability(Base):
    __tablename__ = "dependency_vulnerabilities"

    dependency_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("dependencies.id", ondelete="CASCADE"), primary_key=True
    )
    vulnerability_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vulnerabilities.id", ondelete="CASCADE"), primary_key=True
    )
    fixed_versions: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    next_safe_version: Mapped[str | None] = mapped_column(String(100))

    __table_args__ = (Index("ix_dependency_vulnerabilities_vulnerability_id", "vulnerability_id"),)


class SbomRecord(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "sbom_records"

    scan_job_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scan_jobs.id", ondelete="CASCADE"), nullable=False
    )
    format: Mapped[str] = mapped_column(String(32), nullable=False)
    spec_version: Mapped[str] = mapped_column(String(16), nullable=False)
    component_count: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    __table_args__ = (UniqueConstraint("scan_job_id", "format"),)
