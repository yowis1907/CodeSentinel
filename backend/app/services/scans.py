"""Scan creation (API side). The scan itself runs in the worker (scan_runner)."""

import logging
from collections.abc import Callable
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.base import utcnow
from app.ingestion.errors import IngestionError, TransientIngestionError
from app.ingestion.github import GitHubClient
from app.ingestion.url import parse_github_url
from app.models.scan_job import ScanJob, ScanStatus
from app.models.user import User
from app.repositories import repos as repo_repo
from app.repositories import scans as scan_repo

logger = logging.getLogger(__name__)

Dispatcher = Callable[[UUID], None]


class ScanRejectedError(Exception):
    """The request is valid but the repository cannot be scanned."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class InvalidRepositoryError(ScanRejectedError):
    pass


class ActiveScanExistsError(Exception):
    pass


class TooManyActiveScansError(Exception):
    pass


class UpstreamUnavailableError(Exception):
    pass


class AiReviewUnavailableError(Exception):
    """AI review was requested but no provider is configured on this server."""


def create_scan(
    db: Session,
    *,
    user: User,
    repository_url: str,
    github: GitHubClient,
    settings: Settings,
    dispatch: Dispatcher,
    ai_review: bool = False,
    commit_sha: str | None = None,
) -> ScanJob:
    try:
        ref = parse_github_url(repository_url)
    except IngestionError as exc:
        raise InvalidRepositoryError(exc.code) from exc
    if ai_review and not settings.ai_available:
        raise AiReviewUnavailableError

    if scan_repo.count_active_for_user(db, user_id=user.id) >= settings.max_active_scans_per_user:
        raise TooManyActiveScansError

    try:
        meta = github.get_metadata(ref, commit_sha=commit_sha)
    except IngestionError as exc:
        raise ScanRejectedError(exc.code) from exc
    except TransientIngestionError as exc:
        raise UpstreamUnavailableError from exc

    repository = repo_repo.upsert_from_metadata(db, meta)
    try:
        job = scan_repo.create(
            db, user_id=user.id, repository_id=repository.id, commit_sha=meta.commit_sha
        )
        job.ai_enabled = ai_review
        db.commit()
    except IntegrityError as exc:  # partial unique index: same commit already active
        db.rollback()
        raise ActiveScanExistsError from exc

    # Enqueue only after commit, so the worker always finds the row.
    try:
        dispatch(job.id)
    except Exception as exc:
        logger.error("scan dispatch failed", extra={"scan_id": str(job.id)})
        job.status = ScanStatus.FAILED.value
        job.error_code = "queue_unavailable"
        job.finished_at = utcnow()
        db.commit()
        raise UpstreamUnavailableError from exc

    logger.info(
        "scan queued",
        extra={
            "scan_id": str(job.id),
            "user_id": str(user.id),
            "repository": f"{meta.owner}/{meta.name}",
        },
    )
    return job
