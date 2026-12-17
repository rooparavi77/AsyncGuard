"""Pydantic request and response schemas for TempAuth."""

from app.schemas.auth import (
    LoginRequest,
    TokenResponse,
    UserRegisterRequest,
    UserResponse,
)
from app.schemas.document import (
    DocumentCreateRequest,
    DocumentDeleteResponse,
    DocumentPermissionResponse,
    DocumentResponse,
    PermissionGrantRequest,
    PermissionRevokeResponse,
)
from app.schemas.task import (
    TaskResultResponse,
    TaskStatusResponse,
    TaskSubmitRequest,
    TaskSubmitResponse,
)

__all__ = [
    "DocumentCreateRequest",
    "DocumentDeleteResponse",
    "DocumentPermissionResponse",
    "DocumentResponse",
    "LoginRequest",
    "PermissionGrantRequest",
    "PermissionRevokeResponse",
    "TaskResultResponse",
    "TaskStatusResponse",
    "TaskSubmitRequest",
    "TaskSubmitResponse",
    "TokenResponse",
    "UserRegisterRequest",
    "UserResponse",
]
