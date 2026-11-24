from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import AuthDep, DbDep, SettingsDep, utcnow
from app.core.config import Settings
from app.schemas.auth import LoginRequest, RegisterRequest, UserOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

INVALID_CREDENTIALS = "Invalid email or password"


def _set_session_cookies(
    response: Response, settings: Settings, issued: auth_service.IssuedSession
) -> None:
    max_age = settings.session_absolute_ttl_hours * 3600
    common = {
        "max_age": max_age,
        "secure": settings.cookie_secure,
        "samesite": "lax",
        "path": "/",
    }
    response.set_cookie(settings.session_cookie_name, issued.token, httponly=True, **common)  # type: ignore[arg-type]
    # Readable by our frontend so it can send it back in the CSRF header.
    response.set_cookie(settings.csrf_cookie_name, issued.csrf_token, httponly=False, **common)  # type: ignore[arg-type]


def _clear_session_cookies(response: Response, settings: Settings) -> None:
    for name in (settings.session_cookie_name, settings.csrf_cookie_name):
        response.delete_cookie(name, path="/", secure=settings.cookie_secure, samesite="lax")


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: DbDep) -> UserOut:
    try:
        user = auth_service.register(db, email=body.email, password=body.password)
    except auth_service.EmailAlreadyRegisteredError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered") from exc
    return UserOut.model_validate(user)


@router.post("/login")
def login(body: LoginRequest, response: Response, db: DbDep, settings: SettingsDep) -> UserOut:
    try:
        issued = auth_service.login(
            db, email=body.email, password=body.password, now=utcnow(), settings=settings
        )
    except auth_service.InvalidCredentialsError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID_CREDENTIALS) from exc
    _set_session_cookies(response, settings, issued)
    return UserOut.model_validate(issued.user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(auth: AuthDep, response: Response, db: DbDep, settings: SettingsDep) -> None:
    auth_service.logout(db, auth.session)
    _clear_session_cookies(response, settings)


@router.get("/me")
def me(auth: AuthDep) -> UserOut:
    return UserOut.model_validate(auth.user)
