from email.message import EmailMessage
from types import SimpleNamespace
from unittest.mock import MagicMock, call

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.workers import account_tasks


@pytest.mark.parametrize("tls_available", [True, False])
def test_email_is_generic_and_requires_starttls(
    monkeypatch: pytest.MonkeyPatch, tls_available: bool
) -> None:
    settings = Settings(
        smtp_host="smtp.example.com",
        smtp_from="sender@example.com",
        smtp_user="operator",
        smtp_password=SecretStr("fixture-only SMTP password"),
    )
    smtp = MagicMock()
    smtp.__enter__.return_value = smtp
    sessionmaker = MagicMock()
    monkeypatch.setattr(account_tasks, "get_settings", lambda: settings)
    monkeypatch.setattr(account_tasks, "get_sessionmaker", lambda: sessionmaker)
    monkeypatch.setattr(account_tasks.smtplib, "SMTP", lambda *args, **kwargs: smtp)
    monkeypatch.setattr(
        account_tasks.account_reviews,
        "active_admins",
        lambda db: [SimpleNamespace(email="admin@example.com")],
    )
    if not tls_available:
        smtp.starttls.side_effect = OSError("STARTTLS unavailable")
        account_tasks.email_admins()
        smtp.login.assert_not_called()
        smtp.send_message.assert_not_called()
        return

    account_tasks.email_admins()
    message: EmailMessage = smtp.send_message.call_args.args[0]
    assert message["To"] == "admin@example.com"
    assert message.get_content() == (
        "There is a new access request. Review it at http://127.0.0.1:8080/admin/registrations\n"
    )
    assert "fixture-only SMTP password" not in str(message)
    smtp.starttls.assert_called_once()
    assert smtp.method_calls[0] == call.starttls(context=smtp.starttls.call_args.kwargs["context"])
    assert smtp.method_calls[1] == call.login("operator", "fixture-only SMTP password")
