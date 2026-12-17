"""Pydantic schemas for documents and document permission management."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.permission import PermissionType


class DocumentCreateRequest(BaseModel):
    """Request payload for creating a document."""

    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1)

    @field_validator("title", "content")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        """Ensure title and content are not solely whitespace."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned


class DocumentResponse(BaseModel):
    """Public representation of a document."""

    id: int
    title: str
    content: str
    owner_id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentDeleteResponse(BaseModel):
    """Response returned after deleting a document."""

    detail: str
    document_id: int


class PermissionGrantRequest(BaseModel):
    """Request payload for granting a document permission to a user."""

    user_id: int = Field(..., gt=0)
    permission: PermissionType


class DocumentPermissionResponse(BaseModel):
    """Public representation of a document permission record."""

    id: int
    user_id: int
    document_id: str
    permission: PermissionType
    created_at: datetime
    revoked_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class PermissionRevokeResponse(BaseModel):
    """Response returned after revoking document permission(s)."""

    document_id: str
    user_id: int
    revoked_permissions: list[DocumentPermissionResponse]
