"""Pydantic schemas for authentication and user responses."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.user import UserRole


class UserRegisterRequest(BaseModel):
    """Request payload for registering a standard user account."""

    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        """Strip surrounding whitespace and reject blank usernames."""
        cleaned = value.strip()
        if len(cleaned) < 3 or any(ch.isspace() for ch in cleaned):
            raise ValueError("Username must be at least 3 non-whitespace characters.")
        return cleaned


class LoginRequest(BaseModel):
    """Request payload for user login."""

    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=128)


class TokenResponse(BaseModel):
    """JWT access token response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserResponse(BaseModel):
    """Public representation of a user account (never exposes hashed_password)."""

    id: int
    username: str
    role: UserRole
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
