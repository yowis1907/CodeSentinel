from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response, status

from app.api.deps import (
    AuthDep,
    DbDep,
    RateLimiterDep,
    SettingsDep,
    client_ip,
    enforce_rate_limit,
    utcnow,
)
from app.core.config import Settings
from app.core.rate_limit import hashed
from app.schemas.auth import (
    LoginRequest,
    PasswordChangeRequest,
    RegisterRequest,
    RegistrationAccepted,
    UserOut,
)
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


@router.post("/register", status_code=status.HTTP_202_ACCEPTED)
def register(
    body: RegisterRequest,
    background: BackgroundTasks,
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    limiter: RateLimiterDep,
) -> RegistrationAccepted:
    enforce_rate_limit(limiter, "register-ip", client_ip(request), settings.rate_limit_register_ip)
    try:
        auth_service.register(db, email=body.email, password=body.password)
    except auth_service.EmailAlreadyRegisteredError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered") from exc
    if settings.smtp_host and settings.smtp_from:
        background.add_task(auth_service.queue_registration_email)
    return RegistrationAccepted()


@router.post("/login")
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    limiter: RateLimiterDep,
) -> UserOut:
    # Per IP (spraying) and per account (targeted guessing); T-WEB-2.
    enforce_rate_limit(limiter, "login-ip", client_ip(request), settings.rate_limit_login_ip)
    enforce_rate_limit(
        limiter,
        "login-account",
        hashed(body.email.strip().lower()),
        settings.rate_limit_login_account,
    )
    try:
        issued = auth_service.login(
            db, email=body.email, password=body.password, now=utcnow(), settings=settings
        )
    except auth_service.InvalidCredentialsError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID_CREDENTIALS) from exc
    except auth_service.AccountUnavailableError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    _set_session_cookies(response, settings, issued)
    return UserOut.model_validate(issued.user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(auth: AuthDep, response: Response, db: DbDep, settings: SettingsDep) -> None:
    auth_service.logout(db, auth.session)
    _clear_session_cookies(response, settings)


@router.get("/me")
def me(auth: AuthDep) -> UserOut:
    return UserOut.model_validate(auth.user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: PasswordChangeRequest,
    auth: AuthDep,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    limiter: RateLimiterDep,
) -> None:
    enforce_rate_limit(
        limiter, "password-change", str(auth.user.id), settings.rate_limit_credential_change_user
    )
    try:
        auth_service.change_password(
            db, user=auth.user, current=body.current_password, new=body.new_password
        )
    except auth_service.InvalidCredentialsError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID_CREDENTIALS) from exc
    _clear_session_cookies(response, settings)
