import os
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.entities import AuthSession, User

bearer = HTTPBearer(auto_error=False)
_TOKEN_ISSUER = "lexaudit-bfsi"
SESSION_COOKIE_NAME = "lexaudit_session"


def _signing_key() -> str:
    if settings.AUTH_JWT_SECRET:
        if len(settings.AUTH_JWT_SECRET) < 32:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="AUTH_JWT_SECRET must contain at least 32 characters.",
            )
        return settings.AUTH_JWT_SECRET
    if settings.APP_ENV.casefold() == "production":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Configure AUTH_JWT_SECRET before enabling authentication in production.",
        )

    secret_path = (
        Path(settings.AUTH_JWT_SECRET_FILE)
        if settings.AUTH_JWT_SECRET_FILE
        else Path(__file__).resolve().parents[2] / ".auth" / "jwt_signing_key"
    )
    try:
        secret_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(
                secret_path,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
        except FileExistsError:
            secret = secret_path.read_text(encoding="utf-8").strip()
        else:
            secret = secrets.token_urlsafe(48)
            with os.fdopen(descriptor, "w", encoding="utf-8") as secret_file:
                secret_file.write(secret)
                secret_file.flush()
                os.fsync(secret_file.fileno())
        if len(secret) < 32:
            raise OSError("The persisted development signing key is invalid.")
        return secret
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication signing key is unavailable.",
        ) from exc


def issue_access_token(user_id: int, role: str) -> tuple[str, int, str]:
    now = int(time.time())
    expires_at = now + settings.AUTH_TOKEN_TTL_MINUTES * 60
    token_id = secrets.token_urlsafe(32)
    claims = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": expires_at,
        "jti": token_id,
        "iss": _TOKEN_ISSUER,
    }
    return jwt.encode(claims, _signing_key(), algorithm="HS256"), expires_at, token_id


def _unauthorized(detail: str = "Invalid or expired session.") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_identity(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    token = credentials.credentials if credentials else request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise _unauthorized("Sign-in required.")

    try:
        claims = jwt.decode(
            token,
            _signing_key(),
            algorithms=["HS256"],
            issuer=_TOKEN_ISSUER,
        )
    except jwt.InvalidTokenError as exc:
        raise _unauthorized() from exc

    token_id = claims.get("jti")
    role = claims.get("role")
    subject = claims.get("sub")
    expires_at = claims.get("exp")
    if (
        not isinstance(token_id, str)
        or role not in {"admin", "reviewer", "analyst"}
        or not isinstance(subject, str)
        or not subject.isdigit()
        or not isinstance(expires_at, int)
    ):
        raise _unauthorized()

    session = db.query(AuthSession).filter(AuthSession.token_id == token_id).first()
    user = db.query(User).filter(User.id == int(subject)).first()
    session_expiry = session.expires_at if session is not None else None
    if session_expiry is not None and session_expiry.tzinfo is None:
        session_expiry = session_expiry.replace(tzinfo=timezone.utc)
    if (
        session is None
        or session.revoked_at is not None
        or session_expiry.timestamp() <= time.time()
        or user is None
        or not user.is_active
        or session.user_id != user.id
        or user.role != role
    ):
        raise _unauthorized("Session is invalid or has been revoked.")

    return {
        "user_id": user.id,
        "role": user.role,
        "actor": user.email,
        "token_id": token_id,
        "expires_at": datetime.fromtimestamp(expires_at, timezone.utc),
    }


def revoke_identity(identity: dict, db: Session) -> None:
    session = (
        db.query(AuthSession)
        .filter(AuthSession.token_id == identity["token_id"])
        .first()
    )
    if session is not None and session.revoked_at is None:
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()


def require_analyst(identity=Depends(get_current_identity)):
    return identity


def require_reviewer(identity=Depends(get_current_identity)):
    if identity["role"] not in {"reviewer", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reviewer role required.",
        )
    return identity


def require_admin(identity=Depends(get_current_identity)):
    if identity["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator role required.",
        )
    return identity
