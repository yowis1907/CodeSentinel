"""Dependency inventory and SBOM reads. Callers must have authorized the scan (T-WEB-1)."""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.dependency import Dependency, DependencyVulnerability, SbomRecord, Vulnerability


@dataclass(frozen=True)
class DependencyFilter:
    vulnerable: bool | None = None
    direct: bool | None = None
    license_categories: tuple[str, ...] = ()
    query: str | None = None


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_for_scan(
    db: Session, *, scan_id: uuid.UUID, flt: DependencyFilter, limit: int, offset: int
) -> tuple[list[Dependency], int]:
    stmt = select(Dependency).where(Dependency.scan_job_id == scan_id)
    if flt.vulnerable is True:
        stmt = stmt.where(Dependency.vulnerability_count > 0)
    elif flt.vulnerable is False:
        stmt = stmt.where(Dependency.vulnerability_count == 0)
    if flt.direct is not None:
        stmt = stmt.where(Dependency.is_direct.is_(flt.direct))
    if flt.license_categories:
        stmt = stmt.where(Dependency.license_category.in_(flt.license_categories))
    if flt.query:
        pattern = f"%{_escape_like(flt.query)}%"
        stmt = stmt.where(
            or_(
                Dependency.name.ilike(pattern, escape="\\"),
                Dependency.manifest_path.ilike(pattern, escape="\\"),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(
            Dependency.vulnerability_count.desc(), Dependency.name, Dependency.manifest_path
        )
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), int(total)


@dataclass(frozen=True)
class DependencySummary:
    total: int
    vulnerable: int
    unpinned: int
    direct: int


def summary_for_scan(db: Session, *, scan_id: uuid.UUID) -> DependencySummary:
    """Whole-scan totals, independent of list filters and paging."""
    row = db.execute(
        select(
            func.count(),
            func.count().filter(Dependency.vulnerability_count > 0),
            func.count().filter(Dependency.is_pinned.is_(False)),
            func.count().filter(Dependency.is_direct.is_(True)),
        ).where(Dependency.scan_job_id == scan_id)
    ).one()
    return DependencySummary(*(int(v or 0) for v in row))


def vulnerabilities_for(
    db: Session, dependency_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[tuple[Vulnerability, DependencyVulnerability]]]:
    if not dependency_ids:
        return {}
    rows = db.execute(
        select(DependencyVulnerability, Vulnerability)
        .join(Vulnerability, Vulnerability.id == DependencyVulnerability.vulnerability_id)
        .where(DependencyVulnerability.dependency_id.in_(dependency_ids))
        .order_by(Vulnerability.osv_id)
    ).all()
    out: dict[uuid.UUID, list[tuple[Vulnerability, DependencyVulnerability]]] = {}
    for link, vuln in rows:
        out.setdefault(link.dependency_id, []).append((vuln, link))
    return out


def get_sbom(db: Session, *, scan_id: uuid.UUID) -> SbomRecord | None:
    return db.scalars(
        select(SbomRecord).where(
            SbomRecord.scan_job_id == scan_id, SbomRecord.format == "cyclonedx-json"
        )
    ).one_or_none()
