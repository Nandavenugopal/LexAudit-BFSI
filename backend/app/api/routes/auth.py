import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.passwords import hash_password, verify_password
from app.core.security import (
    SESSION_COOKIE_NAME,
    get_current_identity,
    issue_access_token,
    revoke_identity,
)
from app.db.session import get_db
from app.models.entities import AuthSession, User, UserCredential
from app.schemas.auth import AuthenticatedUser, LoginRequest, SignupRequest

router = APIRouter(prefix="/auth", tags=["Authentication"])
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


def _profile(user: User) -> AuthenticatedUser:
    return AuthenticatedUser(
        email=user.email,
        full_name=user.full_name,
        role=user.role,
    )


@router.post("/signup", response_model=AuthenticatedUser, status_code=status.HTTP_201_CREATED)
def signup(request: SignupRequest, db: Session = Depends(get_db)) -> AuthenticatedUser:
    existing = (
        db.query(User.id)
        .filter(func.lower(User.email) == request.email)
        .first()
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        email=request.email,
        full_name=request.full_name,
        role="analyst",
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(UserCredential(user_id=user.id, password_hash=hash_password(request.password)))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists.",
        ) from exc
    db.refresh(user)
    return _profile(user)


@router.post("/login", response_model=AuthenticatedUser)
def login(
    request: LoginRequest,
    response: Response,
    http_request: Request,
    db: Session = Depends(get_db),
) -> AuthenticatedUser:
    user = (
        db.query(User)
        .filter(func.lower(User.email) == request.email)
        .first()
    )
    credential = (
        db.query(UserCredential)
        .filter(UserCredential.user_id == user.id)
        .first()
        if user is not None
        else None
    )
    encoded_hash = credential.password_hash if credential else _DUMMY_PASSWORD_HASH
    password_matches = verify_password(request.password, encoded_hash)
    if user is None or credential is None or not user.is_active or not password_matches:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token, expires_at, token_id = issue_access_token(user.id, user.role)
    expires_at_utc = datetime.fromtimestamp(expires_at, timezone.utc)
    db.add(AuthSession(
        token_id=token_id,
        user_id=user.id,
        expires_at=expires_at_utc,
    ))
    db.commit()

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=access_token,
        max_age=settings.AUTH_TOKEN_TTL_MINUTES * 60,
        expires=expires_at_utc,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE or http_request.url.scheme == "https",
        samesite="lax",
        path="/api",
    )
    return _profile(user)


@router.get("/me", response_model=AuthenticatedUser)
def current_user(
    identity=Depends(get_current_identity),
    db: Session = Depends(get_db),
) -> AuthenticatedUser:
    user = db.query(User).filter(User.id == identity["user_id"]).first()
    if user is None:
        raise HTTPException(status_code=401, detail="Sign-in required.")
    return _profile(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    http_request: Request,
    identity=Depends(get_current_identity),
    db: Session = Depends(get_db),
) -> Response:
    revoke_identity(identity, db)
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/api",
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE or http_request.url.scheme == "https",
        samesite="lax",
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
