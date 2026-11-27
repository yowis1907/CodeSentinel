"""Finding and tracked-issue data access. Read functions are scoped by user (T-WEB-1)."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from sqlalchemy import Select, func, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.finding import Finding, FindingStatusHistory, TrackedIssue
from app.models.scan_job import ScanJob

BATCH = 500


def upsert_tracked_issues(
    db: Session,
    *,
    user_id: uuid.UUID,
    repository_id: uuid.UUID,
    scan_id: uuid.UUID,
    fingerprints: Sequence[str],
) -> dict[str, uuid.UUID]:
    """Track sightings and reopen resolved issues before the scan is scored."""
    ids: dict[str, uuid.UUID] = {}
    now = utcnow()
    fingerprints = sorted(fingerprints)
    for i in range(0, len(fingerprints), BATCH):
        chunk = fingerprints[i : i + BATCH]
        values = pg_insert(TrackedIssue).values(
            [
                {
                    "id": uuid.uuid4(),
                    "user_id": user_id,
                    "repository_id": repository_id,
                    "fingerprint": fp,
                    "first_seen_scan_id": scan_id,
                    "last_seen_scan_id": scan_id,
                }
                for fp in chunk
            ]
        )
        upsert = values.on_conflict_do_update(
            index_elements=["user_id", "repository_id", "fingerprint"],
            set_={"updated_at": now},
        ).returning(TrackedIssue.fingerprint, TrackedIssue.id)
        batch = {fp: issue_id for fp, issue_id in db.execute(upsert)}
        ids.update(batch)
        reason = f"Reappeared in scan {scan_id}"
        reopened = db.scalars(
            update(TrackedIssue)
            .where(
                TrackedIssue.id.in_(batch.values()),
                TrackedIssue.last_seen_scan_id.is_distinct_from(scan_id),
                TrackedIssue.status == "resolved",
            )
            .values(status="open", status_reason=reason)
            .returning(TrackedIssue.id)
        ).all()
        if reopened:
            created_at = utcnow()
            db.execute(
                insert(FindingStatusHistory),
                [
                    {
                        "tracked_issue_id": issue_id,
                        "actor_user_id": user_id,
                        "old_status": "resolved",
                        "new_status": "open",
                        "reason": reason,
                        "created_at": created_at,
                    }
                    for issue_id in reopened
                ],
            )
        db.execute(
            update(TrackedIssue)
            .where(
                TrackedIssue.id.in_(batch.values()),
                TrackedIssue.last_seen_scan_id.is_distinct_from(scan_id),
            )
            .values(last_seen_scan_id=scan_id)
        )
    return ids


def insert_findings(db: Session, rows: list[dict[str, Any]]) -> None:
    for i in range(0, len(rows), BATCH):
        db.execute(insert(Finding), rows[i : i + BATCH])


@dataclass(frozen=True)
class FindingFilter:
    severities: Sequence[str] = ()
    categories: Sequence[str] = ()
    tools: Sequence[str] = ()
    statuses: Sequence[str] = ()
    file_path: str | None = None
    rule_id: str | None = None
    query: str | None = None


class FindingSort(StrEnum):
    SEVERITY = "severity"
    FILE = "file"
    RULE = "rule"
    TOOL = "tool"
    TITLE = "title"


class FindingGroupBy(StrEnum):
    FILE = "file"
    RULE = "rule"
    TOOL = "tool"
    CATEGORY = "category"


_GROUP_COLUMNS: dict[FindingGroupBy, Any] = {
    FindingGroupBy.FILE: Finding.file_path,
    FindingGroupBy.RULE: Finding.rule_id,
    FindingGroupBy.TOOL: Finding.tool,
    FindingGroupBy.CATEGORY: Finding.category,
}


def _severity_rank() -> Any:
    """1 = critical ... 5 = info; lower is more severe."""
    return func.array_position(
        func.string_to_array("critical,high,medium,low,info", ","), Finding.severity
    )


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _scoped(user_id: uuid.UUID, scan_id: uuid.UUID) -> Select[Finding, str]:
    return (
        select(Finding, TrackedIssue.status)
        .join(ScanJob, ScanJob.id == Finding.scan_job_id)
        .join(TrackedIssue, TrackedIssue.id == Finding.tracked_issue_id)
        .where(ScanJob.id == scan_id, ScanJob.user_id == user_id)
    )


def _filtered(user_id: uuid.UUID, scan_id: uuid.UUID, flt: FindingFilter) -> Select[Finding, str]:
    stmt = _scoped(user_id, scan_id)
    if flt.severities:
        stmt = stmt.where(Finding.severity.in_(flt.severities))
    if flt.categories:
        stmt = stmt.where(Finding.category.in_(flt.categories))
    if flt.tools:
        stmt = stmt.where(Finding.tool.in_(flt.tools))
    if flt.statuses:
        stmt = stmt.where(TrackedIssue.status.in_(flt.statuses))
    if flt.file_path is not None:
        stmt = stmt.where(Finding.file_path == flt.file_path)
    if flt.rule_id is not None:
        stmt = stmt.where(Finding.rule_id == flt.rule_id)
    if flt.query:
        pattern = f"%{_escape_like(flt.query)}%"
        stmt = stmt.where(
            or_(
                Finding.title.ilike(pattern, escape="\\"),
                Finding.file_path.ilike(pattern, escape="\\"),
                Finding.rule_id.ilike(pattern, escape="\\"),
            )
        )
    return stmt


def list_for_scan(
    db: Session,
    *,
    user_id: uuid.UUID,
    scan_id: uuid.UUID,
    flt: FindingFilter,
    limit: int,
    offset: int,
    sort: FindingSort = FindingSort.SEVERITY,
) -> tuple[list[tuple[Finding, str]], int]:
    stmt = _filtered(user_id, scan_id, flt)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rank = _severity_rank()
    # Every order ends with the finding id, so pages are stable across requests.
    order: dict[FindingSort, tuple[Any, ...]] = {
        FindingSort.SEVERITY: (rank, Finding.file_path, Finding.line_start),
        FindingSort.FILE: (Finding.file_path, Finding.line_start, rank),
        FindingSort.RULE: (Finding.rule_id, rank, Finding.file_path),
        FindingSort.TOOL: (Finding.tool, rank, Finding.file_path),
        FindingSort.TITLE: (Finding.title, rank),
    }
    rows = db.execute(stmt.order_by(*order[sort], Finding.id).limit(limit).offset(offset)).all()
    return [(row[0], row[1]) for row in rows], int(total)


@dataclass(frozen=True)
class FindingGroup:
    key: str
    count: int
    max_severity: str


def group_for_scan(
    db: Session,
    *,
    user_id: uuid.UUID,
    scan_id: uuid.UUID,
    flt: FindingFilter,
    by: FindingGroupBy,
    limit: int,
) -> tuple[list[FindingGroup], int]:
    """Group counts across every matching finding, not one page. Most severe groups first."""
    column = _GROUP_COLUMNS[by]
    matching = _filtered(user_id, scan_id, flt).subquery()
    key = matching.c[column.key]
    rank = func.array_position(
        func.string_to_array("critical,high,medium,low,info", ","), matching.c.severity
    )
    grouped = select(key, func.count(), func.min(rank)).group_by(key)
    total = db.scalar(select(func.count()).select_from(grouped.subquery())) or 0
    rows = db.execute(grouped.order_by(func.min(rank), func.count().desc(), key).limit(limit)).all()
    names = ("critical", "high", "medium", "low", "info")
    return [
        FindingGroup(key=str(k), count=int(n), max_severity=names[int(r) - 1]) for k, n, r in rows
    ], int(total)


def get_for_scan(
    db: Session, *, user_id: uuid.UUID, scan_id: uuid.UUID, finding_id: uuid.UUID
) -> tuple[Finding, str] | None:
    row = db.execute(_scoped(user_id, scan_id).where(Finding.id == finding_id)).one_or_none()
    return (row[0], row[1]) if row else None


def update_status(
    db: Session,
    *,
    user_id: uuid.UUID,
    scan_id: uuid.UUID,
    finding_id: uuid.UUID,
    status: str,
    reason: str,
) -> Finding | None:
    row = db.execute(
        select(Finding, TrackedIssue)
        .join(ScanJob, ScanJob.id == Finding.scan_job_id)
        .join(TrackedIssue, TrackedIssue.id == Finding.tracked_issue_id)
        .where(
            Finding.id == finding_id,
            ScanJob.id == scan_id,
            ScanJob.user_id == user_id,
            TrackedIssue.user_id == user_id,
        )
        .with_for_update(of=TrackedIssue)
    ).one_or_none()
    if row is None:
        return None
    finding, issue = row
    if (issue.status, issue.status_reason) == (status, reason):
        return finding
    db.add(
        FindingStatusHistory(
            tracked_issue_id=issue.id,
            actor_user_id=user_id,
            old_status=issue.status,
            new_status=status,
            reason=reason,
            created_at=utcnow(),
        )
    )
    issue.status = status
    issue.status_reason = reason
    return finding


def list_status_history(
    db: Session,
    *,
    user_id: uuid.UUID,
    scan_id: uuid.UUID,
    finding_id: uuid.UUID,
    limit: int,
    offset: int,
) -> Sequence[FindingStatusHistory] | None:
    row = get_for_scan(db, user_id=user_id, scan_id=scan_id, finding_id=finding_id)
    if row is None:
        return None
    return db.scalars(
        select(FindingStatusHistory)
        .where(FindingStatusHistory.tracked_issue_id == row[0].tracked_issue_id)
        .order_by(FindingStatusHistory.created_at.desc(), FindingStatusHistory.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()


def facet_counts(db: Session, *, scan_id: uuid.UUID) -> dict[str, dict[str, int]]:
    """Counts by severity and category. Caller must have authorized the scan."""
    result: dict[str, dict[str, int]] = {}
    for column, key in ((Finding.severity, "severity"), (Finding.category, "category")):
        rows = db.execute(
            select(column, func.count()).where(Finding.scan_job_id == scan_id).group_by(column)
        ).all()
        result[key] = {str(k): int(v) for k, v in rows}
    return result
