from uuid import UUID

from celery import Task

from app.ai.client import AnthropicAiClient
from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.ingestion.github import GitHubClient
from app.services import scan_runner
from app.workers.celery_app import celery_app

MAX_RETRIES = 2
RETRY_DELAY_S = 30


@celery_app.task(bind=True, name="scans.run", max_retries=MAX_RETRIES)  # type: ignore[untyped-decorator]
def run_scan_task(self: Task, job_id: str) -> None:
    settings = get_settings()
    ai_client = AnthropicAiClient(settings) if settings.ai_available else None
    with GitHubClient(settings) as github:
        try:
            scan_runner.run_scan(
                get_sessionmaker(),
                UUID(job_id),
                github=github,
                settings=settings,
                final_attempt=self.request.retries >= MAX_RETRIES,
                ai_client=ai_client,
            )
        except scan_runner.RetryScanError as exc:
            raise self.retry(exc=exc, countdown=RETRY_DELAY_S) from exc


@celery_app.task(name="scans.fail_stale")  # type: ignore[untyped-decorator]
def fail_stale_scans_task() -> int:
    with get_sessionmaker()() as db:
        return scan_runner.fail_stale_scans(db, get_settings())


def enqueue_scan(job_id: UUID) -> None:
    run_scan_task.delay(str(job_id))
