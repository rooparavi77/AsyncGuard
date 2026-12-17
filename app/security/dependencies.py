"""Reusable authentication and authorization helpers and FastAPI dependencies."""

from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.document import Document
from app.models.permission import DocumentPermission, PermissionType
from app.models.task import AsyncTask
from app.models.user import User, UserRole
from app.security.jwt import TokenValidationError, decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the currently authenticated active user from a Bearer JWT."""
    auth_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise auth_error

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (TokenValidationError, KeyError, TypeError, ValueError) as exc:
        raise auth_error from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise auth_error

    return user


def is_admin(user: User) -> bool:
    """Return True if the user is active and holds the admin role."""
    return bool(user.is_active and user.role == UserRole.ADMIN)


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """FastAPI dependency enforcing administrator privileges."""
    if not is_admin(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return current_user


def has_document_permission(
    db: Session,
    user: User,
    document_id: str,
    permission: PermissionType | str,
    *,
    allow_admin: bool = True,
) -> bool:
    """Check whether a user has the requested permission on a document."""
    if not user.is_active:
        return False

    if allow_admin and is_admin(user):
        return True

    try:
        permission_enum = PermissionType(permission)
    except ValueError:
        return False

    stmt = select(DocumentPermission.id).where(
        DocumentPermission.user_id == user.id,
        DocumentPermission.document_id == document_id,
        DocumentPermission.permission == permission_enum,
        DocumentPermission.revoked_at.is_(None),
    )
    return db.execute(stmt).scalar_one_or_none() is not None


def can_access_document(
    db: Session,
    user: User,
    document: Document,
    permission: PermissionType | str = PermissionType.READ,
) -> bool:
    """Return True if user is active and is admin, owner, or holds active permission."""
    if not user.is_active:
        return False
    if is_admin(user) or document.owner_id == user.id:
        return True
    return has_document_permission(db, user, str(document.id), permission)


def can_delete_document(user: User, document: Document) -> bool:
    """Return True if user is active and is the document owner or an admin."""
    return bool(user.is_active and (is_admin(user) or document.owner_id == user.id))


def can_access_task(user: User, task: AsyncTask) -> bool:
    """Return True if user is active and is the task owner or an admin."""
    return bool(user.is_active and (is_admin(user) or task.user_id == user.id))


def ensure_document_permission(
    db: Session,
    user: User,
    document_id: str,
    permission: PermissionType | str,
    *,
    allow_admin: bool = True,
) -> None:
    """Raise HTTP 403 if the user lacks the requested permission on a document."""
    if not has_document_permission(
        db,
        user,
        document_id,
        permission,
        allow_admin=allow_admin,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient document permissions.",
        )


def require_document_permission(
    document_id: str,
    permission: PermissionType | str,
    *,
    allow_admin: bool = True,
) -> Callable[..., User]:
    """Return a FastAPI dependency that enforces permission for a fixed document_id."""

    def _dependency(
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        ensure_document_permission(
            db,
            current_user,
            document_id,
            permission,
            allow_admin=allow_admin,
        )
        return current_user

    return _dependency
