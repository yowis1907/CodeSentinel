"""Offline Celery entry point. Imports no database or upstream clients."""

import logging
from uuid import UUID

from celery import Celery
from kombu.entity import Queue

from app.analyzers.isolated import analyze
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.workers.finalize_transport import FINALIZE_QUEUE, FINALIZE_TASK

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)
analyzer_app = Celery("offline-analyzer", broker=settings.redis_url.get_secret_value())
analyzer_app.conf.update(
    result_backend=None,
    task_ignore_result=True,
    task_serializer="json",
    accept_content=["json"],
    task_default_queue="analyzer",
    task_queues=(Queue("analyzer", no_declare=True),),  # type: ignore[no-untyped-call]
    worker_enable_remote_control=False,
    worker_prefetch_multiplier=1,
    worker_hijack_root_logger=False,
    task_soft_time_limit=settings.scan_soft_time_limit_s,
    task_time_limit=settings.scan_time_limit_s,
    # The reaper handles a lost child without giving this identity access to
    # the trusted workers' acknowledgement keys.
    broker_transport_options={"ack_emulation": False, "priority_steps": [0]},
)


@analyzer_app.task(name="scans.analyze")  # type: ignore[untyped-decorator]
def analyze_scan_task(job_id: str) -> None:
    try:
        analyze(settings, UUID(job_id))
    except Exception:
        logger.warning("offline analyzer did not produce results")
    finally:
        # Publish the fixed continuation without carrying analyzer output in the broker.
        analyzer_app.send_task(FINALIZE_TASK, args=[job_id], queue=FINALIZE_QUEUE, declare=[])
