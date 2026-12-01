"""Authentication and session behavior against a real PostgreSQL database."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import utcnow
from app.core.config import Settings
from app.models.user import User
from app.models.user_session import UserSession
from tests.integration.helpers import approve_fixture_account

EMAIL = "alice@example.com"
PASSWORD = "correct horse battery staple"


def register(client: TestClient, email: str = EMAIL, password: str = PASSWORD) -> None:
    response = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert response.status_code == 202, response.text
    approve_fixture_account(client, email)


def login(client: TestClient, email: str = EMAIL, password: str = PASSWORD) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.cookies["cs_csrf"]


# --- registration -----------------------------------------------------------


def test_register_creates_user_with_hashed_password(
    client: TestClient, db_session: Session
) -> None:
    response = client.post("/api/v1/auth/register", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 202
    assert response.json() == {"status": "pending_approval"}
    assert not response.cookies

    user = db_session.scalars(select(User)).one()
    assert user.approval_status == "pending"
    assert user.role == "user"
    assert user.password_hash.startswith("$argon2id$")
    assert PASSWORD not in user.password_hash


def test_register_normalizes_and_rejects_duplicate_email_case_insensitively(
    client: TestClient,
) -> None:
    register(client, email="Alice@Example.com")
    response = client.post(
        "/api/v1/auth/register", json={"email": "alice@EXAMPLE.com", "password": PASSWORD}
    )
    assert response.status_code == 409


def test_register_rejects_weak_password(client: TestClient) -> None:
    response = client.post("/api/v1/auth/register", json={"email": EMAIL, "password": "tiny-fixt"})
    assert response.status_code == 422
    assert "tiny-fixt" not in response.text


def test_password_change_revokes_all_sessions(client: TestClient) -> None:
    register(client)
    login(client)
    old_cookie = client.cookies["cs_session"]
    csrf = login(client)
    body = {"current_password": PASSWORD, "new_password": "new fixture-only password"}
    path = "/api/v1/auth/change-password"
    assert client.post(path, json=body).status_code == 403
    headers = {"X-CSRF-Token": csrf}
    wrong = {**body, "current_password": "wrong fixture password"}
    assert client.post(path, json=wrong, headers=headers).status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 200
    assert client.post(path, json=body, headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.get("/api/v1/auth/me", headers={"Cookie": f"cs_session={old_cookie}"}).status_code
        == 401
    )
    assert (
        client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD}).status_code
        == 401
    )
    login(client, password=body["new_password"])


# --- login ------------------------------------------------------------------


def test_login_sets_hardened_cookies(client: TestClient) -> None:
    register(client)
    response = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200

    set_cookies = response.headers.get_list("set-cookie")
    session_cookie = next(c for c in set_cookies if c.startswith("cs_session="))
    csrf_cookie = next(c for c in set_cookies if c.startswith("cs_csrf="))
    lowered = session_cookie.lower()
    assert "httponly" in lowered
    assert "secure" in lowered
    assert "samesite=lax" in lowered
    # The CSRF cookie must be readable by the frontend.
    assert "httponly" not in csrf_cookie.lower()


def test_login_stores_only_token_hashes(client: TestClient, db_session: Session) -> None:
    register(client)
    client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    token = client.cookies["cs_session"]

    row = db_session.scalars(select(UserSession)).one()
    assert token.encode() not in row.token_hash
    assert len(row.token_hash) == 32


def test_wrong_password_and_unknown_email_give_identical_responses(client: TestClient) -> None:
    register(client)
    wrong = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": "nope nope nope"})
    unknown = client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.com", "password": "nope nope nope"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Invalid email or password"}
    assert "cs_session" not in wrong.cookies


def test_inactive_user_cannot_log_in(client: TestClient, db_session: Session) -> None:
    register(client)
    db_session.scalars(select(User)).one().is_active = False
    db_session.flush()
    response = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 401


# --- session use ------------------------------------------------------------


def test_me_returns_current_user(client: TestClient) -> None:
    register(client)
    login(client)
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 200
    assert response.json()["email"] == EMAIL


def test_me_rejects_forged_session_cookie(client: TestClient) -> None:
    client.cookies.set("cs_session", "forged-token", domain="testserver")
    assert client.get("/api/v1/auth/me").status_code == 401


def test_expired_session_is_rejected_and_deleted(client: TestClient, db_session: Session) -> None:
    register(client)
    login(client)
    row = db_session.scalars(select(UserSession)).one()
    row.expires_at = utcnow() - timedelta(seconds=1)
    db_session.flush()

    assert client.get("/api/v1/auth/me").status_code == 401
    assert db_session.scalars(select(UserSession)).one_or_none() is None


def test_idle_session_is_rejected(
    client: TestClient, db_session: Session, settings: Settings
) -> None:
    register(client)
    login(client)
    row = db_session.scalars(select(UserSession)).one()
    row.last_seen_at = utcnow() - timedelta(minutes=settings.session_idle_ttl_minutes + 1)
    db_session.flush()

    assert client.get("/api/v1/auth/me").status_code == 401


# --- CSRF and logout --------------------------------------------------------


def test_logout_without_csrf_header_is_forbidden(client: TestClient) -> None:
    register(client)
    login(client)
    assert client.post("/api/v1/auth/logout").status_code == 403
    assert client.get("/api/v1/auth/me").status_code == 200  # session untouched


def test_logout_with_wrong_csrf_token_is_forbidden(client: TestClient) -> None:
    register(client)
    login(client)
    response = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "guess"})
    assert response.status_code == 403


def test_csrf_token_of_another_session_is_rejected(client: TestClient) -> None:
    register(client)
    login(client)
    # A second login creates a second session with its own CSRF token.
    other = TestClient(client.app, base_url="https://testserver")
    other_csrf = login(other)
    # Attacker sets both header and cookie to a token that is valid elsewhere.
    client.cookies.set("cs_csrf", other_csrf, domain="testserver")
    response = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": other_csrf})
    assert response.status_code == 403


def test_logout_revokes_session(client: TestClient, db_session: Session) -> None:
    register(client)
    csrf = login(client)
    response = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert response.status_code == 204
    assert db_session.scalars(select(UserSession)).one_or_none() is None
    assert client.get("/api/v1/auth/me").status_code == 401
