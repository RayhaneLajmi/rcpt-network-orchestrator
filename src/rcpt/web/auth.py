"""Authentication, first-run setup and user administration endpoints."""
from __future__ import annotations

import datetime
import hmac
import logging
import os
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func

from rcpt.core.models.entities import SecurityEvent, User
from rcpt.database.connection import SessionLocal
from rcpt.web import deps
from rcpt.web.security import (
    DUMMY_HASH,
    SESSION_COOKIE,
    SESSION_HOURS,
    create_session_token,
    hash_password,
    validate_password_strength,
    verify_password,
)

log = logging.getLogger("uvicorn.error")

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{3,32}$")
ROLES = ("admin", "operator", "viewer")

router = APIRouter(prefix="/api", tags=["auth"])


def user_out(u: User) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "role": u.role,
        "is_active": u.is_active,
        "must_change_password": u.must_change_password,
        "created_at": u.created_at.isoformat() if u.created_at else None,
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
    }


def _set_cookie(request: Request, response: Response, user: User) -> None:
    secure = request.url.scheme == "https" or os.environ.get("RCPT_COOKIE_SECURE") == "1"
    response.set_cookie(
        SESSION_COOKIE,
        create_session_token(user.id, user.token_version),
        max_age=SESSION_HOURS * 3600,
        httponly=True,
        samesite="strict",
        secure=secure,
        path="/",
    )


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class SetupBody(Credentials):
    setup_token: str | None = None


class ChangePassword(BaseModel):
    current_password: str
    new_password: str = Field(max_length=256)


# --------------------------------------------------------------------------- session
@router.get("/auth/status")
def auth_status():
    with SessionLocal() as db:
        count = db.query(func.count(User.id)).scalar()
    return {"setup_required": count == 0, "setup_token_required": bool((os.environ.get("RCPT_SETUP_TOKEN") or "").strip())}


@router.post("/auth/setup", dependencies=[Depends(deps.csrf_guard)])
def first_run_setup(body: SetupBody, request: Request, response: Response):
    # Strip both sides: copy-pasting the token (or a CRLF .env) easily adds invisible whitespace.
    expected = (os.environ.get("RCPT_SETUP_TOKEN") or "").strip()
    given = (body.setup_token or "").strip()
    if expected and not hmac.compare_digest(given.encode(), expected.encode()):
        # Never log the token itself; the lengths are enough to spot a truncated/garbled paste.
        log.warning("Setup rejected: token length %d, expected length %d", len(given), len(expected))
        raise HTTPException(403, "Invalid setup token.")
    if not USERNAME_RE.match(body.username):
        raise HTTPException(422, "Username must be 3-32 characters: letters, digits, . _ -")
    weak = validate_password_strength(body.password, body.username)
    if weak:
        raise HTTPException(422, weak)

    with SessionLocal() as db:
        if db.query(func.count(User.id)).scalar() > 0:
            raise HTTPException(409, "Setup already completed.")
        user = User(username=body.username, password_hash=hash_password(body.password), role="admin")
        db.add(user)
        db.commit()
        db.refresh(user)
        deps.record_event(user.username, "setup_admin_created", deps.client_ip(request))
        _set_cookie(request, response, user)
        return user_out(user)


@router.post("/auth/login", dependencies=[Depends(deps.csrf_guard)])
def login(body: Credentials, request: Request, response: Response):
    ip = deps.client_ip(request)
    generic = HTTPException(401, "Invalid username or password.")

    with SessionLocal() as db:
        user = db.query(User).filter(func.lower(User.username) == body.username.lower()).first()
        now = deps.utcnow()

        if not user:
            verify_password(body.password, DUMMY_HASH)
            deps.record_event(body.username[:64], "login_failed", ip, "unknown user")
            raise generic

        if user.locked_until and user.locked_until > now:
            deps.record_event(user.username, "login_blocked_locked", ip)
            raise HTTPException(429, f"Account temporarily locked. Try again in {LOCKOUT_MINUTES} minutes.")

        if not verify_password(body.password, user.password_hash) or not user.is_active:
            user.failed_attempts = (user.failed_attempts or 0) + 1
            detail = f"attempt {user.failed_attempts}"
            if user.failed_attempts >= MAX_FAILED_ATTEMPTS:
                user.locked_until = now + datetime.timedelta(minutes=LOCKOUT_MINUTES)
                user.failed_attempts = 0
                detail += " - account locked"
            db.commit()
            deps.record_event(user.username, "login_failed", ip, detail)
            raise generic

        user.failed_attempts = 0
        user.locked_until = None
        user.last_login_at = now
        db.commit()
        db.refresh(user)
        deps.record_event(user.username, "login_ok", ip)
        _set_cookie(request, response, user)
        return user_out(user)


@router.post("/auth/logout", dependencies=[Depends(deps.csrf_guard)])
def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(deps.get_current_user)):
    return user_out(user)


