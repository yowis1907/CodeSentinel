"""Password hashing and session-token primitives (ADR-0004)."""

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# argon2-cffi defaults follow RFC 9106 recommendations for Argon2id.
_hasher = PasswordHasher()

# Verified against when the email is unknown, so both paths cost one Argon2 verify
# and response timing does not reveal whether an account exists (T-WEB-8).
_DUMMY_HASH = _hasher.hash("codesentinel-timing-equalizer")

PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128  # bounds hashing cost


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """Return True if ``password`` matches. ``None`` hash still spends equal time."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def new_token() -> str:
    """256-bit URL-safe random token for cookies."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> bytes:
    """Only this hash is stored, so a database leak yields no usable session."""
    return hashlib.sha256(token.encode()).digest()


def tokens_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())
