"""Secondary redaction (T-SEC-1). Fake values are assembled at runtime so this
repository's own secret scanning does not flag the test file."""

import pytest

from app.analyzers.redaction import MASK, redact_text

GH = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
AWS = "AKIA" + "QWERTYUIOPASDFGH"
SLACK = "xoxb-" + "123456789012-abcdefghijkl"
JWT = "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiIxMjM0In0" + "." + "abcdefghijklmnop"
PEM = "-----BEGIN RSA PRIVATE KEY-----\nMIIEow\nabc\n-----END RSA PRIVATE KEY-----"


# Named ids keep token-shaped fixtures out of test reports and CI artifacts.
@pytest.mark.parametrize(
    "secret",
    [GH, AWS, SLACK, JWT, PEM, "sk-" + "x" * 40],
    ids=["github", "aws", "slack", "jwt", "pem", "openai"],
)
def test_known_token_formats_are_masked(secret: str) -> None:
    out = redact_text(f"value = {secret} # trailing")
    assert secret not in out
    assert MASK in out


@pytest.mark.parametrize(
    "line",
    [
        "password = 'hunter2hunter2'",
        'DB_PASSWORD: "s3cr3t-value"',
        "api_key=abcd1234efgh",
        "client_secret => 'zzzzzzzz'",
        "AUTH_TOKEN = os_value_123",
        """log({"server": s, "password": 'pass1234', "user": u})""",  # dict/JSON style
        '{"api_key": "abcd1234efgh"}',
    ],
)
def test_secret_like_assignments_are_masked(line: str) -> None:
    out = redact_text(line)
    assert MASK in out
    for value in (
        "hunter2hunter2",
        "s3cr3t-value",
        "abcd1234efgh",
        "zzzzzzzz",
        "os_value_123",
        "pass1234",
    ):
        assert value not in out


def test_credentials_in_urls_are_masked() -> None:
    out = redact_text("postgres://admin:supersecret@db.internal:5432/app")
    assert "supersecret" not in out
    assert "db.internal" in out


@pytest.mark.parametrize(
    "text",
    [
        "subprocess.call(cmd, shell=True)",
        "h = hashlib.md5(data)",
        "def check_password(user):",
        "",
    ],
)
def test_ordinary_code_is_unchanged(text: str) -> None:
    assert redact_text(text) == text


def test_redaction_is_idempotent() -> None:
    once = redact_text(f"token = {GH}")
    assert redact_text(once) == once
