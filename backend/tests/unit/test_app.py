from fastapi.testclient import TestClient

from app import __version__
from app.core.config import Settings
from app.main import create_app


def test_liveness_needs_no_database() -> None:
    client = TestClient(create_app(Settings(environment="test")))
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_security_headers_are_set() -> None:
    client = TestClient(create_app(Settings(environment="test")))
    headers = client.get("/api/v1/health").headers
    assert headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "no-referrer"
    assert "strict-transport-security" not in headers


def test_production_disables_docs_and_enables_hsts() -> None:
    client = TestClient(create_app(Settings(environment="production")))
    assert client.get("/api/docs").status_code == 404
    assert client.get("/api/openapi.json").status_code == 404
    assert "strict-transport-security" in client.get("/api/v1/health").headers


def test_auth_endpoints_require_session() -> None:
    client = TestClient(create_app(Settings(environment="test")))
    assert client.get("/api/v1/auth/me").status_code == 401
