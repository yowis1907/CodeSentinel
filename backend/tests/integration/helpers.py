from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.repositories import users

PASSWORD = "correct horse battery staple"


def approve_fixture_account(client: TestClient, email: str) -> None:
    assert isinstance(client.app, FastAPI)
    db = client.app.dependency_overrides[get_db]()
    user = users.get_by_email(db, email)
    assert user is not None
    user.approval_status = "approved"
    db.commit()


def signup_and_login(client: TestClient, email: str) -> str:
    """Register and log in; returns the CSRF token for unsafe requests."""
    body = {"email": email, "password": PASSWORD}
    assert client.post("/api/v1/auth/register", json=body).status_code == 202
    approve_fixture_account(client, email)
    response = client.post("/api/v1/auth/login", json=body)
    assert response.status_code == 200, response.text
    return response.cookies["cs_csrf"]
