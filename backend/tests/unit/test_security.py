from app.core.security import (
    hash_password,
    hash_token,
    needs_rehash,
    new_token,
    tokens_equal,
    verify_password,
)


def test_password_hash_is_argon2id_and_not_plaintext() -> None:
    hashed = hash_password("correct horse battery")
    assert hashed.startswith("$argon2id$")
    assert "correct horse battery" not in hashed
    assert not needs_rehash(hashed)


def test_verify_password_accepts_correct_and_rejects_wrong() -> None:
    hashed = hash_password("correct horse battery")
    assert verify_password(hashed, "correct horse battery")
    assert not verify_password(hashed, "wrong horse battery")


def test_verify_password_with_missing_hash_is_false() -> None:
    # Unknown accounts are checked against a dummy hash; result must still be False,
    # even for the dummy hash's own plaintext.
    assert not verify_password(None, "anything")
    assert not verify_password(None, "codesentinel-timing-equalizer")


def test_verify_password_with_malformed_hash_is_false() -> None:
    assert not verify_password("not-a-hash", "anything")


def test_tokens_are_random_and_long() -> None:
    tokens = {new_token() for _ in range(100)}
    assert len(tokens) == 100
    assert all(len(t) >= 43 for t in tokens)  # 32 bytes, base64url


def test_hash_token_is_sha256_digest() -> None:
    digest = hash_token("abc")
    assert len(digest) == 32
    assert digest == hash_token("abc")
    assert digest != hash_token("abd")


def test_tokens_equal() -> None:
    assert tokens_equal("same", "same")
    assert not tokens_equal("same", "diff")
