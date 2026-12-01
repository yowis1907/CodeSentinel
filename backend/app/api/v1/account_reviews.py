from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import (
    AuthContext,
    AuthDep,
    DbDep,
    RateLimiterDep,
    SettingsDep,
    enforce_rate_limit,
    utcnow,
)
from app.schemas.account_reviews import (
    ApprovalStatus,
    NotificationOut,
    NotificationPage,
    RegistrationOut,
    Rejection,
)
from app.services import account_reviews as service

router = APIRouter()
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100_000)]


def require_admin(auth: AuthDep) -> AuthContext:
    if auth.user.role != "admin":
        raise HTTPException(403, "admin_required")
    return auth


AdminDep = Annotated[AuthContext, Depends(require_admin)]


def review_permission(
    auth: AdminDep, limiter: RateLimiterDep, settings: SettingsDep
) -> AuthContext:
    enforce_rate_limit(limiter, "admin-review", str(auth.user.id), settings.rate_limit_admin_review)
    return auth


ReviewDep = Annotated[AuthContext, Depends(review_permission)]


@router.get("/admin/registrations")
def registrations(
    auth: ReviewDep,
    db: DbDep,
    status: ApprovalStatus = "pending",
    limit: Limit = 25,
    offset: Offset = 0,
) -> list[RegistrationOut]:
    return [
        RegistrationOut.model_validate(row)
        for row in service.list_registrations(
            db, owner=auth.user, status=status, limit=limit, offset=offset
        )
    ]


def decide(
    db: DbDep,
    auth: ReviewDep,
    account_id: UUID,
    action: Literal["approve", "reject"],
    reason: str | None,
) -> None:
    try:
        service.decide(
            db, owner=auth.user, target_id=account_id, action=action, reason=reason, now=utcnow()
        )
    except service.RegistrationNotFoundError as exc:
        raise HTTPException(404, "registration_not_found") from exc
    except service.RegistrationDecidedError as exc:
        raise HTTPException(409, "registration_already_decided") from exc
    except service.SelfRejectionError as exc:
        raise HTTPException(403, "cannot_reject_self") from exc


@router.post("/admin/registrations/{account_id}/approve", status_code=204)
def approve(account_id: UUID, auth: ReviewDep, db: DbDep) -> None:
    decide(db, auth, account_id, "approve", None)


@router.post("/admin/registrations/{account_id}/reject", status_code=204)
def reject(account_id: UUID, body: Rejection, auth: ReviewDep, db: DbDep) -> None:
    decide(db, auth, account_id, "reject", body.reason)


@router.get("/notifications")
def notifications(
    auth: AuthDep, db: DbDep, limit: Limit = 25, offset: Offset = 0
) -> NotificationPage:
    rows, unread = service.list_notifications(db, owner=auth.user.id, limit=limit, offset=offset)
    return NotificationPage(
        items=[NotificationOut.model_validate(row) for row in rows], unread_count=unread
    )


@router.post("/notifications/{notification_id}/read", status_code=204)
def read_notification(notification_id: UUID, auth: AuthDep, db: DbDep) -> None:
    if not service.read_notification(
        db, owner=auth.user.id, notification_id=notification_id, now=utcnow()
    ):
        raise HTTPException(404, "notification_not_found")
