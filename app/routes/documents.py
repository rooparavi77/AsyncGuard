"""Document management API routes for TempAuth."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.document import Document
from app.models.permission import PermissionType
from app.models.user import User
from app.schemas.document import (
    DocumentCreateRequest,
    DocumentDeleteResponse,
    DocumentResponse,
)
from app.security.dependencies import (
    can_access_document,
    can_delete_document,
    get_current_user,
)
from app.services.document_service import (
    create_document,
    delete_document,
    get_document_by_id,
    list_accessible_documents,
)

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post(
    "/",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_document_endpoint(
    payload: DocumentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Document:
    """Create a new document owned by the authenticated user."""
    return create_document(
        db,
        title=payload.title,
        content=payload.content,
        owner_id=current_user.id,
    )


@router.get("/", response_model=list[DocumentResponse])
def list_documents_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Document]:
    """List documents the authenticated user is authorized to access."""
    return list_accessible_documents(db, current_user)


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document_endpoint(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Document:
    """Retrieve a document if the authenticated user is authorized."""
    document = get_document_by_id(db, document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    if not can_access_document(db, current_user, document, PermissionType.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this document.",
        )

    return document


@router.delete("/{document_id}", response_model=DocumentDeleteResponse)
def delete_document_endpoint(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDeleteResponse:
    """Delete a document (restricted to document owner or administrator)."""
    document = get_document_by_id(db, document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    if not can_delete_document(current_user, document):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the document owner or an administrator can delete this document.",
        )

    delete_document(db, document)
    return DocumentDeleteResponse(
        detail="Document deleted.",
        document_id=document_id,
    )
