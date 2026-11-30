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

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import AiClient
from app.ai.review import PROMPT_VERSION, ReviewResult, run_review
from app.analyzers.base import Analyzer, AnalyzerContext
from app.analyzers.isolated import read_results, result_path
from app.analyzers.models import AnalyzerResult, AnalyzerStatus
from app.analyzers.osv_enrichment import enrich_osv
from app.analyzers.registry import default_analyzers
from app.core.config import Settings
from app.db.base import utcnow
from app.ingestion.errors import IngestionError, TransientIngestionError
from app.ingestion.extract import extract_tarball
from app.ingestion.github import GitHubClient
from app.ingestion.inventory import build_inventory
from app.models.ai_review import AiReview
from app.models.finding import Finding, TrackedIssue
from app.models.scan_job import ScanJob, ScanStatus
from app.repositories import scans as scan_repo
from app.services import dependencies as dependencies_service
from app.services import findings as findings_service
from app.services import risk as risk_service

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], AbstractContextManager[Session]]

COVERAGE_VERSION = 4
_INCOMPLETE = (AnalyzerStatus.FAILED, AnalyzerStatus.TIMEOUT)
_INGEST_COMPLETE = 60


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
    ai_client: AiClient | None = None,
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
            _execute(
                db,
                job,
                workspace,
                github=github,
                settings=settings,
                analyzers=analyzers,
                ai_client=ai_client,
            )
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
    ai_client: AiClient | None,
) -> None:
    coverage = _ingest(db, job, workspace, github, settings, report_progress=True)
    source = workspace / "src"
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
    _persist(db, job, source, settings, ai_client, results, coverage, inventory.as_dict())


def _ingest(
    db: Session,
    job: ScanJob,
    workspace: Path,
    github: GitHubClient,
    settings: Settings,
    *,
    report_progress: bool = False,
) -> dict[str, object]:
    repo = job.repository
    archive = workspace / "repository.tar.gz"
    source = workspace / "src"

    downloaded = github.download_tarball(repo.owner, repo.name, job.commit_sha, archive)
    if report_progress:
        _set_progress(db, job, 30)

    extraction = extract_tarball(
        archive,
        source,
        max_files=settings.max_extracted_files,
        max_total_bytes=settings.max_extracted_bytes,
    )
    archive.unlink(missing_ok=True)
    if report_progress:
        _set_progress(db, job, _INGEST_COMPLETE)
    return {"download_bytes": downloaded, "extraction": extraction.as_dict()}


def _persist(
    db: Session,
    job: ScanJob,
    source: Path,
    settings: Settings,
    ai_client: AiClient | None,
    results: list[AnalyzerResult],
    ingestion: dict[str, object],
    inventory: dict[str, object],
) -> None:
    # Review before writing findings. Finalize holds the job lock until persistence
    # so duplicate callbacks cannot race to persist or remove the workspace.
    ai_result = _ai_review(job, results, source, settings, ai_client)
    to_persist = list(results)
    if ai_result is not None and ai_result.observations:
        to_persist.append(
            AnalyzerResult(
                name="ai-review", status=AnalyzerStatus.OK, findings=ai_result.observations
            )
        )

    # Findings, coverage, scores and final status are committed together, so a
    # crash never leaves half a result visible (DATABASE_DESIGN.md "Transactions").
    summary = findings_service.persist(db, job, to_persist)
    dependency_summary = dependencies_service.persist(db, job, results)
    incomplete = [r.name for r in results if r.status in _INCOMPLETE]
    job.tool_versions = {r.name: r.version for r in results if r.version}
    coverage: dict[str, object] = {
        "version": COVERAGE_VERSION,
        **ingestion,
        "inventory": inventory,
        "analyzers": {r.name: r.coverage_entry() for r in results},
        "incomplete_analyzers": incomplete,
        "findings": summary,
        "dependencies": dependency_summary,
    }
    if ai_result is not None:
        coverage["ai_review"] = ai_result.coverage_entry()
        _store_ai_review(db, job, ai_result)
    job.coverage = coverage
    db.flush()
    risk = risk_service.score_job(db, job)
    job.coverage = {**coverage, "risk": risk.as_dict()}
    status = ScanStatus.PARTIAL if incomplete else ScanStatus.COMPLETED
    _finish(db, job, status=status, error_code="analyzer_failed" if incomplete else None)


def _isolated_ingest_complete(job: ScanJob) -> bool:
    # Older workers also reported 60%, but only the isolated ingest
    # commits extraction metadata at that point.
    return (
        job.status == ScanStatus.RUNNING.value
        and job.progress == _INGEST_COMPLETE
        and "extraction" in job.coverage
    )


