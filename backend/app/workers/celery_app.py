"""Celery application (ADR-0003). Job state lives in PostgreSQL, not in Celery."""

import logging

from celery import Celery
from kombu.entity import Exchange, Queue

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.workers.finalize_transport import FINALIZE_QUEUE

settings = get_settings()

celery_app = Celery(
    "codesentinel",
    broker=settings.redis_url.get_secret_value(),
    broker_transport="app.workers.finalize_transport:FinalizeTransport",
)
celery_app.conf.update(
    # Messages carry only a scan ID; JSON only, never pickle.
    task_serializer="json",
    accept_content=["json"],
    result_backend=None,
    task_ignore_result=True,
    # Redeliver if a worker dies mid-task; take one task at a time.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    worker_enable_remote_control=False,
    task_queues=(
        Queue("celery"),  # type: ignore[no-untyped-call]
        Queue(  # type: ignore[no-untyped-call]
            FINALIZE_QUEUE,
            Exchange(FINALIZE_QUEUE),  # type: ignore[no-untyped-call]
            routing_key=FINALIZE_QUEUE,
        ),
    ),
    task_soft_time_limit=settings.scan_soft_time_limit_s,
    task_time_limit=settings.scan_time_limit_s,
    broker_connection_retry_on_startup=True,
    # Visibility timeout must exceed the hard time limit, or Redis redelivers
    # still-running tasks to a second worker.
    broker_transport_options={
        "visibility_timeout": settings.scan_time_limit_s + 300,
        "priority_steps": [0],
    },
    worker_hijack_root_logger=False,
    beat_schedule={
        "expire-pending-accounts": {
            "task": "accounts.expire_pending",
            "schedule": 86400.0,
            "options": {"declare": []},
        },
        "fail-stale-scans": {
            "task": "scans.fail_stale",
            "schedule": 300.0,
            # The worker declares the queue. Beat may only publish to it.
            "options": {"declare": []},
        },
    },
    imports=["app.workers.tasks", "app.workers.account_tasks"],
)

configure_logging(settings.log_level)
# Dependency coordinates are scanner output and must stay out of client logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
