"""Asynchronous task submission and retrieval services."""

from datetime import datetime, timezone
import json
import logging
from typing import Any

from celery.exceptions import CeleryError
from kombu.exceptions import KombuError
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.models.task import AsyncTask, TaskStatus
from app.tasks.document_tasks import process_document_task

logger = logging.getLogger(__name__)


class TaskBrokerUnavailableError(Exception):
    """Raised when Celery cannot enqueue a task because Redis is unavailable."""


def create_async_task(
    db: Session,
    *,
    user_id: int,
    document_id: int,
    authorization_mode: str = "standard",
) -> AsyncTask:
    """Create and persist a pending AsyncTask record."""
    task = AsyncTask(
        user_id=user_id,
        document_id=document_id,
        status=TaskStatus.PENDING,
        authorization_mode=authorization_mode,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def dispatch_document_task(db: Session, task: AsyncTask) -> AsyncTask:
    """Submit a pending AsyncTask to Celery without blocking on execution."""
    try:
        process_document_task.apply_async(args=[task.id], retry=False)
    except (CeleryError, KombuError, RedisError, OSError) as exc:
        task.status = TaskStatus.FAILED
        task.completed_at = datetime.now(timezone.utc)
        task.error_message = "Task broker (Redis) is currently unavailable."
        db.commit()
        db.refresh(task)
        logger.warning(
            "Failed to enqueue task %s due to broker error (%s).",
            task.id,
            type(exc).__name__,
        )
        raise TaskBrokerUnavailableError(
            f"Unable to queue task {task.id}: Redis broker is unavailable."
        ) from exc

    db.refresh(task)
    return task


def get_task_by_id(db: Session, task_id: int) -> AsyncTask | None:
    """Fetch an AsyncTask record by primary key."""
    return db.get(AsyncTask, task_id)


def parse_task_result(task: AsyncTask) -> dict[str, Any]:
    """Deserialize stored JSON result payload from an AsyncTask."""
    if not task.result:
        return {}
    parsed = json.loads(task.result)
    if isinstance(parsed, dict):
        return parsed
    return {"value": parsed}
