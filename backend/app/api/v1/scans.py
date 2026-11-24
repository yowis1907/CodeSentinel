import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import (
    AuthDep,
    DbDep,
    DispatcherDep,
    GitHubDep,
    RateLimiterDep,
    SettingsDep,
    enforce_rate_limit,
)
from app.repositories import scans as scan_repo
from app.schemas.scans import ScanCreateRequest, ScanOut, ScanPage
from app.services import scans as scan_service

router = APIRouter(prefix="/scans", tags=["scans"])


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
    try:
        job = scan_service.create_scan(
            db,
            user=auth.user,
            repository_url=body.repository_url,
            github=github,
            settings=settings,
            dispatch=dispatch,
        )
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
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> ScanPage:
    jobs, total = scan_repo.list_for_user(db, user_id=auth.user.id, limit=limit, offset=offset)
    return ScanPage(
        items=[ScanOut.from_job(j) for j in jobs], total=total, limit=limit, offset=offset
    )


@router.get("/{scan_id}")
def get_scan(scan_id: uuid.UUID, auth: AuthDep, db: DbDep) -> ScanOut:
    job = scan_repo.get_for_user(db, user_id=auth.user.id, job_id=scan_id)
    if job is None:  # also for other users' scans (T-WEB-1)
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return ScanOut.from_job(job)
