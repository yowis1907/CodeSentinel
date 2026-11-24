"""Scan job data access.

User-facing functions take ``user_id`` and filter by it (T-WEB-1). Functions
without a user parameter are for the worker only and are named ``*_internal``.
"""

import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.scan_job import ACTIVE_STATUSES, ScanJob, ScanStatus


def create(
    db: Session, *, user_id: uuid.UUID, repository_id: uuid.UUID, commit_sha: str
) -> ScanJob:
    job = ScanJob(
        user_id=user_id,
        repository_id=repository_id,
        commit_sha=commit_sha,
        status=ScanStatus.QUEUED.value,
        progress=0,
    )
    db.add(job)
    db.flush()
    return job


def get_for_user(db: Session, *, user_id: uuid.UUID, job_id: uuid.UUID) -> ScanJob | None:
    stmt = select(ScanJob).where(ScanJob.id == job_id, ScanJob.user_id == user_id)
    return db.scalars(stmt).one_or_none()


def list_for_user(
    db: Session, *, user_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[ScanJob], int]:
    base = select(ScanJob).where(ScanJob.user_id == user_id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(
        base.order_by(ScanJob.created_at.desc(), ScanJob.id).limit(limit).offset(offset)
    ).all()
    return list(rows), int(total)


def count_active_for_user(db: Session, *, user_id: uuid.UUID) -> int:
    stmt = select(func.count()).where(
        ScanJob.user_id == user_id, ScanJob.status.in_([s.value for s in ACTIVE_STATUSES])
    )
    return int(db.scalar(stmt) or 0)


# --- worker-only ------------------------------------------------------------


def get_internal(db: Session, job_id: uuid.UUID, *, for_update: bool = False) -> ScanJob | None:
    stmt = select(ScanJob).where(ScanJob.id == job_id)
    if for_update:
        stmt = stmt.with_for_update(of=ScanJob)
    return db.scalars(stmt).one_or_none()


def fail_stale_internal(
    db: Session, *, now: datetime, running_before: datetime, queued_before: datetime
) -> int:
    """Mark jobs whose worker died or whose message was lost as failed."""
    total = 0
    for status, cutoff, column, code in (
        (ScanStatus.RUNNING, running_before, ScanJob.started_at, "worker_lost"),
        (ScanStatus.QUEUED, queued_before, ScanJob.created_at, "queue_timeout"),
    ):
        result = db.execute(
            update(ScanJob)
            .where(ScanJob.status == status.value, column < cutoff)
            .values(status=ScanStatus.FAILED.value, error_code=code, finished_at=now)
        )
        total += int(getattr(result, "rowcount", 0) or 0)
    return total
