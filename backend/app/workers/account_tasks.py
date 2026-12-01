import logging
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.repositories import account_reviews
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="accounts.expire_pending")  # type: ignore[untyped-decorator]
def expire_pending() -> None:
    cutoff = datetime.now(UTC) - timedelta(days=get_settings().pending_registration_ttl_days)
    with get_sessionmaker().begin() as db:
        account_reviews.delete_expired_pending(db, cutoff=cutoff)


@celery_app.task(name="accounts.email_admins")  # type: ignore[untyped-decorator]
def email_admins() -> None:
    settings = get_settings()
    if not settings.smtp_host or not settings.smtp_from:
        return
    with get_sessionmaker()() as db:
        recipients = [admin.email for admin in account_reviews.active_admins(db)]
    for recipient in recipients:
        try:
            message = EmailMessage()
            message["Subject"] = "New CodeSentinel access request"
            message["From"] = settings.smtp_from
            message["To"] = recipient
            link = str(settings.public_base_url).rstrip("/") + "/admin/registrations"
            message.set_content(f"There is a new access request. Review it at {link}")
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                if settings.smtp_user and settings.smtp_password:
                    smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
                smtp.send_message(message)
        except (OSError, ValueError):
            logger.warning("Access request email delivery failed")
