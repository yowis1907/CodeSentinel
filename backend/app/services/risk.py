"""Compute and store a scan's risk score from its persisted findings (ADR-0013)."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finding import Finding, TrackedIssue
from app.models.scan_job import ScanJob
from app.scoring.risk import RiskResult, ScoredFinding, score


def score_job(db: Session, job: ScanJob) -> RiskResult:
    """Score using current issue statuses, so false positives marked earlier don't count."""
    rows = db.execute(
        select(
            Finding.category,
            Finding.severity,
            Finding.confidence,
            Finding.file_path,
            Finding.source,
            Finding.details["scope"].astext,
            Finding.details["package"].astext,
            TrackedIssue.status,
        )
        .join(TrackedIssue, TrackedIssue.id == Finding.tracked_issue_id)
        .where(Finding.scan_job_id == job.id)
    ).all()
    result = score(
        (
            ScoredFinding(
                category=r[0],
                severity=r[1],
                confidence=r[2],
                file_path=r[3],
                source=r[4],
                scope=r[5],
                package=r[6],
                status=r[7],
            )
            for r in rows
        ),
        job.coverage,
    )
    job.risk_score = Decimal(str(result.overall))
    job.security_score = Decimal(str(result.categories["security"]))
    job.secrets_score = Decimal(str(result.categories["secret"]))
    job.dependency_score = Decimal(str(result.categories["dependency"]))
    job.quality_score = Decimal(str(result.categories["quality"]))
    return result
