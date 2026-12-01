import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import User


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_by_email(db: Session, email: str, *, lock: bool = False) -> User | None:
    stmt = select(User).where(func.lower(User.email) == normalize_email(email))
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return db.scalars(stmt).one_or_none()


def get_active_by_id(db: Session, user_id: uuid.UUID) -> User | None:
    stmt = select(User).where(
        User.id == user_id, User.is_active.is_(True), User.approval_status == "approved"
    )
    return db.scalars(stmt).one_or_none()


def create(db: Session, *, email: str, password_hash: str) -> User:
    user = User(email=normalize_email(email), password_hash=password_hash)
    db.add(user)
    db.flush()
    return user
