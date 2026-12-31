import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import urlparse
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, Response
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from api.database import get_session
from api.models import AuthSession, Location, Membership, User

COOKIE_NAME = "nirwaste_session"
IDLE_TIMEOUT = timedelta(minutes=30)
ABSOLUTE_LIFETIME = timedelta(hours=12)
password_hash = PasswordHash.recommended()
DatabaseSession = Annotated[Session, Depends(get_session)]


def utc_now() -> datetime:
    return datetime.now(UTC)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def issue_session(user: User, db: Session, response: Response) -> str:
    now = utc_now()
    token = secrets.token_urlsafe(32)
    db.add(
        AuthSession(
            token_digest=digest(token),
            user_id=user.id,
            created_at=now,
            last_seen_at=now,
            absolute_expires_at=now + ABSOLUTE_LIFETIME,
        )
    )
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/",
        max_age=int(ABSOLUTE_LIFETIME.total_seconds()),
    )
    return token


def current_user(request: Request, db: DatabaseSession) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(401, "Authentication required")
    session = db.scalar(
        select(AuthSession).where(AuthSession.token_digest == digest(token))
    )
    now = utc_now()
    if (
        session is None
        or session.revoked_at is not None
        or now - session.last_seen_at >= IDLE_TIMEOUT
        or now >= session.absolute_expires_at
    ):
        if session is not None:
            session.revoked_at = now
            db.commit()
        raise HTTPException(401, "Authentication required")
    user = db.get(User, session.user_id)
    if user is None or user.disabled:
        session.revoked_at = now
        db.commit()
        raise HTTPException(401, "Authentication required")
    session.last_seen_at = now
    db.commit()
    return user


def csrf_value(token: str) -> str:
    return hmac.new(token.encode(), b"nirwaste-csrf-v1", hashlib.sha256).hexdigest()


def require_csrf(
    request: Request,
    token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> None:
    cookie = request.cookies.get(COOKIE_NAME)
    origin = request.headers.get("Origin")
    cross_origin = origin is not None and urlparse(origin).netloc != request.url.netloc
    if (
        not cookie
        or token is None
        or cross_origin
        or not hmac.compare_digest(token, csrf_value(cookie))
    ):
        raise HTTPException(403, "CSRF validation failed")


def require_membership(
    location_id: UUID,
    user: Annotated[User, Depends(current_user)],
    db: DatabaseSession,
) -> Membership:
    membership = db.scalar(
        select(Membership)
        .join(Location, Membership.location_id == Location.id)
        .where(
            Membership.user_id == user.id,
            Location.public_id == location_id,
        )
        .options(joinedload(Membership.location))
    )
    if membership is None:
        raise HTTPException(404, "Location not found")
    return membership


def require_operator(
    membership: Annotated[Membership, Depends(require_membership)],
) -> Membership:
    if membership.role != "operator":
        raise HTTPException(403, "Operator role required")
    return membership
