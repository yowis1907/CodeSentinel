from uuid import UUID

from celery import Task
from kombu.exceptions import OperationalError

from app.ai.client import AnthropicAiClient
from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.ingestion.github import GitHubClient
from app.services import scan_runner
from app.workers.celery_app import celery_app
from app.workers.finalize_transport import FINALIZE_TASK

MAX_RETRIES = 2
RETRY_DELAY_S = 30


@celery_app.task(bind=True, name="scans.run", max_retries=MAX_RETRIES)  # type: ignore[untyped-decorator]
def run_scan_task(self: Task, job_id: str) -> None:
    settings = get_settings()
    ai_client = AnthropicAiClient(settings) if settings.ai_available else None
    with GitHubClient(settings) as github:
        try:
            if settings.analyzer_mode == "isolated":
                ready = scan_runner.ingest_isolated(
                    get_sessionmaker(),
                    UUID(job_id),
                    github,
                    settings,
                    final_attempt=self.request.retries >= MAX_RETRIES,
                )
                if ready:
                    celery_app.send_task("scans.analyze", args=[job_id], queue="analyzer")
                return
            scan_runner.run_scan(
                get_sessionmaker(),
                UUID(job_id),
                github=github,
                settings=settings,
                final_attempt=self.request.retries >= MAX_RETRIES,
                ai_client=ai_client,
            )
        except (scan_runner.RetryScanError, OperationalError) as exc:
            raise self.retry(exc=exc, countdown=RETRY_DELAY_S) from exc


@celery_app.task(name=FINALIZE_TASK)  # type: ignore[untyped-decorator]
def finalize_scan_task(job_id: str) -> None:
    settings = get_settings()
    ai_client = AnthropicAiClient(settings) if settings.ai_available else None
    scan_runner.finalize_isolated(get_sessionmaker(), UUID(job_id), settings, ai_client)


@celery_app.task(name="scans.fail_stale")  # type: ignore[untyped-decorator]
def fail_stale_scans_task() -> int:
    with get_sessionmaker()() as db:
        return scan_runner.fail_stale_scans(db, get_settings())


def enqueue_scan(job_id: UUID) -> None:
    # The worker declares the queue. The API only needs to publish to it.
    run_scan_task.apply_async(args=[str(job_id)], queue="celery", declare=[])
