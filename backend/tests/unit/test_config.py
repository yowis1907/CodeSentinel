import pytest
from pydantic import SecretStr

from app.core.config import Settings


@pytest.mark.parametrize("value", ["", "   ", SecretStr(""), None])
def test_empty_github_token_means_no_token(value: object) -> None:
    assert Settings(environment="test", github_token=value).github_token is None  # type: ignore[arg-type]


def test_empty_github_token_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    # docker compose passes CS_GITHUB_TOKEN="" when the variable is unset.
    monkeypatch.setenv("CS_GITHUB_TOKEN", "")
    assert Settings(environment="test").github_token is None


def test_real_token_is_kept_secret() -> None:
    settings = Settings(environment="test", github_token="ghp_x")  # type: ignore[arg-type]
    assert settings.github_token is not None
    assert settings.github_token.get_secret_value() == "ghp_x"
    assert "ghp_x" not in repr(settings)
