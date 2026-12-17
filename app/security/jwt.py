"""JWT creation and verification utilities for TempAuth."""

from datetime import datetime, timedelta, timezone
import os
import sys
from typing import Any

if os.name == "nt" and hasattr(os, "add_dll_directory"):
    _conda_bin_dir = os.path.join(sys.prefix, "Library", "bin")
    if os.path.isdir(_conda_bin_dir):
        os.add_dll_directory(_conda_bin_dir)

import jwt

from app.config import settings


class TokenValidationError(Exception):
    """Raised when a JWT access token is invalid or expired."""


def create_access_token(
    *,
    user_id: int,
    username: str,
    role: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token with an explicit expiration time."""
    now = datetime.now(timezone.utc)
    lifetime = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "iat": now,
        "exp": now + lifetime,
    }
    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenValidationError("Invalid or expired token.") from exc

    return payload
