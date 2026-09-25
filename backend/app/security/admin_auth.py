"""
Admin authentication.

The dashboard lists customers' names, phone numbers, email addresses and
home addresses, so it cannot be an open URL. This is the smallest thing that
genuinely protects it: one shared password, exchanged for a signed token
that expires.

Deliberately not a user system. The project has no accounts by design — a
guest checkout with one operator — and inventing a users table to guard one
page would be more surface, not less.

The token is signed with HMAC-SHA256 over a payload the server can verify
without storing anything, so there is no session table and a restart does
not log the operator out. It is not encrypted; it carries only an issue and
expiry time, which are not secrets.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings

logger = logging.getLogger(__name__)

#: How long a login lasts before the operator has to sign in again.
TOKEN_TTL_S = 8 * 60 * 60

_bearer = HTTPBearer(auto_error=False)


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _secret() -> bytes:
    """Signing key. Falls back to the password so a half-filled .env works.

    Never silently generates a random key: a fresh key each boot would log
    the operator out on every restart and look like a bug.
    """
    settings = get_settings()
    key = settings.ADMIN_TOKEN_SECRET or settings.ADMIN_PASSWORD
    return key.encode("utf-8")


def admin_enabled() -> bool:
    """Admin is off unless a password is set — off, not open."""
    return bool(get_settings().ADMIN_PASSWORD)


def verify_password(candidate: str) -> bool:
    """Constant-time comparison, so a wrong guess leaks no timing signal."""
    if not admin_enabled():
        return False
    return hmac.compare_digest(candidate, get_settings().ADMIN_PASSWORD)


def issue_token() -> tuple[str, int]:
    """Return (token, unix expiry)."""
    expires = int(time.time()) + TOKEN_TTL_S
    payload = {"sub": "admin", "iat": int(time.time()), "exp": expires,
               "jti": secrets.token_hex(8)}
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode())
    signature = _b64e(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{signature}", expires


def _token_is_valid(token: str) -> bool:
    try:
        body, signature = token.split(".", 1)
    except ValueError:
        return False
    expected = _b64e(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    # Compare before parsing: an unsigned payload is not worth reading.
    if not hmac.compare_digest(signature, expected):
        return False
    try:
        payload = json.loads(_b64d(body))
    except Exception:
        return False
    return int(payload.get("exp", 0)) > time.time()


def require_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> None:
    """Dependency guarding every admin route."""
    if not admin_enabled():
        # 503 rather than 401: there is no password that would work, so this
        # is a server that has not been set up, not a rejected credential.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin access is not configured. Set ADMIN_PASSWORD in the backend .env.",
        )
    if credentials is None or not _token_is_valid(credentials.credentials):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to continue.",
            headers={"WWW-Authenticate": "Bearer"},
        )
