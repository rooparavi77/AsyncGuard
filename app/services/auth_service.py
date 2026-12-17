"""Authentication and permission service functions."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.permission import DocumentPermission, PermissionType
from app.models.user import User, UserRole
from app.security.hashing import hash_password, verify_password


class UserAlreadyExistsError(Exception):
    """Raised when attempting to create a user with a duplicate username."""


class DuplicatePermissionError(Exception):
    """Raised when an active permission grant already exists."""


def get_user_by_username(db: Session, username: str) -> User | None:
    """Fetch a user by unique username."""
    stmt = select(User).where(User.username == username)
    return db.execute(stmt).scalar_one_or_none()


def get_user_by_id(db: Session, user_id: int) -> User | None:
    """Fetch a user by primary key."""
    return db.get(User, user_id)


def create_user(
    db: Session,
    *,
    username: str,
    password: str,
    role: UserRole = UserRole.USER,
    is_active: bool = True,
) -> User:
    """Create a new user with a securely hashed password."""
    if get_user_by_username(db, username) is not None:
        raise UserAlreadyExistsError(f"Username '{username}' is already registered.")

    user = User(
        username=username,
        hashed_password=hash_password(password),
        role=role,
        is_active=is_active,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise UserAlreadyExistsError(f"Username '{username}' is already registered.") from exc

    db.refresh(user)
    return user


def authenticate_user(db: Session, username: str, password: str) -> User | None:
    """Verify username and password; return active User on success or None."""
    user = get_user_by_username(db, username)
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


def grant_document_permission(
    db: Session,
    *,
    user_id: int,
    document_id: str,
    permission: PermissionType | str,
    raise_on_duplicate: bool = False,
) -> DocumentPermission:
    """Grant an active permission for a document to a user."""
    permission_enum = PermissionType(permission)
    stmt = select(DocumentPermission).where(
        DocumentPermission.user_id == user_id,
        DocumentPermission.document_id == document_id,
        DocumentPermission.permission == permission_enum,
        DocumentPermission.revoked_at.is_(None),
    )
    existing = db.execute(stmt).scalar_one_or_none()
    if existing is not None:
        if raise_on_duplicate:
            raise DuplicatePermissionError(
                f"User {user_id} already has '{permission_enum.value}' permission on document '{document_id}'."
            )
        return existing

    record = DocumentPermission(
        user_id=user_id,
        document_id=document_id,
        permission=permission_enum,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record
