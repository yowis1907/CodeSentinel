from contextlib import AbstractContextManager
from io import StringIO
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import cli
from app.core.config import Settings
from app.models.account_review import AccountReviewEvent
from app.models.user_session import UserSession
from app.repositories import account_reviews, users
from app.workers import account_tasks
from tests.integration.helpers import PASSWORD, signup_and_login

ADMIN = "admin@example.com"
APPLICANT = "applicant@example.com"
REVIEW = "/api/v1/admin/registrations"
LOGIN = "/api/v1/auth/login"
REGISTER = "/api/v1/auth/register"
NOTIFICATIONS = "/api/v1/notifications"


def sign_up(client: TestClient, email: str) -> None:
    assert client.post(REGISTER, json={"email": email, "password": PASSWORD}).status_code == 202


def test_registration_review(client: TestClient, db_session: Session) -> None:
    assert client.get(REVIEW).status_code == 401
    assert client.post(f"{REVIEW}/00000000-0000-0000-0000-000000000000/approve").status_code == 401
    csrf = signup_and_login(client, ADMIN)
    headers = {"X-CSRF-Token": csrf}
    admin = users.get_by_email(db_session, ADMIN)
    assert admin is not None
    sign_up(client, APPLICANT)
    assert client.get(REVIEW).status_code == 403
    target = users.get_by_email(db_session, APPLICANT)
    assert target is not None
    path = f"{REVIEW}/{target.id}"
    assert client.post(f"{path}/approve", headers=headers).status_code == 403

    admin.role = "admin"
    db_session.commit()
    second_admin = users.create(db_session, email="admin2@example.com", password_hash="fixture")
    second_admin.role = "admin"
    second_admin.approval_status = "approved"
    db_session.commit()

    approved_email = "approved@example.com"
    sign_up(client, approved_email)
    records = client.get(REVIEW).json()
    assert {row["email"] for row in records} == {APPLICANT, approved_email}

    other = TestClient(client.app, base_url="https://testserver")
    login_body = {"email": APPLICANT, "password": PASSWORD}
    pending = other.post(LOGIN, json=login_body)
    assert pending.status_code == 403
    assert pending.json() == {"detail": "account_pending"}
    assert not pending.cookies
    assert not db_session.scalars(select(UserSession).where(UserSession.user_id == target.id)).all()

    notifications = client.get(NOTIFICATIONS).json()
    assert notifications["unread_count"] == 1
    notification_id = notifications["items"][0]["id"]
    outsider = TestClient(client.app, base_url="https://testserver")
    outsider_csrf = signup_and_login(outsider, "outsider@example.com")
    assert outsider.get(NOTIFICATIONS).json() == {"items": [], "unread_count": 0}
    assert (
        outsider.post(
            f"{NOTIFICATIONS}/{notification_id}/read", headers={"X-CSRF-Token": outsider_csrf}
        ).status_code
        == 404
    )
    assert client.post(f"{path}/reject", json={"reason": "Fixture"}).status_code == 403
    assert client.post(f"{path}/reject", json={"reason": " "}, headers=headers).status_code == 422
    assert (
        client.post(
            f"{REVIEW}/{admin.id}/reject", json={"reason": "Fixture"}, headers=headers
        ).status_code
        == 403
    )
    assert (
        client.post(f"{path}/reject", json={"reason": " Fixture "}, headers=headers).status_code
        == 204
    )
    assert client.post(f"{path}/approve", headers=headers).status_code == 409
    event = db_session.scalars(select(AccountReviewEvent)).one()
    assert (event.actor_admin_id, event.user_id, event.action, event.reason) == (
        admin.id,
        target.id,
        "reject",
        "Fixture",
    )
    rejected = other.post(LOGIN, json=login_body)
    assert rejected.status_code == 403
    assert rejected.json() == {"detail": "account_rejected"}
    assert not rejected.cookies
    assert other.post(LOGIN, json={**login_body, "password": "wrong"}).json() == {
        "detail": "Invalid email or password"
    }

    approved = next(row for row in records if row["email"] == approved_email)
    assert client.post(f"{REVIEW}/{approved['id']}/approve", headers=headers).status_code == 204
    inbox = client.get(NOTIFICATIONS).json()
    assert inbox["unread_count"] == 1  # the outsider's registration is still pending
    assert all(
        item["read_at"] is not None
        for item in inbox["items"]
        if item["subject_user_id"] in {str(target.id), approved["id"]}
    )
    rows, unread = account_reviews.notifications(
        db_session, owner=second_admin.id, limit=25, offset=0
    )
    assert unread == 1
    assert all(
        row.read_at is not None
        for row in rows
        if row.subject_user_id in {target.id, UUID(approved["id"])}
    )
    unread_id = next(item["id"] for item in inbox["items"] if item["read_at"] is None)
    assert client.post(f"{NOTIFICATIONS}/{unread_id}/read").status_code == 403
    assert client.post(f"{NOTIFICATIONS}/{unread_id}/read", headers=headers).status_code == 204
    assert client.get(NOTIFICATIONS).json()["unread_count"] == 0
    assert (
        other.post(LOGIN, json={"email": approved_email, "password": PASSWORD}).status_code == 200
    )


def test_registration_survives_smtp_queue_failure(
    client: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_from", "sender@example.com")

    def unavailable(**_: object) -> None:
        raise OSError("fixture broker failure")

    monkeypatch.setattr(account_tasks.email_admins, "apply_async", unavailable)
    sign_up(client, APPLICANT)


def test_create_and_promote_admin(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Factory:
        def begin(self) -> AbstractContextManager[Session]:
            from contextlib import nullcontext

            return nullcontext(db_session)

    monkeypatch.setattr(cli, "get_sessionmaker", Factory)
    monkeypatch.setattr("sys.stdin", StringIO(PASSWORD + "\n"))
    monkeypatch.setattr("sys.argv", ["cli", "create-admin", "--email", ADMIN])
    cli.main()
    created = users.get_by_email(db_session, ADMIN)
    assert created is not None and created.role == "admin" and created.approval_status == "approved"
    db_session.commit()

    signup_and_login(client, APPLICANT)
    monkeypatch.setattr("sys.argv", ["cli", "promote-admin", "--email", APPLICANT])
    cli.main()
    promoted = users.get_by_email(db_session, APPLICANT)
    assert promoted is not None and promoted.role == "admin"
    assert not db_session.scalars(
        select(UserSession).where(UserSession.user_id == promoted.id)
    ).all()
