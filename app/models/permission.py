"""Document permission database model for TempAuth."""

from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum as SqlEnum, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.user import User


class PermissionType(str, Enum):
    """Supported document access permissions."""

    READ = "read"
    PROCESS = "process"


class DocumentPermission(Base):
    """Associates a user with a permission on a specific document."""

    __tablename__ = "document_permissions"
    __table_args__ = (
        Index(
            "uq_active_user_document_permission",
            "user_id",
            "document_id",
            "permission",
            unique=True,
            sqlite_where=text("revoked_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    document_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    permission: Mapped[PermissionType] = mapped_column(
        SqlEnum(
            PermissionType,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
            native_enum=False,
        ),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
        nullable=True,
    )

    user: Mapped["User"] = relationship(back_populates="document_permissions")
