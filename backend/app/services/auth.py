"""Registration, login, session validation and logout (ADR-0004)."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from kombu.exceptions import OperationalError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    hash_password,
    hash_token,
    needs_rehash,
    new_token,
    verify_password,
)
from app.models.user import User
from app.models.user_session import UserSession
from app.repositories import account_reviews
from app.repositories import sessions as session_repo
from app.repositories import users as user_repo

logger = logging.getLogger(__name__)

# Avoid a database write on every request; idle expiry is coarse anyway.
LAST_SEEN_WRITE_INTERVAL = timedelta(minutes=5)


def queue_registration_email() -> None:
    from app.workers.account_tasks import email_admins

    try:
        email_admins.apply_async(queue="celery", declare=[], retry=False)
    except (OperationalError, OSError):
        logger.warning("Access request email could not be queued")


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class AccountUnavailableError(Exception):
    pass


@dataclass(frozen=True)
class IssuedSession:
    user: User
    token: str
    csrf_token: str
    expires_at: datetime


def register(db: Session, *, email: str, password: str) -> User:
    if user_repo.get_by_email(db, email) is not None:
        raise EmailAlreadyRegisteredError
    try:
        user = user_repo.create(db, email=email, password_hash=hash_password(password))
        account_reviews.notify_admins(db, owner=user.id)
        db.commit()
    except IntegrityError as exc:  # concurrent registration with the same email
        db.rollback()
        raise EmailAlreadyRegisteredError from exc
    logger.info("user registered", extra={"user_id": str(user.id)})
    return user


def login(
    db: Session, *, email: str, password: str, now: datetime, settings: Settings
) -> IssuedSession:
    user = user_repo.get_by_email(db, email, lock=True)
    # verify_password runs even for unknown emails so timing is uniform (T-WEB-8).
    password_ok = verify_password(user.password_hash if user else None, password)
    if user is None or not password_ok or not user.is_active:
        logger.info("login failed")
        raise InvalidCredentialsError

    if user.approval_status != "approved":
        raise AccountUnavailableError(f"account_{user.approval_status}")

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    token, csrf_token = new_token(), new_token()
    expires_at = now + timedelta(hours=settings.session_absolute_ttl_hours)
    session_repo.create(
        db,
        user_id=user.id,
        token_hash=hash_token(token),
        csrf_token_hash=hash_token(csrf_token),
        expires_at=expires_at,
        now=now,
    )
    db.commit()
    logger.info("login succeeded", extra={"user_id": str(user.id)})
    return IssuedSession(user=user, token=token, csrf_token=csrf_token, expires_at=expires_at)


def authenticate(
    db: Session, *, token: str, now: datetime, settings: Settings
) -> tuple[User, UserSession] | None:
    """Return the user and session for a cookie token, or None if invalid or expired."""
    row = session_repo.get_by_token_hash(db, hash_token(token))
    if row is None:
        return None

    idle_limit = row.last_seen_at + timedelta(minutes=settings.session_idle_ttl_minutes)
    if row.expires_at <= now or idle_limit <= now:
        session_repo.delete_by_id(db, row.id)
        db.commit()
        return None

    user = user_repo.get_active_by_id(db, row.user_id)
    if user is None:
        return None

    if now - row.last_seen_at >= LAST_SEEN_WRITE_INTERVAL:
        row.last_seen_at = now
        db.commit()
    return user, row


def logout(db: Session, session_row: UserSession) -> None:
    session_repo.delete_by_id(db, session_row.id)
    db.commit()


def change_password(db: Session, *, user: User, current: str, new: str) -> None:
    locked = user_repo.get_by_email(db, user.email, lock=True)
    if locked is None or not locked.is_active or not verify_password(locked.password_hash, current):
        raise InvalidCredentialsError
    locked.password_hash = hash_password(new)
    session_repo.delete_all_for_user(db, locked.id)
    db.commit()
