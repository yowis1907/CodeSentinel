from fastapi.testclient import TestClient

PASSWORD = "correct horse battery staple"


def signup_and_login(client: TestClient, email: str) -> str:
    """Register and log in; returns the CSRF token for unsafe requests."""
    body = {"email": email, "password": PASSWORD}
    assert client.post("/api/v1/auth/register", json=body).status_code == 201
    response = client.post("/api/v1/auth/login", json=body)
    assert response.status_code == 200, response.text
    return response.cookies["cs_csrf"]
