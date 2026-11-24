import pytest

from app.core.rate_limit import Limit, hashed


def test_parse_limit() -> None:
    assert Limit.parse("20/300") == Limit(20, 300)


@pytest.mark.parametrize("spec", ["0/10", "10/0", "abc", "10"])
def test_invalid_limits(spec: str) -> None:
    with pytest.raises(ValueError):
        Limit.parse(spec)


def test_hashed_identifier_hides_email() -> None:
    key = hashed("alice@example.com")
    assert "alice" not in key
    assert key == hashed("alice@example.com")
