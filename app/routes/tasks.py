"""Asynchronous task submission, status, and result API routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.permission import PermissionType
from app.models.task import AsyncTask, TaskStatus
from app.models.user import User
from app.schemas.task import (
    TaskResultResponse,
    TaskStatusResponse,
    TaskSubmitRequest,
    TaskSubmitResponse,
)
from app.security.dependencies import (
    can_access_document,
    can_access_task,
    get_current_user,
)
from app.services.document_service import get_document_by_id
from app.services.task_service import (
    TaskBrokerUnavailableError,
    create_async_task,
    dispatch_document_task,
    get_task_by_id,
    parse_task_result,
)

router = APIRouter(prefix="/tasks", tags=["Tasks"])


def _get_authorized_task(
    db: Session,
    *,
    task_id: int,
    current_user: User,
) -> AsyncTask:
    """Fetch a task and enforce owner-or-admin access."""
    task = get_task_by_id(db, task_id)
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found.",
        )

    if not can_access_task(current_user, task):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this task.",
        )

    return task


@router.post(
    "/submit",
    response_model=TaskSubmitResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def submit_task_endpoint(
    payload: TaskSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskSubmitResponse:
    """Submit a document processing task if the user has process permission."""
    document = get_document_by_id(db, payload.document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    if not can_access_document(db, current_user, document, PermissionType.PROCESS):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to process this document.",
        )

    task = create_async_task(
        db,
        user_id=current_user.id,
        document_id=document.id,
        authorization_mode="standard",
    )

    try:
        task = dispatch_document_task(db, task)
    except TaskBrokerUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return TaskSubmitResponse(
        task_id=task.id,
        document_id=task.document_id,
        status=task.status,
        authorization_mode=task.authorization_mode,
        submitted_at=task.submitted_at,
    )


@router.get("/{task_id}", response_model=TaskStatusResponse)
def get_task_status_endpoint(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AsyncTask:
    """Return status and timestamps for a task owned by the user (or admin)."""
    return _get_authorized_task(db, task_id=task_id, current_user=current_user)


@router.get("/{task_id}/result", response_model=TaskResultResponse)
def get_task_result_endpoint(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResultResponse:
    """Return completed results for a task owned by the user (or admin)."""
    task = _get_authorized_task(db, task_id=task_id, current_user=current_user)

    if task.status != TaskStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Task result unavailable; current status is '{task.status.value}'.",
        )

    return TaskResultResponse(
        task_id=task.id,
        document_id=task.document_id,
        status=task.status,
        result=parse_task_result(task),
        completed_at=task.completed_at,
    )
