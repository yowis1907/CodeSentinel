import pytest
from pydantic import ValidationError

from app.schemas.auth import LoginRequest, RegisterRequest


def test_register_rejects_short_password() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(email="a@example.com", password="short")


def test_register_rejects_overlong_password() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(email="a@example.com", password="x" * 129)


def test_register_rejects_invalid_email() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(email="not-an-email", password="long enough password")


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        LoginRequest.model_validate({"email": "a@example.com", "password": "x", "is_admin": True})
