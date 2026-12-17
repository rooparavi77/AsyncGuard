"""Security, token, and authorization primitives for TempAuth."""

from app.security.dependencies import (
    can_access_document,
    can_access_task,
    can_delete_document,
    ensure_document_permission,
    get_current_user,
    has_document_permission,
    is_admin,
    require_admin,
    require_document_permission,
)
from app.security.hashing import hash_password, verify_password
from app.security.jwt import (
    TokenValidationError,
    create_access_token,
    decode_access_token,
)

__all__ = [
    "TokenValidationError",
    "can_access_document",
    "can_access_task",
    "can_delete_document",
    "create_access_token",
    "decode_access_token",
    "ensure_document_permission",
    "get_current_user",
    "has_document_permission",
    "hash_password",
    "is_admin",
    "require_admin",
    "require_document_permission",
    "verify_password",
]
