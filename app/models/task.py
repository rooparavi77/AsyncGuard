"""Asynchronous task database model and status definitions for TempAuth."""

from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum as SqlEnum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.document import Document
    from app.models.user import User


class TaskStatus(str, Enum):
    """Lifecycle states for asynchronous document processing tasks."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class AsyncTask(Base):
    """Database record tracking an asynchronous document processing task."""

    __tablename__ = "async_tasks"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[TaskStatus] = mapped_column(
        SqlEnum(
            TaskStatus,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
            native_enum=False,
        ),
        default=TaskStatus.PENDING,
        nullable=False,
    )
    authorization_mode: Mapped[str] = mapped_column(
        String(64),
        default="standard",
        nullable=False,
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
        nullable=True,
    )
    result: Mapped[str | None] = mapped_column(
        Text,
        default=None,
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(
        Text,
        default=None,
        nullable=True,
    )

    user: Mapped["User"] = relationship(back_populates="tasks")
    document: Mapped["Document"] = relationship(back_populates="tasks")
