import json
import uuid
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select

from app.analyzers.licenses import LicenseCategory
from app.analyzers.models import Category, Severity
from app.api.deps import (
    AuthDep,
    DbDep,
    DispatcherDep,
    GitHubDep,
    RateLimiterDep,
    SettingsDep,
    enforce_rate_limit,
)
from app.models.ai_review import AiReview
from app.models.scan_job import ScanStatus
from app.reporting.json_report import build_json_report
from app.reporting.sarif import build_sarif
from app.repositories import dependencies as dependency_repo
from app.repositories import findings as finding_repo
from app.repositories import scans as scan_repo
from app.repositories.findings import FindingFilter, FindingGroupBy, FindingSort
from app.repositories.scans import ScanSort
from app.schemas.dependencies import DependencyOut, DependencyPage, DependencySummaryOut
from app.schemas.findings import (
    FindingGroupOut,
    FindingGroupPage,
    FindingOut,
    FindingPage,
    FindingStatusHistoryOut,
    FindingStatusUpdate,
)
from app.schemas.scans import AiReviewOut, ScanCreateRequest, ScanOut, ScanPage
from app.services import findings as finding_service
from app.services import scans as scan_service

router = APIRouter(prefix="/scans", tags=["scans"])


class ToolName(StrEnum):
    BANDIT = "bandit"
    GITLEAKS = "gitleaks"
    RUFF = "ruff"
    OSV_SCANNER = "osv-scanner"


def _require_scan(db: DbDep, auth: AuthDep, scan_id: uuid.UUID) -> None:
    if scan_repo.get_for_user(db, user_id=auth.user.id, job_id=scan_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")  # T-WEB-1


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def create_scan(
    body: ScanCreateRequest,
    auth: AuthDep,
    db: DbDep,
    settings: SettingsDep,
    limiter: RateLimiterDep,
    github: GitHubDep,
    dispatch: DispatcherDep,
) -> ScanOut:
    enforce_rate_limit(
        limiter, "scan-create", str(auth.user.id), settings.rate_limit_scan_create_user
    )
    if body.ai_review and settings.ai_available:
        # AI calls cost money per request: a separate, tighter limit.
        enforce_rate_limit(
            limiter, "ai-review", str(auth.user.id), settings.rate_limit_ai_review_user
        )
    try:
        job = scan_service.create_scan(
            db,
            user=auth.user,
            repository_url=body.repository_url,
            github=github,
            settings=settings,
            dispatch=dispatch,
            ai_review=body.ai_review,
            commit_sha=body.commit_sha,
        )
    except scan_service.AiReviewUnavailableError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "ai_review_unavailable") from exc
    except scan_service.InvalidRepositoryError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, exc.code) from exc
    except scan_service.ScanRejectedError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, exc.code) from exc
    except scan_service.ActiveScanExistsError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "scan_already_active") from exc
    except scan_service.TooManyActiveScansError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too_many_active_scans") from exc
    except scan_service.UpstreamUnavailableError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "upstream_unavailable") from exc
    return ScanOut.from_job(job)


