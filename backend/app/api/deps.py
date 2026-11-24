"""Shared FastAPI dependencies: settings, database, current user, CSRF."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import hash_token, tokens_equal
from app.db.session import get_db
from app.models.user import User
from app.models.user_session import UserSession
from app.services import auth as auth_service

SettingsDep = Annotated[Settings, Depends(get_settings)]
DbDep = Annotated[Session, Depends(get_db)]

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: UserSession


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")


def get_auth_context(request: Request, db: DbDep, settings: SettingsDep) -> AuthContext:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise _unauthorized()
    result = auth_service.authenticate(db, token=token, now=utcnow(), settings=settings)
    if result is None:
        raise _unauthorized()
    user, session_row = result

    # CSRF (T-WEB-4): unsafe methods must echo the CSRF token issued with this
    # session. The token is readable from a non-HttpOnly cookie by our own
    # frontend only (same-origin), and must match the hash bound to the session.
    if request.method not in SAFE_METHODS:
        header = request.headers.get(settings.csrf_header_name, "")
        cookie = request.cookies.get(settings.csrf_cookie_name, "")
        if (
            not header
            or not tokens_equal(header, cookie)
            or hash_token(header) != session_row.csrf_token_hash
        ):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF check failed")

    return AuthContext(user=user, session=session_row)


AuthDep = Annotated[AuthContext, Depends(get_auth_context)]
