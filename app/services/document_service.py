"""Document management and permission administration services."""

from datetime import datetime, timezone

from sqlalchemy import String, cast, delete, or_, select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.permission import DocumentPermission, PermissionType
from app.models.user import User
from app.security.dependencies import is_admin
from app.services.auth_service import get_user_by_id, grant_document_permission


class DocumentNotFoundError(Exception):
    """Raised when a target document does not exist."""


class UserNotFoundError(Exception):
    """Raised when a target user does not exist."""


class ActivePermissionNotFoundError(Exception):
    """Raised when no active permission exists to revoke."""


def create_document(
    db: Session,
    *,
    title: str,
    content: str,
    owner_id: int,
) -> Document:
    """Create and persist a new document owned by owner_id."""
    document = Document(
        title=title,
        content=content,
        owner_id=owner_id,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def get_document_by_id(db: Session, document_id: int) -> Document | None:
    """Fetch a document by primary key."""
    return db.get(Document, document_id)


def list_accessible_documents(db: Session, user: User) -> list[Document]:
    """Return all documents the user is authorized to read."""
    if not user.is_active:
        return []

    if is_admin(user):
        stmt = select(Document).order_by(Document.id)
        return list(db.execute(stmt).scalars().all())

    permitted_doc_ids = select(DocumentPermission.document_id).where(
        DocumentPermission.user_id == user.id,
        DocumentPermission.permission == PermissionType.READ,
        DocumentPermission.revoked_at.is_(None),
    )
    stmt = (
        select(Document)
        .where(
            or_(
                Document.owner_id == user.id,
                cast(Document.id, String).in_(permitted_doc_ids),
            )
        )
        .order_by(Document.id)
    )
    return list(db.execute(stmt).scalars().all())


def delete_document(db: Session, document: Document) -> None:
    """Delete a document and clean up any permission records referencing it."""
    db.execute(
        delete(DocumentPermission).where(
            DocumentPermission.document_id == str(document.id)
        )
    )
    db.delete(document)
    db.commit()


def _require_document_and_user(
    db: Session,
    *,
    document_id: int,
    user_id: int,
) -> tuple[Document, User]:
    """Ensure both the document and user exist, or raise explicit domain errors."""
    document = get_document_by_id(db, document_id)
    if document is None:
        raise DocumentNotFoundError(f"Document {document_id} not found.")

    user = get_user_by_id(db, user_id)
    if user is None:
        raise UserNotFoundError(f"User {user_id} not found.")

    return document, user


def grant_permission_for_document(
    db: Session,
    *,
    document_id: int,
    user_id: int,
    permission: PermissionType,
) -> DocumentPermission:
    """Grant a read or process permission on an existing document to an existing user."""
    _require_document_and_user(db, document_id=document_id, user_id=user_id)
    return grant_document_permission(
        db,
        user_id=user_id,
        document_id=str(document_id),
        permission=permission,
        raise_on_duplicate=True,
    )


def revoke_permissions_for_document(
    db: Session,
    *,
    document_id: int,
    user_id: int,
    permission: PermissionType | None = None,
) -> list[DocumentPermission]:
    """Revoke active document permission(s) for a user and record revocation timestamps."""
    _require_document_and_user(db, document_id=document_id, user_id=user_id)

    stmt = select(DocumentPermission).where(
        DocumentPermission.user_id == user_id,
        DocumentPermission.document_id == str(document_id),
        DocumentPermission.revoked_at.is_(None),
    )
    if permission is not None:
        stmt = stmt.where(DocumentPermission.permission == permission)

    active_records = list(db.execute(stmt.order_by(DocumentPermission.id)).scalars().all())
    if not active_records:
        raise ActivePermissionNotFoundError(
            f"No active permissions found for user {user_id} on document {document_id}."
        )

    revoked_time = datetime.now(timezone.utc)
    for record in active_records:
        record.revoked_at = revoked_time

    db.commit()
    for record in active_records:
        db.refresh(record)
    return active_records


def list_permissions_for_document(
    db: Session,
    *,
    document_id: int,
    include_revoked: bool = True,
) -> list[DocumentPermission]:
    """List permission records (with creation and revocation timestamps) for a document."""
    if get_document_by_id(db, document_id) is None:
        raise DocumentNotFoundError(f"Document {document_id} not found.")

    stmt = select(DocumentPermission).where(
        DocumentPermission.document_id == str(document_id)
    )
    if not include_revoked:
        stmt = stmt.where(DocumentPermission.revoked_at.is_(None))

    return list(db.execute(stmt.order_by(DocumentPermission.id)).scalars().all())