@router.get("")
def list_scans(
    auth: AuthDep,
    db: DbDep,
    q: Annotated[str | None, Query(min_length=1, max_length=140)] = None,
    status: Annotated[list[ScanStatus] | None, Query()] = None,
    sort: ScanSort = ScanSort.NEWEST,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> ScanPage:
    jobs, total = scan_repo.list_for_user(
        db,
        user_id=auth.user.id,
        limit=limit,
        offset=offset,
        query=q,
        statuses=[s.value for s in status or []],
        sort=sort,
    )
    return ScanPage(
        items=[ScanOut.from_job(j) for j in jobs], total=total, limit=limit, offset=offset
    )


@router.get("/{scan_id}")
def get_scan(scan_id: uuid.UUID, auth: AuthDep, db: DbDep) -> ScanOut:
    job = scan_repo.get_for_user(db, user_id=auth.user.id, job_id=scan_id)
    if job is None:  # also for other users' scans (T-WEB-1)
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return ScanOut.from_job(job)


class IssueStatus(StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"
    FALSE_POSITIVE = "false_positive"
    ACCEPTED_RISK = "accepted_risk"


def _finding_filter(
    severity: Annotated[list[Severity] | None, Query()] = None,
    category: Annotated[list[Category] | None, Query()] = None,
    tool: Annotated[list[ToolName] | None, Query()] = None,
    status: Annotated[list[IssueStatus] | None, Query()] = None,
    file: Annotated[str | None, Query(min_length=1, max_length=1000)] = None,
    rule: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    q: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
) -> FindingFilter:
    return FindingFilter(
        severities=[s.value for s in severity or []],
        categories=[c.value for c in category or []],
        tools=[t.value for t in tool or []],
        statuses=[s.value for s in status or []],
        file_path=file,
        rule_id=rule,
        query=q,
    )


FindingFilterDep = Annotated[FindingFilter, Depends(_finding_filter)]


@router.get("/{scan_id}/findings")
def list_findings(
    scan_id: uuid.UUID,
    auth: AuthDep,
    db: DbDep,
    flt: FindingFilterDep,
    sort: FindingSort = FindingSort.SEVERITY,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> FindingPage:
    _require_scan(db, auth, scan_id)
    rows, total = finding_repo.list_for_scan(
        db, user_id=auth.user.id, scan_id=scan_id, flt=flt, limit=limit, offset=offset, sort=sort
    )
    return FindingPage(
        items=[FindingOut.from_row(f, s) for f, s in rows],
        total=total,
        limit=limit,
        offset=offset,
        counts=finding_repo.facet_counts(db, scan_id=scan_id),
    )


@router.get("/{scan_id}/findings/groups")
def group_findings(
    scan_id: uuid.UUID,
    auth: AuthDep,
    db: DbDep,
    flt: FindingFilterDep,
    by: FindingGroupBy,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> FindingGroupPage:
    """Group counts across all matching findings, so grouping does not depend on paging."""
    _require_scan(db, auth, scan_id)
    groups, total = finding_repo.group_for_scan(
        db, user_id=auth.user.id, scan_id=scan_id, flt=flt, by=by, limit=limit
    )
    return FindingGroupPage(
        by=by.value,
        items=[
            FindingGroupOut(key=g.key, count=g.count, max_severity=g.max_severity) for g in groups
        ],
        total=total,
    )


@router.get("/{scan_id}/findings/{finding_id}")
def get_finding(scan_id: uuid.UUID, finding_id: uuid.UUID, auth: AuthDep, db: DbDep) -> FindingOut:
    row = finding_repo.get_for_scan(
        db, user_id=auth.user.id, scan_id=scan_id, finding_id=finding_id
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return FindingOut.from_row(*row)


@router.get("/{scan_id}/findings/{finding_id}/history")
def get_finding_history(
    scan_id: uuid.UUID,
    finding_id: uuid.UUID,
    auth: AuthDep,
    db: DbDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> list[FindingStatusHistoryOut]:
    rows = finding_repo.list_status_history(
        db,
        user_id=auth.user.id,
        scan_id=scan_id,
        finding_id=finding_id,
        limit=limit,
        offset=offset,
    )
    if rows is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return [FindingStatusHistoryOut.model_validate(row) for row in rows]


@router.patch("/{scan_id}/findings/{finding_id}")
def update_finding(
    scan_id: uuid.UUID,
    finding_id: uuid.UUID,
    body: FindingStatusUpdate,
    auth: AuthDep,
    db: DbDep,
    settings: SettingsDep,
    limiter: RateLimiterDep,
) -> FindingOut:
    enforce_rate_limit(
        limiter, "finding-update", str(auth.user.id), settings.rate_limit_finding_update_user
    )
    finding = finding_service.update_status(
        db,
        user_id=auth.user.id,
        scan_id=scan_id,
        finding_id=finding_id,
        status=body.status,
        reason=body.reason,
    )
    if finding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return FindingOut.from_row(finding, body.status)


@router.get("/{scan_id}/dependencies")
def list_dependencies(
    scan_id: uuid.UUID,
    auth: AuthDep,
    db: DbDep,
    vulnerable: bool | None = None,
    direct: bool | None = None,
    license_category: Annotated[list[LicenseCategory] | None, Query()] = None,
    q: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> DependencyPage:
    _require_scan(db, auth, scan_id)
    flt = dependency_repo.DependencyFilter(
        vulnerable=vulnerable,
        direct=direct,
        license_categories=tuple(c.value for c in license_category or []),
        query=q,
    )
    deps, total = dependency_repo.list_for_scan(
        db, scan_id=scan_id, flt=flt, limit=limit, offset=offset
    )
    vulns = dependency_repo.vulnerabilities_for(db, [d.id for d in deps])
    summary = dependency_repo.summary_for_scan(db, scan_id=scan_id)
    return DependencyPage(
        items=[DependencyOut.build(d, vulns.get(d.id, [])) for d in deps],
        summary=DependencySummaryOut(**vars(summary)),
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{scan_id}/sbom",
    responses={200: {"content": {"application/vnd.cyclonedx+json": {}}}},
)
def get_sbom(
    scan_id: uuid.UUID, auth: AuthDep, db: DbDep, settings: SettingsDep, limiter: RateLimiterDep
) -> Response:
    enforce_rate_limit(limiter, "download", str(auth.user.id), settings.rate_limit_download_user)
    _require_scan(db, auth, scan_id)
    record = dependency_repo.get_sbom(db, scan_id=scan_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No SBOM for this scan")
    body = json.dumps(record.content, ensure_ascii=False, indent=2)
    return Response(
        content=body,
        media_type="application/vnd.cyclonedx+json",
        headers={
            "Content-Disposition": f'attachment; filename="sbom-{scan_id}.cdx.json"',
            "X-Content-SHA256": record.sha256,
        },
    )


@router.get("/{scan_id}/ai-review")
def get_ai_review(scan_id: uuid.UUID, auth: AuthDep, db: DbDep) -> AiReviewOut:
    _require_scan(db, auth, scan_id)
    row = db.scalars(select(AiReview).where(AiReview.scan_job_id == scan_id)).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No AI review for this scan")
    return AiReviewOut.from_row(row)


@router.get(
    "/{scan_id}/report",
    responses={200: {"content": {"application/json": {}}}},
)
def get_report(
    scan_id: uuid.UUID, auth: AuthDep, db: DbDep, settings: SettingsDep, limiter: RateLimiterDep
) -> Response:
    enforce_rate_limit(limiter, "download", str(auth.user.id), settings.rate_limit_download_user)
    job = scan_repo.get_for_user(db, user_id=auth.user.id, job_id=scan_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")  # T-WEB-1
    if job.status not in ("completed", "partial"):
        raise HTTPException(status.HTTP_409_CONFLICT, "scan_not_finished")
    body = json.dumps(build_json_report(db, job), ensure_ascii=False, indent=2)
    name = f"codesentinel-{job.repository.owner}-{job.repository.name}-{job.commit_sha[:7]}.json"
    safe_name = "".join(c if c.isalnum() or c in "-._" else "_" for c in name)
    return Response(
        content=body,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.get("/{scan_id}/sarif")
def get_sarif(
    scan_id: uuid.UUID, auth: AuthDep, db: DbDep, settings: SettingsDep, limiter: RateLimiterDep
) -> Response:
    enforce_rate_limit(limiter, "download", str(auth.user.id), settings.rate_limit_download_user)
    job = scan_repo.get_for_user(db, user_id=auth.user.id, job_id=scan_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if job.status not in ("completed", "partial"):
        raise HTTPException(status.HTTP_409_CONFLICT, "scan_not_finished")
    return Response(
        content=json.dumps(build_sarif(db, job), ensure_ascii=False),
        media_type="application/sarif+json",
        headers={"Content-Disposition": f'attachment; filename="codesentinel-{scan_id}.sarif"'},
    )
