"""Rate limiting with a real Valkey server (T-WEB-2, T-WEB-7)."""

import redis
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.rate_limit import RateLimiter, get_rate_limiter
from tests.integration.helpers import PASSWORD, signup_and_login


def with_settings(app: FastAPI, settings: Settings, **update: str) -> None:
    patched = settings.model_copy(update=update)
    app.dependency_overrides[get_settings] = lambda: patched


def test_login_is_limited_per_account_with_retry_after(
    app: FastAPI, client: TestClient, settings: Settings
) -> None:
    signup_and_login(client, "alice@example.com")  # counts as attempt 1
    with_settings(app, settings, rate_limit_login_account="4/60")
    wrong = {"email": "alice@example.com", "password": "wrong password here"}
    statuses = [client.post("/api/v1/auth/login", json=wrong).status_code for _ in range(3)]
    assert statuses == [401, 401, 401]

    blocked = client.post(
        "/api/v1/auth/login", json={"email": "alice@example.com", "password": PASSWORD}
    )
    assert blocked.status_code == 429
    # The window started with the first attempt (default 900 s); EXPIRE NX keeps it.
    assert 1 <= int(blocked.headers["retry-after"]) <= 900


def test_account_limit_is_case_insensitive(
    app: FastAPI, client: TestClient, settings: Settings
) -> None:
    with_settings(app, settings, rate_limit_login_account="2/60")
    for email in ("Victim@Example.com", "victim@example.com"):
        client.post("/api/v1/auth/login", json={"email": email, "password": "x"})
    response = client.post(
        "/api/v1/auth/login", json={"email": "VICTIM@example.com", "password": "x"}
    )
    assert response.status_code == 429


def test_login_is_limited_per_ip(app: FastAPI, client: TestClient, settings: Settings) -> None:
    with_settings(app, settings, rate_limit_login_ip="2/60")
    for i in range(2):
        client.post("/api/v1/auth/login", json={"email": f"u{i}@example.com", "password": "x"})
    response = client.post("/api/v1/auth/login", json={"email": "u9@example.com", "password": "x"})
    assert response.status_code == 429


def test_registration_is_limited_per_ip(
    app: FastAPI, client: TestClient, settings: Settings
) -> None:
    with_settings(app, settings, rate_limit_register_ip="1/60")
    body = {"email": "a@example.com", "password": PASSWORD}
    assert client.post("/api/v1/auth/register", json=body).status_code == 202
    body["email"] = "b@example.com"
    assert client.post("/api/v1/auth/register", json=body).status_code == 429


def test_limiter_fails_closed_when_store_is_down(app: FastAPI, client: TestClient) -> None:
    dead = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2, socket_timeout=0.2)
    app.dependency_overrides[get_rate_limiter] = lambda: RateLimiter(dead)
    response = client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "x"})
    assert response.status_code == 503


def test_rate_limit_keys_do_not_contain_emails(
    client: TestClient, rate_limiter: RateLimiter, redis_url: str
) -> None:
    client.post("/api/v1/auth/login", json={"email": "secret.person@example.com", "password": "x"})
    keys = [k.decode() for k in redis.Redis.from_url(redis_url).keys("*")]
    assert keys
    assert not any("secret.person" in k for k in keys)