def ingest_isolated(
    session_factory: SessionFactory,
    job_id: UUID,
    github: GitHubClient,
    settings: Settings,
    *,
    final_attempt: bool,
) -> bool:
    workspace = settings.workspace_root / str(job_id)
    with session_factory() as db:
        job = scan_repo.get_internal(db, job_id, for_update=True)
        if job is None or job.status not in (ScanStatus.QUEUED.value, ScanStatus.RUNNING.value):
            return False
        if _isolated_ingest_complete(job):
            return True  # Redeliver the publication if ingest committed before a broker error.
        try:
            shutil.rmtree(workspace, ignore_errors=True)
            workspace.mkdir(parents=True)
            job.status = ScanStatus.RUNNING.value
            job.started_at = utcnow()
            job.coverage = _ingest(db, job, workspace, github, settings)
            result_path(settings, job_id).parent.mkdir(parents=True, exist_ok=True)
            _set_progress(db, job, _INGEST_COMPLETE)
            return True
        except (IngestionError, TransientIngestionError) as exc:
            shutil.rmtree(workspace, ignore_errors=True)
            if isinstance(exc, TransientIngestionError) and not final_attempt:
                db.rollback()
                raise RetryScanError from exc
            _finish(db, job, status=ScanStatus.FAILED, error_code=exc.code)
        except Exception:
            shutil.rmtree(workspace, ignore_errors=True)
            db.rollback()
            logger.error("isolated ingest crashed", extra={"scan_id": str(job_id)})
            _finish(db, job, status=ScanStatus.FAILED, error_code="internal_error")
        return False


def finalize_isolated(
    session_factory: SessionFactory, job_id: UUID, settings: Settings, ai_client: AiClient | None
) -> None:
    workspace = settings.workspace_root / str(job_id)
    with session_factory() as db:
        job = scan_repo.get_internal(db, job_id, for_update=True)
        if job is None or not _isolated_ingest_complete(job):
            return
        try:
            source = workspace / "src"
            inventory = build_inventory(source, max_file_bytes=settings.max_analyzed_file_bytes)
            results = read_results(settings, job_id)
            database_date = enrich_osv(results, settings.max_findings_per_analyzer)
            _persist(
                db,
                job,
                source,
                settings,
                ai_client,
                results,
                {**(job.coverage or {}), "osv_database_built_at": database_date},
                inventory.as_dict(),
            )
        except Exception:
            db.rollback()
            logger.error("isolated finalize crashed", extra={"scan_id": str(job_id)})
            _finish(db, job, status=ScanStatus.FAILED, error_code="internal_error")
        finally:
            shutil.rmtree(workspace, ignore_errors=True)
            shutil.rmtree(result_path(settings, job_id).parent, ignore_errors=True)


def _remove_result(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("could not remove analyzer result")


def _ai_review(
    job: ScanJob,
    results: list[AnalyzerResult],
    source: Path,
    settings: Settings,
    ai_client: AiClient | None,
) -> ReviewResult | None:
    if not job.ai_enabled:
        return None
    if ai_client is None:
        return ReviewResult(status="error", error="ai_not_configured")
    findings = list(findings_service.deduplicate(results).values())
    try:
        return run_review(findings, source, ai_client, limit=settings.ai_max_findings)
    except Exception:  # the optional AI step must never fail the scan
        logger.exception("ai review crashed", extra={"scan_id": str(job.id)})
        return ReviewResult(status="error", error="internal_error")


def _store_ai_review(db: Session, job: ScanJob, result: ReviewResult) -> None:
    db.flush()
    ids_by_fingerprint = dict(
        db.execute(
            select(TrackedIssue.fingerprint, Finding.id)
            .join(Finding, Finding.tracked_issue_id == TrackedIssue.id)
            .where(Finding.scan_job_id == job.id)
        ).all()
    )
    reviews = [
        {"finding_id": str(ids_by_fingerprint[fp]), **review}
        for fp, review in result.reviews.items()
        if fp in ids_by_fingerprint
    ]
    db.add(
        AiReview(
            scan_job_id=job.id,
            status=result.status,
            error=result.error,
            model=result.model,
            prompt_version=PROMPT_VERSION,
            summary=result.summary,
            reviews=reviews,
            findings_sent=result.candidates,
            dropped=result.dropped,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
        )
    )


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
    if settings.analyzer_mode == "isolated":
        _reap_workspaces(db, settings)
    if count:
        logger.warning("stale scans failed", extra={"count": count})
    return count


def _reap_workspaces(db: Session, settings: Settings) -> None:
    for root in (settings.workspace_root, settings.results_root):
        if not root.is_dir():
            continue
        for entry in root.iterdir():
            try:
                job_id = UUID(entry.name.split(".", 1)[0])
            except ValueError:
                continue
            if str(job_id) != entry.name.split(".", 1)[0]:
                continue
            job = scan_repo.get_internal(db, job_id, for_update=True)
            if job is None or job.status in {
                ScanStatus.COMPLETED.value,
                ScanStatus.PARTIAL.value,
                ScanStatus.FAILED.value,
                ScanStatus.CANCELLED.value,
            }:
                if entry.is_dir() and not entry.is_symlink():
                    shutil.rmtree(entry, ignore_errors=True)
                else:
                    _remove_result(entry)
            db.commit()
