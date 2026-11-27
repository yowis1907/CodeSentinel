"""Builds the owner-scoped overview from repository aggregates."""

import uuid

from sqlalchemy.orm import Session

from app.models.scan_job import ScanJob
from app.repositories import overview as overview_repo
from app.schemas.overview import (
    ExposureOut,
    LatestScanOut,
    OverviewOut,
    RepositorySummaryOut,
    RiskPointOut,
    ScanTotalsOut,
)


def _latest(job: ScanJob | None) -> LatestScanOut | None:
    if job is None:
        return None
    return LatestScanOut(
        id=job.id,
        status=job.status,
        created_at=job.created_at,
        finished_at=job.finished_at,
        risk=float(job.risk_score) if job.risk_score is not None else None,
        assessment=((job.coverage or {}).get("risk") or {}).get("assessment"),
    )


def build_overview(
    db: Session, *, user_id: uuid.UUID, repository_limit: int, history: int
) -> OverviewOut:
    by_status = overview_repo.status_counts(db, user_id=user_id)
    activity, repositories_total = overview_repo.recent_repositories(
        db, user_id=user_id, limit=repository_limit
    )
    repo_ids = [a.repository.id for a in activity]
    latest = overview_repo.latest_scans(db, user_id=user_id, repository_ids=repo_ids)
    trends = overview_repo.risk_history(
        db, user_id=user_id, repository_ids=repo_ids, per_repository=history
    )
    exposure = overview_repo.current_exposure(db, user_id=user_id)
    return OverviewOut(
        scans=ScanTotalsOut(
            total=sum(by_status.values()),
            active=sum(by_status.get(s, 0) for s in overview_repo.ACTIVE),
            by_status=by_status,
        ),
        repositories_total=repositories_total,
        repositories=[
            RepositorySummaryOut(
                owner=a.repository.owner,
                name=a.repository.name,
                url=f"https://github.com/{a.repository.owner}/{a.repository.name}",
                scan_count=a.scan_count,
                last_scanned_at=a.last_scanned_at,
                latest_scan=_latest(latest.get(a.repository.id)),
                risk_history=[
                    RiskPointOut(scan_id=j.id, created_at=j.created_at, risk=float(j.risk_score))
                    for j in trends.get(a.repository.id, [])
                    if j.risk_score is not None
                ],
            )
            for a in activity
        ],
        exposure=ExposureOut(
            open_findings=sum(exposure.by_severity.values()),
            by_severity=exposure.by_severity,
            by_category=exposure.by_category,
            repositories_considered=exposure.repositories,
        ),
    )
