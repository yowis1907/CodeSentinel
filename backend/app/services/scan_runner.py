"""Worker-side scan pipeline: download -> extract -> inventory -> analyze -> persist.

Plain functions with injected dependencies, so tests can run the full pipeline
without a broker.
"""

import logging
import shutil
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import timedelta
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from app.analyzers.base import Analyzer, AnalyzerContext
from app.analyzers.models import AnalyzerResult, AnalyzerStatus
from app.analyzers.registry import default_analyzers
from app.core.config import Settings
from app.db.base import utcnow
from app.ingestion.errors import IngestionError, TransientIngestionError
from app.ingestion.extract import extract_tarball
from app.ingestion.github import GitHubClient
from app.ingestion.inventory import build_inventory
from app.models.scan_job import ScanJob, ScanStatus
from app.repositories import scans as scan_repo
from app.services import dependencies as dependencies_service
from app.services import findings as findings_service

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], AbstractContextManager[Session]]

COVERAGE_VERSION = 3
_INCOMPLETE = (AnalyzerStatus.FAILED, AnalyzerStatus.TIMEOUT)


class RetryScanError(Exception):
    """Raised for transient errors when the caller may retry the job."""


def _set_progress(db: Session, job: ScanJob, progress: int) -> None:
    job.progress = progress
    db.commit()


def _finish(db: Session, job: ScanJob, *, status: ScanStatus, error_code: str | None) -> None:
    job.status = status.value
    job.error_code = error_code
    job.finished_at = utcnow()
    if status in (ScanStatus.COMPLETED, ScanStatus.PARTIAL):
        job.progress = 100
    db.commit()
    logger.info(
        "scan finished",
        extra={"scan_id": str(job.id), "status": status.value, "error_code": error_code},
    )


def run_scan(
    session_factory: SessionFactory,
    job_id: UUID,
    *,
    github: GitHubClient,
    settings: Settings,
    final_attempt: bool = True,
    analyzers: list[Analyzer] | None = None,
) -> None:
    with session_factory() as db:
        job = scan_repo.get_internal(db, job_id, for_update=True)
        if job is None:
            logger.warning("scan not found", extra={"scan_id": str(job_id)})
            return
        # Idempotency: a redelivered message for a finished job does nothing.
        # RUNNING is accepted so a job whose worker crashed can be resumed.
        if job.status not in (ScanStatus.QUEUED.value, ScanStatus.RUNNING.value):
            return
        job.status = ScanStatus.RUNNING.value
        job.started_at = utcnow()
        job.progress = 5
        db.commit()

        workspace = settings.workspace_root / str(job.id)
        try:
            shutil.rmtree(workspace, ignore_errors=True)
            workspace.mkdir(parents=True)
            _execute(db, job, workspace, github=github, settings=settings, analyzers=analyzers)
        except IngestionError as exc:
            _finish(db, job, status=ScanStatus.FAILED, error_code=exc.code)
        except TransientIngestionError as exc:
            if not final_attempt:
                job.status = ScanStatus.QUEUED.value
                job.progress = 0
                db.commit()
                raise RetryScanError from exc
            _finish(db, job, status=ScanStatus.FAILED, error_code=exc.code)
        except Exception as exc:
            db.rollback()
            code = "timeout" if type(exc).__name__ == "SoftTimeLimitExceeded" else "internal_error"
            logger.exception("scan crashed", extra={"scan_id": str(job.id)})
            _finish(db, job, status=ScanStatus.FAILED, error_code=code)
        finally:
            # Repository content never outlives the job (data retention).
            shutil.rmtree(workspace, ignore_errors=True)


def _execute(
    db: Session,
    job: ScanJob,
    workspace: Path,
    *,
    github: GitHubClient,
    settings: Settings,
    analyzers: list[Analyzer] | None,
) -> None:
    repo = job.repository
    archive = workspace / "repository.tar.gz"
    source = workspace / "src"

    downloaded = github.download_tarball(repo.owner, repo.name, job.commit_sha, archive)
    _set_progress(db, job, 30)

    extraction = extract_tarball(
        archive,
        source,
        max_files=settings.max_extracted_files,
        max_total_bytes=settings.max_extracted_bytes,
    )
    archive.unlink(missing_ok=True)
    _set_progress(db, job, 60)

    inventory = build_inventory(source, max_file_bytes=settings.max_analyzed_file_bytes)
    _set_progress(db, job, 65)

    ctx = AnalyzerContext(
        source=source, settings=settings, analyzable_python_files=inventory.analyzable_files
    )
    results: list[AnalyzerResult] = []
    selected = analyzers if analyzers is not None else default_analyzers()
    for index, analyzer in enumerate(selected, start=1):
        results.append(analyzer.run(ctx))
        _set_progress(db, job, 65 + int(30 * index / max(len(selected), 1)))

    # Findings, coverage and final status are committed together, so a crash
    # never leaves half a result visible (DATABASE_DESIGN.md "Transactions").
    summary = findings_service.persist(db, job, results)
    dependency_summary = dependencies_service.persist(db, job, results)
    incomplete = [r.name for r in results if r.status in _INCOMPLETE]
    job.tool_versions = {r.name: r.version for r in results if r.version}
    job.coverage = {
        "version": COVERAGE_VERSION,
        "download_bytes": downloaded,
        "extraction": extraction.as_dict(),
        "inventory": inventory.as_dict(),
        "analyzers": {r.name: r.coverage_entry() for r in results},
        "incomplete_analyzers": incomplete,
        "findings": summary,
        "dependencies": dependency_summary,
    }
    status = ScanStatus.PARTIAL if incomplete else ScanStatus.COMPLETED
    _finish(db, job, status=status, error_code="analyzer_failed" if incomplete else None)


def fail_stale_scans(db: Session, settings: Settings) -> int:
    """Reaper: fail jobs stuck beyond the hard time limit or never picked up."""
    now = utcnow()
    count = scan_repo.fail_stale_internal(
        db,
        now=now,
        running_before=now - timedelta(seconds=settings.scan_time_limit_s + 60),
        queued_before=now - timedelta(seconds=settings.queued_scan_timeout_s),
    )
    db.commit()
    if count:
        logger.warning("stale scans failed", extra={"count": count})
    return count
