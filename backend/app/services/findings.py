"""Persist analyzer results: deduplicate, link to tracked issues, summarize."""

from collections import Counter
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.analyzers.base import merge_duplicates
from app.analyzers.models import AnalyzerResult, NormalizedFinding
from app.analyzers.redaction import redact_text
from app.models.finding import Finding
from app.models.scan_job import ScanJob
from app.repositories import findings as finding_repo


def update_status(
    db: Session,
    *,
    user_id: UUID,
    scan_id: UUID,
    finding_id: UUID,
    status: str,
    reason: str,
) -> Finding | None:
    finding = finding_repo.update_status(
        db,
        user_id=user_id,
        scan_id=scan_id,
        finding_id=finding_id,
        status=status,
        reason=redact_text(reason),
    )
    if finding is not None:
        db.commit()
    return finding


def deduplicate(results: list[AnalyzerResult]) -> dict[str, NormalizedFinding]:
    """One finding per fingerprint per scan (FR-FND-2). First occurrence wins."""
    merged = merge_duplicates([f for result in results for f in result.findings])
    return {f.fingerprint: f for f in merged}


def persist(db: Session, job: ScanJob, results: list[AnalyzerResult]) -> dict[str, Any]:
    """Write findings in the caller's transaction and return a summary for coverage."""
    unique = deduplicate(results)
    if unique:
        issue_ids = finding_repo.upsert_tracked_issues(
            db,
            user_id=job.user_id,
            repository_id=job.repository_id,
            scan_id=job.id,
            fingerprints=list(unique),
        )
        finding_repo.insert_findings(
            db,
            [
                {
                    "scan_job_id": job.id,
                    "tracked_issue_id": issue_ids[fp],
                    "category": f.category.value,
                    "source": f.source.value,
                    "tool": f.tool,
                    "rule_id": f.rule_id,
                    "severity": f.severity.value,
                    "confidence": f.confidence.value,
                    "title": f.title,
                    "description": f.description,
                    "remediation": f.remediation,
                    "file_path": f.file_path,
                    "line_start": f.line_start,
                    "line_end": f.line_end,
                    "evidence_redacted": f.evidence,
                    "cwe": f.cwe,
                    "details": f.details,
                }
                for fp, f in unique.items()
            ],
        )
    return {
        "total": len(unique),
        "by_severity": dict(Counter(f.severity.value for f in unique.values())),
        "by_category": dict(Counter(f.category.value for f in unique.values())),
    }
