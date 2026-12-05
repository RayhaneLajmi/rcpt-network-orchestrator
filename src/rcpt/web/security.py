"""Password hashing, session tokens and secret management for the RCPT web API."""
from __future__ import annotations

import base64
import datetime
import hashlib
import hmac
import os
import secrets
import stat
from pathlib import Path

import jwt

from rcpt.paths import rcpt_home

SESSION_COOKIE = "rcpt_session"
SESSION_HOURS = int(os.environ.get("RCPT_SESSION_HOURS", "8"))
ALGORITHM = "HS256"

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1
MIN_PASSWORD_LENGTH = 10


# --------------------------------------------------------------------------- passwords
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32
    )
    b64 = lambda b: base64.b64encode(b).decode("ascii")
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${b64(salt)}${b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected)
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


# Used to burn the same CPU time when a username does not exist (blunts user enumeration by timing).
DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def validate_password_strength(password: str, username: str = "") -> str | None:
    """Returns an error message, or None if the password is acceptable."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if username and password.lower() == username.lower():
        return "Password must not equal the username."
    if password.isdigit() or password.isalpha():
        return "Password must mix letters with digits or symbols."
    return None


# --------------------------------------------------------------------------- secrets
def _secret_file() -> Path:
    return rcpt_home() / "jwt.secret"


def get_jwt_secret() -> str:
    env = os.environ.get("RCPT_JWT_SECRET")
    if env:
        return env
    path = _secret_file()
    if path.exists():
        return path.read_text().strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    value = secrets.token_urlsafe(48)
    path.write_text(value)
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except Exception:
        pass
    return value


# --------------------------------------------------------------------------- tokens
def create_session_token(user_id: int, token_version: int) -> str:
    now = datetime.datetime.now(datetime.UTC)
    payload = {
        "sub": str(user_id),
        "tv": token_version,
        "iat": now,
        "exp": now + datetime.timedelta(hours=SESSION_HOURS),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=ALGORITHM)


def decode_session_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, get_jwt_secret(), algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None
