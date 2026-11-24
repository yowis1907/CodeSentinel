import pytest
from fastapi.testclient import TestClient

from app.api.body_limit import MAX_BODY_BYTES
from app.core.config import Settings
from app.main import create_app


@pytest.mark.parametrize("production", [False, True])
def test_api_security_headers(production: bool) -> None:
    app = create_app(Settings(environment="production" if production else "test"))
    with TestClient(app) as client:
        for path in ("/api/v1/health", "/api/v1/unknown"):
            response = client.get(path)
            assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
            assert response.headers["x-content-type-options"] == "nosniff"
            assert response.headers["referrer-policy"] == "no-referrer"
            assert ("strict-transport-security" in response.headers) is production


@pytest.mark.parametrize("chunked", [False, True])
def test_body_limit_rejects_large_requests(chunked: bool) -> None:
    data = b"a" * MAX_BODY_BYTES
    with TestClient(create_app(Settings(environment="test"))) as client:
        response = client.post(
            "/api/v1/auth/register", content=iter([data, b"x"]) if chunked else data + b"x"
        )
    assert response.status_code == 413
    assert response.json()["detail"] == "request_body_too_large"
    assert response.headers["x-content-type-options"] == "nosniff"
