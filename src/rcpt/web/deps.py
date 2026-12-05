"""FastAPI dependencies: current user resolution, CSRF guard and role checks."""
from __future__ import annotations

import datetime
from typing import Callable

from fastapi import Depends, HTTPException, Request, status

from rcpt.core.models.entities import SecurityEvent, User
from rcpt.database.connection import SessionLocal
from rcpt.web.security import SESSION_COOKIE, decode_session_token

ROLE_RANK = {"viewer": 1, "operator": 2, "admin": 3}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def csrf_guard(request: Request) -> None:
    """Cookie auth + SameSite=Strict + a custom header that browsers will not send cross-site."""
    if request.method in UNSAFE_METHODS and request.headers.get("x-rcpt-csrf") != "1":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing CSRF header.")


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def record_event(username: str | None, event: str, ip: str = "", detail: str = "") -> None:
    with SessionLocal() as db:
        db.add(SecurityEvent(username=username or "", event=event, ip=ip, detail=detail))
        db.commit()


def get_current_user(request: Request) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    claims = decode_session_token(token) if token else None
    if not claims:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated.")

    with SessionLocal() as db:
        user = db.get(User, int(claims["sub"]))
        if not user or not user.is_active or user.token_version != claims.get("tv"):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired.")
        db.expunge(user)
        return user


def require_role(minimum: str) -> Callable:
    needed = ROLE_RANK[minimum]

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.must_change_password:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Password change required.")
        if ROLE_RANK.get(user.role, 0) < needed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires {minimum} role.")
        return user

    return checker


viewer = require_role("viewer")
operator = require_role("operator")
admin = require_role("admin")


def utcnow() -> datetime.datetime:
    # SQLite returns naive datetimes, so keep everything naive-UTC for comparisons.
    return datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
