from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models.account_review import AccountReviewEvent, Notification
from app.models.user import User

ACCESS_REQUEST = "access_request"


def active_admins(db: Session) -> list[User]:
    return list(
        db.scalars(
            select(User).where(
                User.role == "admin", User.is_active.is_(True), User.approval_status == "approved"
            )
        )
    )


def has_active_admin(db: Session) -> bool:
    return bool(
        db.scalar(
            select(
                select(User.id)
                .where(
                    User.role == "admin",
                    User.is_active.is_(True),
                    User.approval_status == "approved",
                )
                .exists()
            )
        )
    )


def notify_admins(db: Session, *, owner: UUID) -> None:
    db.add_all(
        Notification(recipient_user_id=admin.id, subject_user_id=owner, kind=ACCESS_REQUEST)
        for admin in active_admins(db)
    )


def registrations(db: Session, *, owner: User, status: str, limit: int, offset: int) -> list[User]:
    if owner.role != "admin":
        raise PermissionError
    stmt = select(User).where(User.approval_status == status)
    return list(
        db.scalars(stmt.order_by(User.created_at.desc(), User.id).limit(limit).offset(offset))
    )


def lock_registration(db: Session, *, owner: User, target_id: UUID) -> User | None:
    if owner.role != "admin":
        raise PermissionError
    stmt = select(User).where(User.id == target_id).with_for_update()
    return db.scalars(stmt.execution_options(populate_existing=True)).one_or_none()


def record_decision(
    db: Session, *, owner: User, target: User, action: str, reason: str | None, now: datetime
) -> None:
    target.approval_status = "approved" if action == "approve" else "rejected"
    db.add(
        AccountReviewEvent(user_id=target.id, actor_admin_id=owner.id, action=action, reason=reason)
    )
    db.execute(
        update(Notification)
        .where(
            Notification.subject_user_id == target.id,
            Notification.kind == ACCESS_REQUEST,
            Notification.read_at.is_(None),
        )
        .values(read_at=now)
    )


def notifications(
    db: Session, *, owner: UUID, limit: int, offset: int
) -> tuple[list[Notification], int]:
    owned = select(Notification).where(Notification.recipient_user_id == owner)
    unread = db.scalar(owned.where(Notification.read_at.is_(None)).with_only_columns(func.count()))
    rows = db.scalars(
        owned.order_by(Notification.created_at.desc(), Notification.id).limit(limit).offset(offset)
    )
    return list(rows), unread or 0


def mark_read(db: Session, *, owner: UUID, notification_id: UUID, now: datetime) -> bool:
    updated = db.execute(
        update(Notification)
        .where(Notification.id == notification_id, Notification.recipient_user_id == owner)
        .values(read_at=func.coalesce(Notification.read_at, now))
        .returning(Notification.id)
    )
    return updated.scalar_one_or_none() is not None


def delete_expired_pending(db: Session, *, cutoff: datetime) -> None:
    db.execute(
        delete(User).where(
            User.role == "user", User.approval_status == "pending", User.created_at < cutoff
        )
    )
