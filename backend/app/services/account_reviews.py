import logging
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_sessionmaker
from app.models.account_review import Notification
from app.models.user import User
from app.repositories import account_reviews as repo

logger = logging.getLogger(__name__)


def check_admin_availability() -> None:
    try:
        with get_sessionmaker()() as db:
            if not repo.has_active_admin(db):
                logger.warning("No active admin. Registrations will remain pending.")
    except SQLAlchemyError:
        logger.warning("Could not check administrator availability")


class RegistrationNotFoundError(Exception):
    pass


class RegistrationDecidedError(Exception):
    pass


class SelfRejectionError(Exception):
    pass


def decide(
    db: Session,
    *,
    owner: User,
    target_id: UUID,
    action: Literal["approve", "reject"],
    reason: str | None,
    now: datetime,
) -> None:
    if action == "reject" and owner.id == target_id:
        raise SelfRejectionError
    target = repo.lock_registration(db, owner=owner, target_id=target_id)
    if target is None:
        raise RegistrationNotFoundError
    if target.approval_status != "pending":
        raise RegistrationDecidedError
    repo.record_decision(db, owner=owner, target=target, action=action, reason=reason, now=now)
    db.commit()


def list_registrations(
    db: Session, *, owner: User, status: str, limit: int, offset: int
) -> list[User]:
    return repo.registrations(db, owner=owner, status=status, limit=limit, offset=offset)


def list_notifications(
    db: Session, *, owner: UUID, limit: int, offset: int
) -> tuple[list[Notification], int]:
    return repo.notifications(db, owner=owner, limit=limit, offset=offset)


def read_notification(db: Session, *, owner: UUID, notification_id: UUID, now: datetime) -> bool:
    found = repo.mark_read(db, owner=owner, notification_id=notification_id, now=now)
    db.commit()
    return found
