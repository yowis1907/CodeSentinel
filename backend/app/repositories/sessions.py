import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.user_session import UserSession


def get_by_token_hash(db: Session, token_hash: bytes) -> UserSession | None:
    stmt = select(UserSession).where(UserSession.token_hash == token_hash)
    return db.scalars(stmt).one_or_none()


def create(
    db: Session,
    *,
    user_id: uuid.UUID,
    token_hash: bytes,
    csrf_token_hash: bytes,
    expires_at: datetime,
    now: datetime,
) -> UserSession:
    row = UserSession(
        user_id=user_id,
        token_hash=token_hash,
        csrf_token_hash=csrf_token_hash,
        expires_at=expires_at,
        last_seen_at=now,
    )
    db.add(row)
    db.flush()
    return row


def delete_by_id(db: Session, session_id: uuid.UUID) -> None:
    db.execute(delete(UserSession).where(UserSession.id == session_id))


def delete_all_for_user(db: Session, user_id: uuid.UUID) -> None:
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))


def delete_expired(db: Session, now: datetime) -> int:
    result = db.execute(delete(UserSession).where(UserSession.expires_at <= now))
    return int(getattr(result, "rowcount", 0) or 0)
