"""Celery background tasks for synthetic document processing."""

from collections.abc import Callable
from datetime import datetime, timezone
import hashlib
import json
import logging

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.document import Document
from app.models.task import AsyncTask, TaskStatus
from app.models.user import User
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


def _synthesize_document_metrics(document: Document) -> dict[str, object]:
    """Run a deterministic synthetic processing operation without logging content."""
    content = document.content
    return {
        "document_id": document.id,
        "word_count": len(content.split()),
        "char_count": len(content),
        "line_count": len(content.splitlines()) or 1,
        "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "operation": "synthetic_document_analysis",
    }


def run_document_processing(
    task_id: int,
    *,
    session_factory: Callable[[], Session] = SessionLocal,
) -> dict[str, object]:
    """Execute synthetic processing for an AsyncTask using an isolated DB session."""
    with session_factory() as db:
        task = db.get(AsyncTask, task_id)
        if task is None:
            logger.warning("Task %s not found; skipping execution.", task_id)
            return {"task_id": task_id, "status": "not_found"}

        task.status = TaskStatus.PROCESSING
        task.started_at = datetime.now(timezone.utc)
        db.commit()
        logger.info(
            "Task %s started (user_id=%s, document_id=%s).",
            task.id,
            task.user_id,
            task.document_id,
        )

        try:
            user = db.get(User, task.user_id)
            if user is None or not user.is_active:
                raise ValueError("Requesting user is missing or inactive.")

            document = db.get(Document, task.document_id)
            if document is None:
                raise ValueError("Target document no longer exists.")

            result_payload = _synthesize_document_metrics(document)

            task.status = TaskStatus.COMPLETED
            task.completed_at = datetime.now(timezone.utc)
            task.result = json.dumps(result_payload)
            task.error_message = None
            db.commit()

            logger.info("Task %s completed.", task.id)
            return {
                "task_id": task.id,
                "status": task.status.value,
                "result": result_payload,
            }
        except Exception as exc:
            db.rollback()
            failed_task = db.get(AsyncTask, task_id)
            if failed_task is not None:
                failed_task.status = TaskStatus.FAILED
                failed_task.completed_at = datetime.now(timezone.utc)
                failed_task.error_message = str(exc)[:500]
                db.commit()

            logger.error(
                "Task %s failed (%s).",
                task_id,
                type(exc).__name__,
            )
            return {
                "task_id": task_id,
                "status": TaskStatus.FAILED.value,
                "error": type(exc).__name__,
            }


@celery_app.task(name="app.tasks.document_tasks.process_document_task")
def process_document_task(task_id: int) -> dict[str, object]:
    """Celery task entrypoint for asynchronous document processing."""
    return run_document_processing(task_id, session_factory=SessionLocal)
