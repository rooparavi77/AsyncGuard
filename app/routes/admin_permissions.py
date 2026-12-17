"""Admin-only document permission management API routes."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.permission import DocumentPermission, PermissionType
from app.models.user import User
from app.schemas.document import (
    DocumentPermissionResponse,
    PermissionGrantRequest,
    PermissionRevokeResponse,
)
from app.security.dependencies import require_admin
from app.services.auth_service import DuplicatePermissionError
from app.services.document_service import (
    ActivePermissionNotFoundError,
    DocumentNotFoundError,
    UserNotFoundError,
    grant_permission_for_document,
    list_permissions_for_document,
    revoke_permissions_for_document,
)

router = APIRouter(prefix="/admin/documents", tags=["Admin Permissions"])


@router.post(
    "/{document_id}/permissions",
    response_model=DocumentPermissionResponse,
    status_code=status.HTTP_201_CREATED,
)
def grant_permission_endpoint(
    document_id: int,
    payload: PermissionGrantRequest,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DocumentPermission:
    """Grant a read or process permission on a document to a user."""
    try:
        return grant_permission_for_document(
            db,
            document_id=document_id,
            user_id=payload.user_id,
            permission=payload.permission,
        )
    except (DocumentNotFoundError, UserNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except DuplicatePermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.delete(
    "/{document_id}/permissions/{user_id}",
    response_model=PermissionRevokeResponse,
)
def revoke_permission_endpoint(
    document_id: int,
    user_id: int,
    permission: PermissionType | None = Query(
        default=None,
        description="Optional specific permission to revoke; revokes all active permissions if omitted.",
    ),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PermissionRevokeResponse:
    """Revoke document permission(s) for a user and record revocation timestamps."""
    try:
        revoked = revoke_permissions_for_document(
            db,
            document_id=document_id,
            user_id=user_id,
            permission=permission,
        )
    except (
        DocumentNotFoundError,
        UserNotFoundError,
        ActivePermissionNotFoundError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return PermissionRevokeResponse(
        document_id=str(document_id),
        user_id=user_id,
        revoked_permissions=[
            DocumentPermissionResponse.model_validate(item) for item in revoked
        ],
    )


@router.get(
    "/{document_id}/permissions",
    response_model=list[DocumentPermissionResponse],
)
def list_permissions_endpoint(
    document_id: int,
    include_revoked: bool = Query(
        default=True,
        description="Whether to include revoked permission history.",
    ),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[DocumentPermission]:
    """View permission records for a document."""
    try:
        return list_permissions_for_document(
            db,
            document_id=document_id,
            include_revoked=include_revoked,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
