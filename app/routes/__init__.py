"""API route definitions for TempAuth."""

from app.routes.admin_permissions import router as admin_permissions_router
from app.routes.auth import router as auth_router
from app.routes.documents import router as documents_router
from app.routes.tasks import router as tasks_router

__all__ = [
    "admin_permissions_router",
    "auth_router",
    "documents_router",
    "tasks_router",
]
