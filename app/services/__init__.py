"""Core business and authorization services for TempAuth."""

from app.services.auth_service import (
    DuplicatePermissionError,
    UserAlreadyExistsError,
    authenticate_user,
    create_user,
    get_user_by_id,
    get_user_by_username,
    grant_document_permission,
)
from app.services.document_service import (
    ActivePermissionNotFoundError,
    DocumentNotFoundError,
    UserNotFoundError,
    create_document,
    delete_document,
    get_document_by_id,
    grant_permission_for_document,
    list_accessible_documents,
    list_permissions_for_document,
    revoke_permissions_for_document,
)
from app.services.task_service import (
    TaskBrokerUnavailableError,
    create_async_task,
    dispatch_document_task,
    get_task_by_id,
    parse_task_result,
)

__all__ = [
    "ActivePermissionNotFoundError",
    "DocumentNotFoundError",
    "DuplicatePermissionError",
    "TaskBrokerUnavailableError",
    "UserAlreadyExistsError",
    "UserNotFoundError",
    "authenticate_user",
    "create_async_task",
    "create_document",
    "create_user",
    "delete_document",
    "dispatch_document_task",
    "get_document_by_id",
    "get_task_by_id",
    "get_user_by_id",
    "get_user_by_username",
    "grant_document_permission",
    "grant_permission_for_document",
    "list_accessible_documents",
    "list_permissions_for_document",
    "parse_task_result",
    "revoke_permissions_for_document",
]
