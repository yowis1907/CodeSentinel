"""Owner-scoped aggregates for the overview page. Every query filters by user (T-WEB-1)."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models.finding import Finding, TrackedIssue
from app.models.repository import Repository
from app.models.scan_job import ACTIVE_STATUSES, ScanJob, ScanStatus

FINISHED = (ScanStatus.COMPLETED.value, ScanStatus.PARTIAL.value)
ACTIVE = tuple(s.value for s in ACTIVE_STATUSES)


def status_counts(db: Session, *, user_id: uuid.UUID) -> dict[str, int]:
    rows = db.execute(
        select(ScanJob.status, func.count())
        .where(ScanJob.user_id == user_id)
        .group_by(ScanJob.status)
    ).all()
    return {str(status): int(count) for status, count in rows}


@dataclass(frozen=True)
class RepositoryActivity:
    repository: Repository
    scan_count: int
    last_scanned_at: datetime


def recent_repositories(
    db: Session, *, user_id: uuid.UUID, limit: int
) -> tuple[list[RepositoryActivity], int]:
    """Repositories this user scanned, most recently scanned first."""
    activity = (
        select(
            ScanJob.repository_id,
            func.count().label("scan_count"),
            func.max(ScanJob.created_at).label("last_scanned_at"),
        )
        .where(ScanJob.user_id == user_id)
        .group_by(ScanJob.repository_id)
        .subquery()
    )
    total = db.scalar(select(func.count()).select_from(activity)) or 0
    rows = db.execute(
        select(Repository, activity.c.scan_count, activity.c.last_scanned_at)
        .join(activity, activity.c.repository_id == Repository.id)
        .order_by(activity.c.last_scanned_at.desc(), Repository.id)
        .limit(limit)
    ).all()
    return [RepositoryActivity(repo, int(n), last) for repo, n, last in rows], int(total)


def _ranked(user_id: uuid.UUID, *conditions: Any) -> Any:
    """Scan ids numbered per repository, newest first."""
    return (
        select(
            ScanJob.id,
            func.row_number()
            .over(
                partition_by=ScanJob.repository_id,
                order_by=(ScanJob.created_at.desc(), ScanJob.id.desc()),
            )
            .label("rank"),
        )
        .where(ScanJob.user_id == user_id, *conditions)
        .subquery()
    )


def latest_scans(
    db: Session, *, user_id: uuid.UUID, repository_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, ScanJob]:
    if not repository_ids:
        return {}
    ranked = _ranked(user_id, ScanJob.repository_id.in_(repository_ids))
    jobs = db.scalars(
        select(ScanJob).join(ranked, ranked.c.id == ScanJob.id).where(ranked.c.rank == 1)
    ).all()
    return {job.repository_id: job for job in jobs}


def risk_history(
    db: Session, *, user_id: uuid.UUID, repository_ids: Sequence[uuid.UUID], per_repository: int
) -> dict[uuid.UUID, list[ScanJob]]:
    """The newest scored scans per repository, returned oldest first for charting."""
    if not repository_ids:
        return {}
    ranked = _ranked(
        user_id,
        ScanJob.repository_id.in_(repository_ids),
        ScanJob.status.in_(FINISHED),
        ScanJob.risk_score.is_not(None),
    )
    jobs = db.scalars(
        select(ScanJob)
        .join(ranked, ranked.c.id == ScanJob.id)
        .where(ranked.c.rank <= per_repository)
        .order_by(ScanJob.created_at, ScanJob.id)
    ).all()
    out: dict[uuid.UUID, list[ScanJob]] = {}
    for job in jobs:
        out.setdefault(job.repository_id, []).append(job)
    return out


@dataclass(frozen=True)
class Exposure:
    by_severity: dict[str, int]
    by_category: dict[str, int]
    repositories: int


def current_exposure(db: Session, *, user_id: uuid.UUID) -> Exposure:
    """Open scanner findings in each repository's latest completed or partial scan.

    Older scans are ignored, so a fixed issue stops counting once a newer scan
    no longer reports it. AI observations are not scanner findings.
    """
    ranked = _ranked(user_id, ScanJob.status.in_(FINISHED))
    latest_ids = select(ranked.c.id).where(ranked.c.rank == 1)
    repositories = db.scalar(select(func.count()).select_from(latest_ids.subquery())) or 0

    def counts(column: Any) -> dict[str, int]:
        stmt: Select[Any] = (
            select(column, func.count())
            .join(TrackedIssue, TrackedIssue.id == Finding.tracked_issue_id)
            .where(
                Finding.scan_job_id.in_(latest_ids),
                Finding.source == "scanner",
                TrackedIssue.user_id == user_id,
                TrackedIssue.status == "open",
            )
            .group_by(column)
        )
        return {str(key): int(n) for key, n in db.execute(stmt).all()}

    return Exposure(
        by_severity=counts(Finding.severity),
        by_category=counts(Finding.category),
        repositories=int(repositories),
    )
