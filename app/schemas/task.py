"""Pydantic schemas for asynchronous task submission, status, and results."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.task import TaskStatus


class TaskSubmitRequest(BaseModel):
    """Request payload for submitting an asynchronous document processing task."""

    document_id: int = Field(..., gt=0)


class TaskSubmitResponse(BaseModel):
    """Response returned after submitting an asynchronous processing task."""

    task_id: int
    document_id: int
    status: TaskStatus
    authorization_mode: str
    submitted_at: datetime


class TaskStatusResponse(BaseModel):
    """Status and lifecycle metadata for an asynchronous processing task."""

    id: int
    user_id: int
    document_id: int
    status: TaskStatus
    authorization_mode: str
    submitted_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None

    model_config = ConfigDict(from_attributes=True)


class TaskResultResponse(BaseModel):
    """Completed result payload for an asynchronous processing task."""

    task_id: int
    document_id: int
    status: TaskStatus
    result: dict[str, Any]
    completed_at: datetime | None = None
