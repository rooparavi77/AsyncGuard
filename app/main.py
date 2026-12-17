"""FastAPI application entrypoint for TempAuth."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.database import init_db
from app.routes import (
    admin_permissions_router,
    auth_router,
    documents_router,
    tasks_router,
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize application resources on startup."""
    init_db()
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title=settings.APP_NAME,
        description="Temporal Authorization Testing (TempAuth) cybersecurity research prototype.",
        debug=settings.DEBUG,
        docs_url=settings.DOCS_URL,
        redoc_url=settings.REDOC_URL,
        lifespan=lifespan,
    )

    @application.get("/health", tags=["Health"])
    def health_check() -> dict[str, str]:
        """Return service health status."""
        return {
            "status": "healthy",
            "project": settings.APP_NAME,
        }

    application.include_router(auth_router)
    application.include_router(documents_router)
    application.include_router(admin_permissions_router)
    application.include_router(tasks_router)

    return application


app = create_app()