@router.post("/auth/change-password", dependencies=[Depends(deps.csrf_guard)])
def change_password(
    body: ChangePassword, request: Request, response: Response, current: User = Depends(deps.get_current_user)
):
    with SessionLocal() as db:
        user = db.get(User, current.id)
        if not verify_password(body.current_password, user.password_hash):
            raise HTTPException(400, "Current password is incorrect.")
        weak = validate_password_strength(body.new_password, user.username)
        if weak:
            raise HTTPException(422, weak)
        if body.new_password == body.current_password:
            raise HTTPException(422, "New password must differ from the current one.")
        user.password_hash = hash_password(body.new_password)
        user.must_change_password = False
        user.token_version += 1  # invalidates every other session for this user
        db.commit()
        db.refresh(user)
        deps.record_event(user.username, "password_changed", deps.client_ip(request))
        _set_cookie(request, response, user)
        return user_out(user)


# --------------------------------------------------------------------------- user admin
class NewUser(Credentials):
    role: str = "viewer"


class UserUpdate(BaseModel):
    role: str | None = None
    is_active: bool | None = None
    new_password: str | None = Field(default=None, max_length=256)


def _active_admin_count(db) -> int:
    return db.query(func.count(User.id)).filter(User.role == "admin", User.is_active.is_(True)).scalar()


@router.get("/users")
def list_users(_: User = Depends(deps.admin)):
    with SessionLocal() as db:
        return [user_out(u) for u in db.query(User).order_by(User.username).all()]


@router.post("/users", status_code=201, dependencies=[Depends(deps.csrf_guard)])
def create_user(body: NewUser, request: Request, actor: User = Depends(deps.admin)):
    if body.role not in ROLES:
        raise HTTPException(422, f"Role must be one of {', '.join(ROLES)}.")
    if not USERNAME_RE.match(body.username):
        raise HTTPException(422, "Username must be 3-32 characters: letters, digits, . _ -")
    weak = validate_password_strength(body.password, body.username)
    if weak:
        raise HTTPException(422, weak)
    with SessionLocal() as db:
        if db.query(User).filter(func.lower(User.username) == body.username.lower()).first():
            raise HTTPException(409, "Username already exists.")
        user = User(
            username=body.username,
            password_hash=hash_password(body.password),
            role=body.role,
            must_change_password=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        deps.record_event(actor.username, "user_created", deps.client_ip(request), f"{user.username} ({user.role})")
        return user_out(user)


@router.patch("/users/{user_id}", dependencies=[Depends(deps.csrf_guard)])
def update_user(user_id: int, body: UserUpdate, request: Request, actor: User = Depends(deps.admin)):
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(404, "User not found.")
        changes: list[str] = []

        loses_admin = (body.role is not None and body.role != "admin") or body.is_active is False
        if user.role == "admin" and user.is_active and loses_admin and _active_admin_count(db) <= 1:
            raise HTTPException(409, "Cannot demote or disable the last active administrator.")
        if user.id == actor.id and body.is_active is False:
            raise HTTPException(409, "You cannot disable your own account.")

        if body.role is not None:
            if body.role not in ROLES:
                raise HTTPException(422, f"Role must be one of {', '.join(ROLES)}.")
            if body.role != user.role:
                changes.append(f"role {user.role}->{body.role}")
                user.role = body.role
                user.token_version += 1
        if body.is_active is not None and body.is_active != user.is_active:
            changes.append("enabled" if body.is_active else "disabled")
            user.is_active = body.is_active
            user.token_version += 1
        if body.new_password:
            weak = validate_password_strength(body.new_password, user.username)
            if weak:
                raise HTTPException(422, weak)
            user.password_hash = hash_password(body.new_password)
            user.must_change_password = True
            user.failed_attempts = 0
            user.locked_until = None
            user.token_version += 1
            changes.append("password reset")

        db.commit()
        db.refresh(user)
        if changes:
            deps.record_event(actor.username, "user_updated", deps.client_ip(request), f"{user.username}: {', '.join(changes)}")
        return user_out(user)


@router.delete("/users/{user_id}", dependencies=[Depends(deps.csrf_guard)])
def delete_user(user_id: int, request: Request, actor: User = Depends(deps.admin)):
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(404, "User not found.")
        if user.id == actor.id:
            raise HTTPException(409, "You cannot delete your own account.")
        if user.role == "admin" and user.is_active and _active_admin_count(db) <= 1:
            raise HTTPException(409, "Cannot delete the last active administrator.")
        name = user.username
        db.delete(user)
        db.commit()
        deps.record_event(actor.username, "user_deleted", deps.client_ip(request), name)
        return {"ok": True}


@router.get("/security-events")
def security_events(limit: int = 200, _: User = Depends(deps.admin)):
    with SessionLocal() as db:
        rows = db.query(SecurityEvent).order_by(SecurityEvent.id.desc()).limit(min(max(limit, 1), 1000)).all()
        return [
            {
                "id": r.id,
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
                "username": r.username,
                "event": r.event,
                "ip": r.ip,
                "detail": r.detail,
            }
            for r in rows
        ]
